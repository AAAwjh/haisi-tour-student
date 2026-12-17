/**
 * 任务四用户端 AI 接口：欢迎信息（普通 JSON）与流式问答（SSE）。
 *
 * 职责：欢迎接口复用 utils/request；问答用 uni.request 的 enableChunked + onChunkReceived
 * 逐块交给 utils/stream.js 解析，避免等整段回答结束才显示。
 * 依赖：@haisi/starter-contracts、utils/request、utils/device、utils/stream。
 * 被谁依赖：pages/ai/ai.vue。
 */

import { API } from '@haisi/starter-contracts'
import { BASE_URL, RequestError, get } from '../utils/request'
import { getDeviceId } from '../utils/device'
import { createSseParser } from '../utils/stream'

const STATUS_MESSAGES = {
  400: '请求参数有误，请检查问题后重试',
  403: '账号已被停用',
  404: '景点不存在或已下架',
  429: '提问太频繁了，请稍后再试',
  503: 'AI 服务暂时不可用，请稍后重试'
}

function decodeChunk(chunk) {
  if (typeof chunk === 'string') return chunk
  if (chunk instanceof ArrayBuffer) {
    return new TextDecoder('utf-8').decode(new Uint8Array(chunk))
  }
  if (ArrayBuffer.isView(chunk)) {
    return new TextDecoder('utf-8').decode(chunk)
  }
  return ''
}

/**
 * 只把“明确的 JSON 对象”当响应体；SSE 文本不是 JSON，会返回 null。
 * @param {any} raw uni.request 的 res.data
 * @returns {object|null}
 */
function asJsonObject(raw) {
  if (!raw) return null
  if (typeof raw === 'object' && !(raw instanceof ArrayBuffer) && !ArrayBuffer.isView(raw)) {
    return raw
  }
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
      receivedChunk = true
      parser.push(event?.data)
    })
  }
  return task
}
