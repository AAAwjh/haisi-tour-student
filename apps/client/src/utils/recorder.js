/**
 * 跨端录音工具。
 *
 * - H5：Web Audio / getUserMedia 采集，重采样为 16kHz/16bit 单声道 PCM Blob。
 * - uni-app 官方 App：浏览器 WebView 不提供 getUserMedia，改用
 *   uni.getRecorderManager() 原生录音（MP3、16kHz、30 秒），返回本地临时文件，
 *   由 AI 接口通过 uni.uploadFile 上传给电脑后端，后端再解码为 16k PCM。
 *
 * 讯飞语音听写 iat 需要 16kHz/16bit/单声道 PCM；两条路径最终都交给后端同一 ASR 接口。
 * 注意：DCloud Android 的 plus.audio 录音器在 format=PCM/wav 时仍走 MediaRecorder，
 * 16kHz 下实际输出 AMR-WB；只有 format=mp3/aac 才走 HighGradeRecorder。
 * 因此 App 端请求 mp3（Android 原生默认且支持 16kHz），后端兼容解码 MP3/AMR-WB。
 */

export const TARGET_SAMPLE_RATE = 16000
export const MAX_RECORD_SECONDS = 30

/** 把多个 Float32Array 片段合并为一个连续数组。 */
export function mergeFloat32Chunks(chunks) {
  const total = chunks.reduce((sum, chunk) => sum + chunk.length, 0)
  const merged = new Float32Array(total)
  let offset = 0
  chunks.forEach((chunk) => {
    merged.set(chunk, offset)
    offset += chunk.length
  })
  return merged
}

/** 按块求平均重采样到 16kHz；输入采样率等于目标时直接返回副本。 */
export function downsampleBuffer(samples, inputRate, outputRate = TARGET_SAMPLE_RATE) {
  if (!samples || !samples.length) return new Float32Array(0)
  if (!inputRate || inputRate === outputRate) return new Float32Array(samples)
  const ratio = inputRate / outputRate
  const length = Math.max(1, Math.floor(samples.length / ratio))
  const result = new Float32Array(length)
  for (let index = 0; index < length; index += 1) {
    const start = Math.round(index * ratio)
    const end = Math.min(samples.length, Math.round((index + 1) * ratio))
    let sum = 0
    let count = 0
    for (let cursor = start; cursor < end; cursor += 1) {
      sum += samples[cursor]
      count += 1
    }
    result[index] = count ? sum / count : 0
  }
  return result
}

/** Float32 [-1,1] -> Int16 little-endian PCM。 */
export function floatToInt16(samples) {
  const buffer = new ArrayBuffer(samples.length * 2)
  const view = new DataView(buffer)
  for (let index = 0; index < samples.length; index += 1) {
    const value = Math.max(-1, Math.min(1, samples[index]))
    view.setInt16(index * 2, value < 0 ? value * 0x8000 : value * 0x7fff, true)
  }
  return buffer
}

/**
 * 创建一次录音会话。调用 start() 开始，stop() 返回 PCM Blob，cancel() 丢弃。
 * @param {{ onLimit?: () => void }} [options]
 */
export function createWebPcmRecorder(options = {}) {
  let stream = null
  let context = null
  let source = null
  let processor = null
  let zeroGain = null
  let active = false
  let limitNotified = false
  let inputRate = 0
  let chunks = []
  let totalSamples = 0

  function cleanup() {
    if (processor) {
      try {
        processor.onaudioprocess = null
        processor.disconnect()
      } catch (error) {
        // 忽略已断开的音频节点
      }
      processor = null
    }
    if (source) {
      try {
        source.disconnect()
      } catch (error) {
        // 忽略已断开的音频节点
      }
      source = null
    }
    if (zeroGain) {
      try {
        zeroGain.disconnect()
      } catch (error) {
        // 忽略已断开的音频节点
      }
      zeroGain = null
    }
    if (stream) {
      stream.getTracks().forEach((track) => {
        try {
          track.stop()
        } catch (error) {
          // 忽略已停止的轨道
        }
      })
      stream = null
    }
    if (context) {
      const closing = context
      context = null
      try {
        closing.close()
      } catch (error) {
        // 忽略已关闭的 AudioContext
      }
    }
  }

  async function start() {
    if (active) return
    if (
      typeof navigator === 'undefined' ||
      !navigator.mediaDevices ||
      typeof navigator.mediaDevices.getUserMedia !== 'function'
    ) {
      throw new Error('当前浏览器不支持录音，请使用最新版 Chrome/Edge 并允许麦克风权限')
    }
    const AudioContextClass =
      typeof window !== 'undefined' && (window.AudioContext || window.webkitAudioContext)
    if (!AudioContextClass) {
      throw new Error('当前浏览器不支持音频采集，请更换浏览器')
    }
    chunks = []
    totalSamples = 0
    limitNotified = false
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true
        }
      })
      context = new AudioContextClass()
      if (context.state === 'suspended' && typeof context.resume === 'function') {
        await context.resume()
      }
      inputRate = context.sampleRate
      source = context.createMediaStreamSource(stream)
      processor = context.createScriptProcessor(4096, 1, 1)
      zeroGain = context.createGain()
      zeroGain.gain.value = 0
      processor.onaudioprocess = (event) => {
        if (!active) return
        const input = event.inputBuffer.getChannelData(0)
        chunks.push(new Float32Array(input))
        totalSamples += input.length
        if (
          !limitNotified &&
          totalSamples >= inputRate * MAX_RECORD_SECONDS &&
          typeof options.onLimit === 'function'
        ) {
          limitNotified = true
          options.onLimit()
        }
      }
      source.connect(processor)
      processor.connect(zeroGain)
      zeroGain.connect(context.destination)
      active = true
    } catch (error) {
      cleanup()
      active = false
      if (error && (error.name === 'NotAllowedError' || error.name === 'SecurityError')) {
        throw new Error('麦克风权限被拒绝，请在浏览器设置中允许访问麦克风')
      }
      if (error && error.name === 'NotFoundError') {
        throw new Error('未检测到可用的麦克风设备')
      }
      throw new Error(error?.message || '无法开始录音，请检查麦克风权限')
    }
  }

  function stop() {
    if (!active) return null
    active = false
    const rate = inputRate
    const captured = chunks
    cleanup()
    if (!captured.length) return null
    const merged = mergeFloat32Chunks(captured)
    const downsampled = downsampleBuffer(merged, rate)
    if (!downsampled.length) return null
    return new Blob([floatToInt16(downsampled)], { type: 'audio/pcm' })
  }

  function cancel() {
    active = false
    chunks = []
    totalSamples = 0
    cleanup()
  }

  return {
    start,
    stop,
    cancel,
    isActive: () => active
  }
}

function createAppRecorderError(message) {
  return new Error(message)
}

function createCanceledError() {
  const error = new Error('录音已取消')
  error.cancelled = true
  return error
}

function normalizeNativeRecorderError(error) {
  const raw = String(error?.errMsg || error?.message || '')
  if (/permission|denied|auth|allow|权限|拒绝/i.test(raw)) {
    return createAppRecorderError(
      '未获得麦克风权限，请在系统设置中允许“智游中国”使用麦克风后重试'
    )
  }
  return createAppRecorderError('录音失败，请确认麦克风可用并已授权后重试')
}

/**
 * plus.android.requestPermissions 回调结果是否授予了录音权限。
 * @param {any} result
 * @param {string} permission
 */
export function isAndroidRecordPermissionGranted(
  result,
  permission = 'android.permission.RECORD_AUDIO'
) {
  if (!result || typeof result !== 'object') return false
  return Array.isArray(result.granted) && result.granted.includes(permission)
}

function ensureAppRecordPermission() {
  if (
    typeof plus === 'undefined' ||
    !plus.android ||
    typeof plus.android.requestPermissions !== 'function'
  ) {
    return Promise.resolve()
  }
  const permission = 'android.permission.RECORD_AUDIO'
  return new Promise((resolve, reject) => {
    let settled = false
    const finish = (granted) => {
      if (settled) return
      settled = true
      if (granted) resolve()
      else {
        reject(
          createAppRecorderError(
            '未获得麦克风权限，请在系统设置中允许“智游中国”使用麦克风后重试'
          )
        )
      }
    }
    try {
      plus.android.requestPermissions(
        [permission],
        (result) => finish(isAndroidRecordPermissionGranted(result, permission)),
        () => finish(false)
      )
    } catch {
      finish(false)
    }
  })
}

// uni.getRecorderManager 是单例，onStart/onStop/onError 会覆盖全局回调。
// 这里只在第一次创建时绑定一次事件，并路由给当前会话；取消中的旧会话等原生回调
// 收到后再清空，下一次 start 会等待清理完成，避免旧回调串到新会话。
let appRecorderManager = null
let appRecorderSession = null
let appRecorderIdleWaiters = []

function notifyAppRecorderIdle() {
  const waiters = appRecorderIdleWaiters
  appRecorderIdleWaiters = []
  waiters.forEach((resolve) => resolve())
}

function clearAppRecorderSession(session) {
  if (appRecorderSession !== session) return
  appRecorderSession = null
  notifyAppRecorderIdle()
}

function waitForAppRecorderIdle() {
  if (!appRecorderSession) return Promise.resolve()
  return new Promise((resolve) => {
    appRecorderIdleWaiters.push(resolve)
  })
}

function getAppRecorderManager() {
  if (appRecorderManager) return appRecorderManager
  appRecorderManager = uni.getRecorderManager()
  appRecorderManager.onStart(() => {
    if (appRecorderSession) appRecorderSession.onStart()
  })
  appRecorderManager.onStop((res) => {
    const session = appRecorderSession
    if (!session) return
    clearAppRecorderSession(session)
    if (typeof session.onStop === 'function') session.onStop(res)
  })
  appRecorderManager.onError((error) => {
    const session = appRecorderSession
    if (!session) return
    clearAppRecorderSession(session)
    if (typeof session.onError === 'function') session.onError(error)
  })
  return appRecorderManager
}

/**
 * App 原生录音会话。start() 成功后才进入录音；stop() 异步返回
 * { tempFilePath, size? }；原生达到 30 秒自动停止时触发 options.onLimit()，
 * 调用方随后 stop() 可立即取得同一结果。cancel() 丢弃本次录音。
 *
 * @param {{ onLimit?: () => void }} [options]
 */
export function createAppPcmRecorder(options = {}) {
  let state = 'idle' // idle | authorizing | starting | recording | stopping | stopped
  let startReject = null
  let stopResolve = null
  let stopReject = null
  let stopPromise = null
  let readyResult = null
  let readyError = null

  function handleStop(res) {
    const path =
      res && typeof res.tempFilePath === 'string' ? res.tempFilePath.trim() : ''
    const error = path
      ? null
      : createAppRecorderError('录音没有生成有效文件，请重新录音')
    const result = path
      ? {
          tempFilePath: path,
          size: Number.isFinite(res?.fileSize) ? res.fileSize : undefined
        }
      : null
    if (state === 'stopping') {
      const resolve = stopResolve
      const reject = stopReject
      state = 'idle'
      stopPromise = null
      stopResolve = null
      stopReject = null
      if (error) reject?.(error)
      else resolve?.(result)
      return
    }
    if (state === 'starting') {
      const reject = startReject
      state = 'idle'
      startReject = null
      reject?.(error || createAppRecorderError('录音启动失败，请重试'))
      return
    }
    if (state === 'recording') {
      state = 'stopped'
      readyResult = error ? null : result
      readyError = error
      if (typeof options.onLimit === 'function') {
        try {
          options.onLimit()
        } catch {
          // 上限回调由调用方处理，不覆盖本次录音结果
        }
      }
    }
  }

  function handleError(nativeError) {
    const error = normalizeNativeRecorderError(nativeError)
    if (state === 'starting') {
      const reject = startReject
      state = 'idle'
      startReject = null
      reject?.(error)
      return
    }
    if (state === 'stopping') {
      const reject = stopReject
      state = 'idle'
      stopPromise = null
      stopResolve = null
      stopReject = null
      reject?.(error)
      return
    }
    if (state === 'recording') {
      state = 'stopped'
      readyResult = null
      readyError = error
      if (typeof options.onLimit === 'function') {
        try {
          options.onLimit()
        } catch {
          // 上限回调异常不覆盖原始错误
        }
      }
    }
  }

  async function start() {
    if (state !== 'idle' && state !== 'stopped') return
    if (state === 'stopped') {
      state = 'idle'
      readyResult = null
      readyError = null
    }
    state = 'authorizing'
    try {
      await ensureAppRecordPermission()
    } catch (error) {
      if (state === 'authorizing') state = 'idle'
      throw error
    }
    if (state !== 'authorizing') throw createCanceledError()
    await waitForAppRecorderIdle()
    if (state !== 'authorizing') throw createCanceledError()
    state = 'starting'
    readyResult = null
    readyError = null
    return new Promise((resolve, reject) => {
      startReject = reject
      const session = {
        onStart() {
          if (state !== 'starting') return
          state = 'recording'
          startReject = null
          resolve()
        },
        onStop: handleStop,
        onError: handleError
      }
      appRecorderSession = session
      try {
        // DCloud Android 的 MediaRecorder 会忽略 PCM/wav 格式；mp3 才是内置
        // HighGradeRecorder 的稳定路径，后端用 PyAV 解码并重采样为 16k PCM。
        getAppRecorderManager().start({
          duration: MAX_RECORD_SECONDS * 1000,
          sampleRate: TARGET_SAMPLE_RATE,
          format: 'mp3'
        })
      } catch {
        clearAppRecorderSession(session)
        state = 'idle'
        startReject = null
        reject(
          createAppRecorderError('无法开始录音，请确认已允许麦克风权限后重试')
        )
      }
    })
  }

  function stop() {
    if (state === 'stopped') {
      const result = readyResult
      const error = readyError
      state = 'idle'
      readyResult = null
      readyError = null
      return error ? Promise.reject(error) : Promise.resolve(result)
    }
    if (state === 'stopping') return stopPromise || Promise.resolve(null)
    if (state !== 'recording') return Promise.resolve(null)
    state = 'stopping'
    stopPromise = new Promise((resolve, reject) => {
      stopResolve = resolve
      stopReject = reject
      try {
        getAppRecorderManager().stop()
      } catch {
        state = 'idle'
        stopPromise = null
        stopResolve = null
        stopReject = null
        reject(createAppRecorderError('结束录音失败，请重新录音'))
      }
    })
    return stopPromise
  }

  function cancel() {
    if (state === 'authorizing') {
      state = 'idle'
      return
    }
    if (state === 'starting') {
      state = 'idle'
      const reject = startReject
      startReject = null
      reject?.(createCanceledError())
    } else if (state === 'stopping') {
      state = 'idle'
      const reject = stopReject
      stopPromise = null
      stopResolve = null
      stopReject = null
      reject?.(createCanceledError())
    } else if (state === 'stopped') {
      state = 'idle'
      readyResult = null
      readyError = null
    } else if (state === 'recording') {
      state = 'idle'
    } else {
      return
    }
    if (appRecorderSession && appRecorderManager) {
      try {
        appRecorderManager.stop()
      } catch {
        clearAppRecorderSession(appRecorderSession)
      }
    }
  }

  return {
    start,
    stop,
    cancel,
    isActive: () => state === 'recording'
  }
}

/** 当前运行时是否应该走官方 App 原生录音。 */
export function isAppPlusRecorderAvailable() {
  return (
    typeof plus !== 'undefined' &&
    !!plus.os &&
    typeof uni !== 'undefined' &&
    typeof uni.getRecorderManager === 'function'
  )
}

/**
 * 创建录音会话：官方 App 走原生录音，其余环境（H5 / Node 测试）走 WebAudio。
 * @param {{ onLimit?: () => void }} [options]
 */
export function createPcmRecorder(options = {}) {
  if (isAppPlusRecorderAvailable()) return createAppPcmRecorder(options)
  return createWebPcmRecorder(options)
}
