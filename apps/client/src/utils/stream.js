/**
 * 任务四：用户端 SSE 增量解析器。
 *
 * 职责：把 uni.request.onChunkReceived 的字节块/字符串块按空行切帧，解析 event + data（JSON）。
 * 依赖：utils/utf8.js（原生 TextDecoder 或纯 JS 流式兜底）；只处理数据，不发请求。
 * 被谁依赖：api/ai.js 的 streamAiChat。
 * 关键约束：UTF-8 汉字可能被切在两个网络包里，必须用流式解码；JSON 解析失败的单帧直接忽略，
 * 不让一条噪声把整段回答打断。
 */
import { createUtf8Decoder, toUint8Array } from './utf8.js'

/**
 * @param {(event: string, data: any) => void} onEvent 每解析出一帧就回调；event 缺省为 message
 * @returns {{ push: (chunk: any) => void, flush: () => void }} 推入网络块与结束冲刷
 */
export function createSseParser(onEvent) {
  const decoder = createUtf8Decoder()
  let buffer = ''

  function emitFrame(rawFrame) {
    let eventName = 'message'
    const dataLines = []
    const lines = rawFrame.split('\n')
    lines.forEach((line) => {
      if (line.startsWith('event:')) {
        eventName = line.slice(6).trim() || 'message'
      } else if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).trim())
      }
    })
    if (!dataLines.length) return
    let data
    try {
      data = JSON.parse(dataLines.join('\n'))
    } catch (error) {
      return
    }
    onEvent(eventName, data)
  }

  function feedText(text) {
    if (!text) return
    buffer = (buffer + text).replace(/\r\n/g, '\n')
    const frames = buffer.split('\n\n')
    buffer = frames.pop() || ''
    frames.forEach((frame) => {
      if (frame.trim()) emitFrame(frame)
    })
  }

  return {
    push(chunk) {
      if (chunk === null || chunk === undefined) return
      if (typeof chunk === 'string') {
        feedText(chunk)
        return
      }
      const bytes = toUint8Array(chunk)
      if (bytes) feedText(decoder.decode(bytes))
    },
    flush() {
      const tail = decoder.decode()
      if (tail) feedText(tail)
      if (buffer.trim()) {
        const rest = buffer
        buffer = ''
        emitFrame(rest)
      }
    }
  }
}
