/**
 * 任务四用户端 AI 接口：欢迎信息（普通 JSON）与流式问答（SSE）。
 *
 * 职责：欢迎接口复用 utils/request；问答用 uni.request 的 enableChunked + onChunkReceived
 * 逐块交给 utils/stream.js 解析，避免等整段回答结束才显示。
 * 依赖：@haisi/starter-contracts、utils/request、utils/device、utils/stream。
 * 被谁依赖：pages/ai/ai.vue。
 */

import { API } from '@haisi/starter-contracts'
import { BASE_URL, RequestError, get, post } from '../utils/request.js'
import { getDeviceId } from '../utils/device.js'
import { createSseParser } from '../utils/stream.js'
import { uploadAppAudio } from '../utils/asrUpload.js'
import { decodeUtf8, toUint8Array } from '../utils/utf8.js'
import { resolveTtsAudioUrl } from '../utils/tts.js'

const STATUS_MESSAGES = {
  400: '请求参数有误，请检查问题后重试',
  403: '账号已被停用',
  404: '景点不存在或已下架',
  429: '提问太频繁了，请稍后再试',
  503: 'AI 服务暂时不可用，请稍后重试'
}

function decodeChunk(chunk) {
  if (typeof chunk === 'string') return chunk
  const bytes = toUint8Array(chunk)
  return bytes ? decodeUtf8(bytes) : ''
}

/**
 * 只把“明确的 JSON 对象”当响应体；SSE 文本不是 JSON，会返回 null。
 * @param {any} raw uni.request 的 res.data
 * @returns {object|null}
 */
function asJsonObject(raw) {
  if (!raw) return null
  if (typeof raw === 'object' && !toUint8Array(raw)) return raw
  const text = decodeChunk(raw).trim()
  if (!text.startsWith('{')) return null
  try {
    return JSON.parse(text)
  } catch (error) {
    return null
  }
}

/**
 * GET /api/ai/welcome?spot_id=：欢迎语与推荐问题。
 * @param {{ spot_id?: number }} [params] 可选景点
 * @param {object} [options] 透传给 request 的选项
 */
export function fetchAiWelcome(params = {}, options = {}) {
  return get(API.aiWelcome, params, { showError: false, ...options })
}

/**
 * POST /api/ai/chat：打开一条 SSE 流。
 *
 * 回调约定：
 * - onEvent(event, data)：meta / delta / done / error 帧；
 * - onError(error)：HTTP 前置错误或网络失败（主动 abort 不触发）；
 * - onFinish()：无论成功、失败或主动停止，最终只调用一次。
 * 帧里的 error 由页面通过 onEvent 展示，不在这里再调用 onError。
 * @param {{ question: string, spot_id?: number, conversation_id?: string, stream?: boolean }} payload
 * @param {{ onEvent?: (event: string, data: any) => void, onError?: (error: Error) => void, onFinish?: () => void }} [handlers]
 * @returns {object} uni.request 返回的 task，可调用 abort() 主动停止
 */
export function streamAiChat(payload, handlers = {}) {
  const onEvent = handlers.onEvent || (() => {})
  const onError = handlers.onError || (() => {})
  const onFinish = handlers.onFinish || (() => {})
  let receivedChunk = false
  let finished = false
  let task = null

  const parser = createSseParser((event, data) => onEvent(event, data))
  const finish = (error) => {
    if (finished) return
    finished = true
    if (error) onError(error)
    onFinish()
  }

  const failFromResponse = (statusCode, raw) => {
    const body = asJsonObject(raw)
    const message =
      (body && typeof body.message === 'string' && body.message) ||
      STATUS_MESSAGES[statusCode] ||
      '请求失败，请稍后重试'
    finish(
      new RequestError(message, {
        code: body && typeof body.code === 'number' ? body.code : statusCode,
        data: body ? body.data : null,
        statusCode
      })
    )
  }

  const failParsing = () => {
    if (finished) return
    finish(
      new RequestError('AI 回答解析失败，请稍后重试', {
        code: 0,
        statusCode: 0
      })
    )
    if (task && typeof task.abort === 'function') {
      try {
        task.abort()
      } catch {
        // 回调内解析失败时请求可能已结束，忽略 abort 异常。
      }
    }
  }

  task = uni.request({
    url: `${BASE_URL}${API.aiChat}`,
    method: 'POST',
    header: {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
      'X-Device-Id': getDeviceId()
    },
    data: payload,
    enableChunked: true,
    timeout: 120000,
    success(res) {
      try {
        const statusCode = Number(res?.statusCode || 0)
        if (statusCode < 200 || statusCode >= 300) {
          failFromResponse(statusCode, res?.data)
          return
        }
        if (!receivedChunk) {
          const raw = res?.data
          const body = asJsonObject(raw)
          if (body && typeof body.code !== 'undefined' && body.code !== 0) {
            failFromResponse(statusCode, raw)
            return
          }
          if (body) {
            finish(
              new RequestError('AI 服务返回了非流式内容，请稍后重试', {
                code: 0,
                statusCode
              })
            )
            return
          }
          parser.push(raw)
        }
        parser.flush()
        finish()
      } catch {
        failParsing()
      }
    },
    fail(err) {
      const errMsg = String(err?.errMsg || '')
      if (errMsg.includes('abort')) {
        finish()
        return
      }
      finish(
        new RequestError(
          errMsg.includes('timeout') ? 'AI 回答超时，请稍后重试' : '网络连接失败，请稍后重试',
          { code: 0, statusCode: 0 }
        )
      )
    }
  })

  if (task && typeof task.onChunkReceived === 'function') {
    task.onChunkReceived((event) => {
      if (finished) return
      receivedChunk = true
      try {
        parser.push(event?.data)
      } catch {
        failParsing()
      }
    })
  }
  return task
}

/**
 * POST /api/speech/tts：文本合成语音，返回 { audio_base64, mime }。
 * @param {string} text 待朗读文本，最多 500 字
 */
export function synthesizeSpeech(text) {
  return post(API.speechTts, { text }, { showError: false, timeout: 30000 })
}

/**
 * 官方 App 朗读：请求后端暂存合成结果并返回随机 token 的短期 URL，
 * 交给 uni.createInnerAudioContext()/plus.audio 原生播放（不依赖 WebView Audio/data URL）。
 * @param {string} text 待朗读文本
 */
export async function synthesizeSpeechForApp(text) {
  const data = await post(
    API.speechTts,
    { text, delivery: 'url' },
    { showError: false, timeout: 30000 }
  )
  if (!data || typeof data.audio_url !== 'string' || !data.audio_url) {
    throw new RequestError('语音合成未返回音频', { code: 0, statusCode: 0 })
  }
  return {
    audio_url: resolveTtsAudioUrl(BASE_URL, data.audio_url),
    mime: data.mime || 'audio/mpeg'
  }
}

function createAsrResponseError(body, response) {
  const message =
    (body && typeof body.message === 'string' && body.message) ||
    (response.status === 503
      ? '语音服务暂时不可用'
      : response.status === 415
        ? '录音格式不受支持'
        : '语音识别失败，请稍后重试')
  return new RequestError(message, {
    code: body && typeof body.code === 'number' ? body.code : response.status,
    data: body ? body.data : null,
    statusCode: response.status
  })
}

function recognizeSpeechByUploadFile(audio) {
  if (typeof uni === 'undefined' || typeof uni.uploadFile !== 'function') {
    return Promise.reject(
      new RequestError('当前环境不支持上传录音，请更新 App 后重试', {
        code: 0,
        statusCode: 0
      })
    )
  }
  return uploadAppAudio((options) => uni.uploadFile(options), {
    tempFilePath: audio.tempFilePath,
    baseUrl: BASE_URL,
    apiPath: API.speechAsr,
    deviceId: getDeviceId()
  }).catch((error) => {
    if (error instanceof RequestError) throw error
    throw new RequestError(error?.message || '语音识别失败，请稍后重试', {
      code: typeof error?.code === 'number' ? error.code : 0,
      data: error?.data ?? null,
      statusCode: typeof error?.statusCode === 'number' ? error.statusCode : 0
    })
  })
}

export const ASR_TIMEOUT_MS = 30000

/**
 * POST /api/speech/asr：上传录音并返回 { text }。
 *
 * H5 传 PCM Blob，用 fetch + FormData 并依赖浏览器 multipart boundary；
 * 官方 App 传原生录音 stop() 返回的 { tempFilePath }，走 uni.uploadFile。
 * 原生文件若是 WAV 容器，由后端按实际文件头剥离为裸 PCM。
 * @param {Blob|{tempFilePath: string}} audio
 * @param {{ timeoutMs?: number, signal?: AbortSignal }} [options] H5 超时与外部取消信号
 */
export async function recognizeSpeech(audio, options = {}) {
  if (audio && typeof audio === 'object' && typeof audio.tempFilePath === 'string') {
    return recognizeSpeechByUploadFile(audio)
  }
  const blob = audio
  const form = new FormData()
  form.append('audio', blob, 'voice.pcm')

  // H5 fetch 不会像 uni.uploadFile 那样在超时后自动失败；这里主动中止并给出可读错误，
  // 同时允许页面卸载时通过外部 signal 取消在途识别。
  const controller = new AbortController()
  const timeoutMs = options.timeoutMs || ASR_TIMEOUT_MS
  const externalSignal = options.signal
  let timedOut = false
  const timer = setTimeout(() => {
    timedOut = true
    controller.abort()
  }, timeoutMs)
  const abortByExternal = () => controller.abort()
  if (externalSignal) {
    if (externalSignal.aborted) controller.abort()
    else externalSignal.addEventListener('abort', abortByExternal, { once: true })
  }

  let response
  let body = null
  try {
    response = await fetch(`${BASE_URL}${API.speechAsr}`, {
      method: 'POST',
      headers: {
        Accept: 'application/json',
        'X-Device-Id': getDeviceId()
      },
      body: form,
      signal: controller.signal
    })
    try {
      body = await response.json()
    } catch (error) {
      // 响应体读取期间超时/取消也要走下面的统一超时、取消分支。
      if (timedOut || externalSignal?.aborted) throw error
      body = null
    }
  } catch (error) {
    if (timedOut) {
      throw new RequestError('语音识别超时，请稍后重试', { code: 0, statusCode: 0 })
    }
    if (externalSignal?.aborted) {
      throw new RequestError('语音识别已取消', { code: 0, statusCode: 0 })
    }
    throw new RequestError('网络连接失败，请检查网络后重试', { code: 0, statusCode: 0 })
  } finally {
    clearTimeout(timer)
    externalSignal?.removeEventListener('abort', abortByExternal)
  }
  if (response.ok && body && body.code === 0) {
    return body.data
  }
  throw createAsrResponseError(body, response)
}
