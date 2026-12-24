import test from 'node:test'
import assert from 'node:assert/strict'
import { ASR_TIMEOUT_MS, recognizeSpeech } from '../src/api/ai.js'

function withFetchMock(mock, run) {
  const originalFetch = globalThis.fetch
  globalThis.fetch = mock
  return Promise.resolve()
    .then(run)
    .finally(() => {
      globalThis.fetch = originalFetch
    })
}

function hangingFetch(probe) {
  return (url, options = {}) => {
    probe.url = url
    probe.options = options
    return new Promise((resolve, reject) => {
      if (!options.signal) return
      if (options.signal.aborted) {
        const error = new Error('aborted')
        error.name = 'AbortError'
        reject(error)
        return
      }
      options.signal.addEventListener(
        'abort',
        () => {
          probe.aborted = true
          const error = new Error('aborted')
          error.name = 'AbortError'
          reject(error)
        },
        { once: true }
      )
    })
  }
}

test('H5 语音识别请求挂起时按超时中止并给出可读错误', async () => {
  const probe = { url: '', options: null, aborted: false }
  await withFetchMock(hangingFetch(probe), async () => {
    const started = Date.now()
    await assert.rejects(
      () => recognizeSpeech(new Blob(['pcm']), { timeoutMs: 30 }),
      (error) => error.name === 'RequestError' && error.message === '语音识别超时，请稍后重试'
    )
    assert.equal(probe.aborted, true)
    assert.ok(Date.now() - started < 1000)
    assert.ok(probe.options.signal instanceof AbortSignal)
    assert.equal(ASR_TIMEOUT_MS, 30000)
  })
})

test('H5 语音识别支持外部取消信号，不把取消当成网络失败', async () => {
  const probe = { url: '', options: null, aborted: false }
  await withFetchMock(hangingFetch(probe), async () => {
    const controller = new AbortController()
    const pending = recognizeSpeech(new Blob(['pcm']), {
      signal: controller.signal,
      timeoutMs: 5000
    })
    setTimeout(() => controller.abort(), 20)
    await assert.rejects(
      () => pending,
      (error) => error.name === 'RequestError' && error.message === '语音识别已取消'
    )
    assert.equal(probe.aborted, true)
  })
})

test('H5 语音识别响应体一直不结束时，超时仍然生效', async () => {
  const mock = async (url, options) => ({
    ok: true,
    status: 200,
    json: () =>
      new Promise((resolve, reject) => {
        options.signal.addEventListener(
          'abort',
          () => {
            const error = new Error('aborted')
            error.name = 'AbortError'
            reject(error)
          },
          { once: true }
        )
      })
  })
  await withFetchMock(mock, async () => {
    await assert.rejects(
      () => recognizeSpeech(new Blob(['pcm']), { timeoutMs: 30 }),
      (error) => error.name === 'RequestError' && error.message === '语音识别超时，请稍后重试'
    )
  })
})

test('H5 语音识别正常返回 { text } 且请求携带设备头与接口地址', async () => {
  const probe = { url: '', options: null, aborted: false }
  const mock = async (url, options) => {
    probe.url = url
    probe.options = options
    return {
      ok: true,
      status: 200,
      async json() {
        return { code: 0, data: { text: '故宫怎么走' } }
      }
    }
  }
  await withFetchMock(mock, async () => {
    const data = await recognizeSpeech(new Blob(['pcm']), { timeoutMs: 1000 })
    assert.deepEqual(data, { text: '故宫怎么走' })
    assert.match(probe.url, /\/api\/speech\/asr$/)
    assert.equal(probe.options.method, 'POST')
    assert.ok(probe.options.headers['X-Device-Id'])
    assert.equal(probe.options.body instanceof FormData, true)
    assert.equal(probe.aborted, false)
  })
})
