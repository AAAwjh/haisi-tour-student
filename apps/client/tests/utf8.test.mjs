import assert from 'node:assert/strict'
import test from 'node:test'
import {
  createFallbackUtf8Decoder,
  createUtf8Decoder,
  decodeUtf8,
  toUint8Array
} from '../src/utils/utf8.js'
import { createSseParser } from '../src/utils/stream.js'

function withMissingTextDecoder(run) {
  const original = globalThis.TextDecoder
  try {
    globalThis.TextDecoder = undefined
    return run()
  } finally {
    globalThis.TextDecoder = original
  }
}

test('原生与纯 JS UTF-8 解码都能处理跨块拆开的三字节/四字节字符', () => {
  const text = '故宫博物院：语音提问🎙️与AI导游'
  const bytes = new TextEncoder().encode(text)
  for (const decoder of [createUtf8Decoder(), createFallbackUtf8Decoder()]) {
    let output = ''
    for (const byte of bytes) output += decoder.decode(Uint8Array.of(byte))
    output += decoder.decode()
    assert.equal(output, text)
  }
})

test('纯 JS 兜底解码器去掉 UTF-8 BOM、容忍非法字节并替换截断序列', () => {
  const withBom = new TextEncoder().encode('\uFEFF你好')
  const decoder = createFallbackUtf8Decoder()
  let output = ''
  for (const byte of withBom) output += decoder.decode(Uint8Array.of(byte))
  output += decoder.decode()
  assert.equal(output, '你好')

  const invalid = createFallbackUtf8Decoder()
  assert.equal(
    invalid.decode(Uint8Array.from([0x41, 0xff, 0xc0, 0xaf, 0x42])) + invalid.decode(),
    `A${'\uFFFD'.repeat(3)}B`
  )

  const truncated = createFallbackUtf8Decoder()
  assert.equal(truncated.decode(Uint8Array.from([0x41, 0xe4, 0xbd])) + truncated.decode(), 'A\uFFFD')
})

test('TextDecoder 全局缺失时 decodeUtf8 与视图偏移解码仍正常', () => {
  const text = '全国景点打卡'
  const raw = new TextEncoder().encode(`xx${text}yy`)
  const view = new Uint8Array(raw.buffer, 2, raw.length - 4)
  const standalone = new TextEncoder().encode(text).slice().buffer
  const result = withMissingTextDecoder(() => {
    assert.equal(decodeUtf8(view), text)
    assert.equal(toUint8Array(view).length, raw.length - 4)
    return decodeUtf8(standalone)
  })
  assert.equal(result, text)
})

test('TextDecoder 全局缺失时 SSE 解析器可按任意字节边界还原中文并处理 CRLF', () => {
  withMissingTextDecoder(() => {
    const events = []
    const parser = createSseParser((event, data) => events.push([event, data]))
    const stream =
      'event: meta\r\ndata: {"conversation_id":"c1"}\r\n\r\n' +
      'event: delta\ndata: {"content":"故宫博物院"}\n\n' +
      'event: delta\ndata: {"content":"值得一去🎉"}\n\n' +
      'event: done\ndata: {"status":"done"}'
    const bytes = new TextEncoder().encode(stream)
    for (let i = 0; i < bytes.length; i += 5) {
      const part = bytes.slice(i, i + 5)
      parser.push(part.buffer)
    }
    parser.flush()
    assert.deepEqual(events, [
      ['meta', { conversation_id: 'c1' }],
      ['delta', { content: '故宫博物院' }],
      ['delta', { content: '值得一去🎉' }],
      ['done', { status: 'done' }]
    ])
  })
})

test('SSE 解析器继续接受字符串块并忽略单帧噪声', () => {
  const events = []
  const parser = createSseParser((event, data) => events.push([event, data]))
  parser.push('event: delta\ndata: {坏JSON}\n\nevent: tool\n')
  parser.push('data: {"status":"call","label":"讲解景点"}\n\n')
  parser.flush()
  assert.deepEqual(events, [['tool', { status: 'call', label: '讲解景点' }]])
})
