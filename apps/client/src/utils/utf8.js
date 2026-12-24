/**
 * UTF-8 解码兼容层。
 *
 * 官方 Android App 的 WebView 不保证提供全局 TextDecoder；AI 回答的 SSE
 * 解析和普通响应体在无 TextDecoder 时不能直接抛异常。这里优先使用原生
 * TextDecoder，缺失时退回纯 JS 的流式 UTF-8 解码器（保留跨网络包拆开的
 * 多字节汉字，flush 时替换不完整序列）。
 */

const REPLACEMENT_CHAR = '\uFFFD'

/**
 * 把 ArrayBuffer / TypedArray / DataView 转成 Uint8Array 视图；不支持的输入返回 null。
 * 同时兼容跨 realm（WebView / iframe）传入的 ArrayBuffer。
 * @param {any} input
 * @returns {Uint8Array|null}
 */
export function toUint8Array(input) {
  if (input === null || input === undefined) return null
  if (ArrayBuffer.isView(input)) {
    return new Uint8Array(input.buffer, input.byteOffset, input.byteLength)
  }
  if (Object.prototype.toString.call(input) === '[object ArrayBuffer]') {
    return new Uint8Array(input)
  }
  return null
}

function isContinuationByte(byte) {
  return (byte & 0xc0) === 0x80
}

function isValidSecondByte(lead, second) {
  if (!isContinuationByte(second)) return false
  if (lead === 0xe0) return second >= 0xa0
  if (lead === 0xed) return second <= 0x9f
  if (lead === 0xf0) return second >= 0x90
  if (lead === 0xf4) return second <= 0x8f
  return true
}

function sequenceLength(lead) {
  if (lead >= 0xc2 && lead <= 0xdf) return 2
  if (lead >= 0xe0 && lead <= 0xef) return 3
  if (lead >= 0xf0 && lead <= 0xf4) return 4
  return 0
}

/**
 * 纯 JS 流式 UTF-8 解码器，接口对齐 TextDecoder 的本项目用法：
 * - decode(bytes) 接收一块字节，保留末尾未完成的多字节序列；
 * - decode() 无参数表示流结束（flush），替换未完成的序列。
 */
export function createFallbackUtf8Decoder() {
  let pending = new Uint8Array(0)
  let atStart = true
  let finished = false

  function decodeChunk(input) {
    if (finished) return ''
    const final = input === undefined
    if (!final && input !== null) {
      const incoming = toUint8Array(input)
      if (!incoming) throw new TypeError('UTF-8 解码只接受 ArrayBuffer 或 TypedArray')
      if (incoming.length > 0) {
        const combined = new Uint8Array(pending.length + incoming.length)
        combined.set(pending)
        combined.set(incoming, pending.length)
        pending = combined
      }
    }
    if (final) finished = true

    let start = 0
    if (atStart) {
      if (pending.length > 0 && pending[0] !== 0xef) {
        atStart = false
      } else if (pending.length >= 3) {
        if (pending[0] === 0xef && pending[1] === 0xbb && pending[2] === 0xbf) start = 3
        atStart = false
      } else if (pending.length === 0) {
        atStart = false
      } else if (final) {
        atStart = false
      } else {
        return ''
      }
    }

    const bytes = pending
    const length = bytes.length
    let output = ''
    let index = start
    pending = new Uint8Array(0)
    while (index < length) {
      const lead = bytes[index]
      if (lead < 0x80) {
        output += String.fromCharCode(lead)
        index += 1
        continue
      }
      const size = sequenceLength(lead)
      if (!size) {
        output += REPLACEMENT_CHAR
        index += 1
        continue
      }
      const available = Math.min(size, length - index)
      let validPrefix = true
      if (available >= 2 && !isValidSecondByte(lead, bytes[index + 1])) validPrefix = false
      for (let offset = 2; offset < available && validPrefix; offset += 1) {
        if (!isContinuationByte(bytes[index + offset])) validPrefix = false
      }
      if (!validPrefix) {
        output += REPLACEMENT_CHAR
        index += 1
        continue
      }
      if (length - index < size) {
        if (!final) {
          pending = bytes.slice(index)
          break
        }
        output += REPLACEMENT_CHAR
        break
      }
      let codePoint = lead & (size === 2 ? 0x1f : size === 3 ? 0x0f : 0x07)
      for (let offset = 1; offset < size; offset += 1) {
        codePoint = (codePoint << 6) | (bytes[index + offset] & 0x3f)
      }
      if (
        codePoint > 0x10ffff ||
        (codePoint >= 0xd800 && codePoint <= 0xdfff) ||
        (size === 3 && codePoint < 0x800) ||
        (size === 4 && codePoint < 0x10000)
      ) {
        output += REPLACEMENT_CHAR
        index += 1
        continue
      }
      output += String.fromCodePoint(codePoint)
      index += size
    }
    return output
  }

  return { decode: decodeChunk }
}

/**
 * 创建项目用 UTF-8 解码器：优先原生 TextDecoder，不存在时使用纯 JS 兜底。
 */
export function createUtf8Decoder() {
  if (typeof TextDecoder === 'function') {
    try {
      const nativeDecoder = new TextDecoder('utf-8')
      return {
        decode(input) {
          if (input === undefined) return nativeDecoder.decode()
          return nativeDecoder.decode(input, { stream: true })
        }
      }
    } catch {
      // 某些旧 WebView 暴露 TextDecoder 但不可构造，继续走纯 JS 实现。
    }
  }
  return createFallbackUtf8Decoder()
}

/**
 * 一次性把完整字节块解码为字符串（用于非流式响应体/错误 JSON）。
 * @param {ArrayBuffer|ArrayBufferView} input
 */
export function decodeUtf8(input) {
  if (input === null || input === undefined) return ''
  if (typeof TextDecoder === 'function') {
    try {
      return new TextDecoder('utf-8').decode(input)
    } catch {
      // 旧 WebView 的 TextDecoder 可能不接受跨 realm 输入，走兜底。
    }
  }
  const bytes = toUint8Array(input)
  if (!bytes) return ''
  const decoder = createFallbackUtf8Decoder()
  return decoder.decode(bytes) + decoder.decode()
}
