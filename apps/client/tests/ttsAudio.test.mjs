import assert from 'node:assert/strict'
import test from 'node:test'
import { resolveTtsAudioUrl } from '../src/utils/tts.js'

test('App 语音合成 URL 拼接保留 /api 前缀且不重复斜杠', () => {
  assert.equal(
    resolveTtsAudioUrl('http://10.192.38.116:5000/api', '/speech/tts/audio/token.mp3'),
    'http://10.192.38.116:5000/api/speech/tts/audio/token.mp3'
  )
  assert.equal(
    resolveTtsAudioUrl('http://10.192.38.116:5000/api/', 'speech/tts/audio/token.mp3'),
    'http://10.192.38.116:5000/api/speech/tts/audio/token.mp3'
  )
  assert.equal(
    resolveTtsAudioUrl('/api', '/speech/tts/audio/token.mp3'),
    '/api/speech/tts/audio/token.mp3'
  )
})

test('语音地址已为绝对 URL 时原样返回，空地址保持空', () => {
  assert.equal(
    resolveTtsAudioUrl('http://10.192.38.116:5000/api', 'https://audio.example/a.mp3'),
    'https://audio.example/a.mp3'
  )
  assert.equal(resolveTtsAudioUrl('/api', ''), '')
})
