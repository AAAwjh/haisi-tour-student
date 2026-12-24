import assert from 'node:assert/strict'
import test from 'node:test'

const TEST_DEVICE_ID = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'
let uploadBehavior = null
const uploadCalls = []

const { buildAppAsrUploadOptions, uploadAppAudio } = await import('../src/utils/asrUpload.js')

const uploadFile = (options) => {
  uploadCalls.push(options)
  uploadBehavior(options)
}
const params = () => ({
  tempFilePath: '/tmp/voice.pcm',
  baseUrl: 'http://192.168.1.10:5000/api',
  apiPath: '/speech/asr',
  deviceId: TEST_DEVICE_ID
})

test('App 上传选项使用 audio 字段、绝对接口和 X-Device-Id', () => {
  uploadCalls.length = 0
  const options = buildAppAsrUploadOptions({ ...params(), tempFilePath: '/tmp/voice.wav' })
  assert.equal(options.url, 'http://192.168.1.10:5000/api/speech/asr')
  assert.equal(options.filePath, '/tmp/voice.wav')
  assert.equal(options.name, 'audio')
  assert.equal(options.timeout, 30000)
  assert.equal(options.header['X-Device-Id'], TEST_DEVICE_ID)
  assert.equal(options.header.Accept, 'application/json')
  assert.equal('Content-Type' in options.header, false)
})

test('App 原生上传解析后端成功响应', async () => {
  uploadCalls.length = 0
  uploadBehavior = (options) => {
    options.success({
      statusCode: 200,
      data: JSON.stringify({ code: 0, message: 'ok', data: { text: '故宫博物院' } })
    })
  }
  const result = await uploadAppAudio(uploadFile, params())
  assert.deepEqual(result, { text: '故宫博物院' })
  assert.equal(uploadCalls.length, 1)
  assert.equal(uploadCalls[0].name, 'audio')
  assert.equal(uploadCalls[0].filePath, '/tmp/voice.pcm')
})

test('App 上传接口失败时展示后端真实 message，网络错误单独提示', async () => {
  uploadCalls.length = 0
  uploadBehavior = (options) => {
    options.success({
      statusCode: 400,
      data: JSON.stringify({
        code: 400,
        message: '录音太短或格式不正确，请重新录音',
        data: null
      })
    })
  }
  await assert.rejects(
    () => uploadAppAudio(uploadFile, { ...params(), tempFilePath: '/tmp/short.pcm' }),
    (error) =>
      error.message === '录音太短或格式不正确，请重新录音' && error.statusCode === 400
  )

  uploadBehavior = (options) => {
    options.fail({ errMsg: 'uploadFile:fail timeout' })
  }
  await assert.rejects(
    () => uploadAppAudio(uploadFile, { ...params(), tempFilePath: '/tmp/lost.pcm' }),
    (error) => error.message === '网络连接失败，请检查网络后重试'
  )
})
