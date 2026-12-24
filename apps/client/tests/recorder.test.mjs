import assert from 'node:assert/strict'
import test from 'node:test'
import {
  createAppPcmRecorder,
  downsampleBuffer,
  floatToInt16,
  isAndroidRecordPermissionGranted,
  mergeFloat32Chunks,
  TARGET_SAMPLE_RATE
} from '../src/utils/recorder.js'

test('下行采样到 16kHz 保持近似时长', () => {
  const input = new Float32Array(48000).fill(0.25)
  const output = downsampleBuffer(input, 48000, TARGET_SAMPLE_RATE)
  assert.equal(output.length, 16000)
  assert.ok(Math.abs(output[100] - 0.25) < 1e-6)
})

test('合并多个 Float32 片段不改变顺序与长度', () => {
  const merged = mergeFloat32Chunks([
    new Float32Array([1, 2]),
    new Float32Array([3, 4, 5])
  ])
  assert.deepEqual(Array.from(merged), [1, 2, 3, 4, 5])
})

test('Float32 转 Int16 为小端 16bit', () => {
  const buffer = floatToInt16(new Float32Array([0, 1, -1]))
  const view = new DataView(buffer)
  assert.equal(buffer.byteLength, 6)
  assert.equal(view.getInt16(0, true), 0)
  assert.equal(view.getInt16(2, true), 32767)
  assert.equal(view.getInt16(4, true), -32768)
})

class FakeRecorderManager {
  constructor() {
    this.startOptions = null
    this.startCount = 0
    this.stopCalls = 0
    this.startCallback = null
    this.stopCallback = null
    this.errorCallback = null
  }

  onStart(callback) {
    this.startCallback = callback
  }

  onStop(callback) {
    this.stopCallback = callback
  }

  onError(callback) {
    this.errorCallback = callback
  }

  start(options) {
    this.startOptions = options
    this.startCount += 1
    if (typeof this.startCallback === 'function') this.startCallback()
  }

  stop() {
    this.stopCalls += 1
  }

  emitStop(result) {
    if (typeof this.stopCallback === 'function') this.stopCallback(result)
  }

  reset() {
    this.startOptions = null
    this.startCount = 0
    this.stopCalls = 0
  }
}

const fakeManager = new FakeRecorderManager()
globalThis.uni = { getRecorderManager: () => fakeManager }

test('App 原生录音请求 16kHz/30s MP3，stop 异步返回临时文件', async () => {
  fakeManager.reset()
  const recorder = createAppPcmRecorder({})
  await recorder.start()
  assert.equal(recorder.isActive(), true)
  assert.deepEqual(fakeManager.startOptions, {
    duration: 30000,
    sampleRate: TARGET_SAMPLE_RATE,
    format: 'mp3'
  })
  const stopping = recorder.stop()
  assert.equal(recorder.isActive(), false)
  assert.equal(fakeManager.stopCalls, 1)
  fakeManager.emitStop({ tempFilePath: '/tmp/voice.pcm' })
  assert.deepEqual(await stopping, { tempFilePath: '/tmp/voice.pcm', size: undefined })
})

test('App 原生录音到上限自动停止后 onLimit 可取得同一结果', async () => {
  fakeManager.reset()
  let resolveLimit
  const limited = new Promise((resolve) => {
    resolveLimit = resolve
  })
  let recorder = null
  recorder = createAppPcmRecorder({
    onLimit: () => {
      recorder.stop().then(resolveLimit)
    }
  })
  await recorder.start()
  fakeManager.emitStop({ tempFilePath: '/tmp/auto.wav', fileSize: 640 })
  assert.deepEqual(await limited, { tempFilePath: '/tmp/auto.wav', size: 640 })
  assert.equal(recorder.isActive(), false)
})

test('App 原生录音 cancel 停止底层录音且可以被下一次 start 复用', async () => {
  fakeManager.reset()
  const first = createAppPcmRecorder({})
  await first.start()
  first.cancel()
  assert.equal(fakeManager.stopCalls, 1)
  fakeManager.emitStop({ tempFilePath: '/tmp/old.pcm' })
  const second = createAppPcmRecorder({})
  await second.start()
  assert.equal(fakeManager.startCount, 2)
  const stopping = second.stop()
  fakeManager.emitStop({ tempFilePath: '/tmp/new.pcm' })
  assert.equal((await stopping).tempFilePath, '/tmp/new.pcm')
})

test('Android 录音权限只认 granted 列表中的精确权限名', () => {
  const permission = 'android.permission.RECORD_AUDIO'
  assert.equal(isAndroidRecordPermissionGranted({ granted: [permission] }), true)
  assert.equal(
    isAndroidRecordPermissionGranted({
      granted: [],
      deniedAlways: [permission]
    }),
    false
  )
  assert.equal(isAndroidRecordPermissionGranted({ granted: ['android.permission.CAMERA'] }), false)
  assert.equal(isAndroidRecordPermissionGranted(null), false)
})
