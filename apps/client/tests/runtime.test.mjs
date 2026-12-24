import test from 'node:test'
import assert from 'node:assert/strict'
import { assetUrl, DEFAULT_APP_SERVER, getRuntimeServerBase } from '../src/utils/runtime.js'

function withNativeShell(run) {
  const hadWindow = Object.prototype.hasOwnProperty.call(globalThis, 'window')
  const previous = globalThis.window
  globalThis.window = { ZhiguoNative: {}, location: { search: '' } }
  try {
    return run()
  } finally {
    if (hadWindow) globalThis.window = previous
    else delete globalThis.window
  }
}

test('官方 App 默认后端指向已部署的云服务器 H5/API 入口', () => {
  assert.equal(DEFAULT_APP_SERVER, 'http://220.160.33.94:8080')
  assert.equal(new URL(DEFAULT_APP_SERVER).origin, 'http://220.160.33.94:8080')
})

test('安卓轻量壳参数解析后端 origin 并去掉路径与末尾斜杠', () => {
  withNativeShell(() => {
    assert.equal(
      getRuntimeServerBase('?server=http%3A%2F%2F10.192.38.116%3A5000%2Fapi%2F'),
      'http://10.192.38.116:5000'
    )
    assert.equal(getRuntimeServerBase('?server=https://tour.example.edu/api'), 'https://tour.example.edu')
  })
})

test('普通 H5 与 Node 环境忽略 ?server=，固定同源', () => {
  assert.equal(getRuntimeServerBase('?server=https://example.com'), '')
  assert.equal(getRuntimeServerBase('?server=http://192.168.1.10:5000'), '')
  assert.equal(getRuntimeServerBase('https://example.com'), '')
  assert.equal(getRuntimeServerBase(''), '')

  // 有 window 但没有原生桥接对象的普通浏览器同样不读取参数。
  const hadWindow = Object.prototype.hasOwnProperty.call(globalThis, 'window')
  const previous = globalThis.window
  globalThis.window = { location: { search: '?server=https://example.com' } }
  try {
    assert.equal(getRuntimeServerBase(), '')
  } finally {
    if (hadWindow) globalThis.window = previous
    else delete globalThis.window
  }
})

test('无参数或非法协议时保持相对路径', () => {
  assert.equal(getRuntimeServerBase(''), '')
  assert.equal(getRuntimeServerBase('?server=not-a-url'), '')
  withNativeShell(() => {
    assert.equal(getRuntimeServerBase('?server=file%3A%2F%2F%2Fetc%2Fpasswd'), '')
    assert.equal(getRuntimeServerBase('?server=not-a-url'), '')
    assert.equal(getRuntimeServerBase('?server=javascript%3Aalert(1)'), '')
    assert.equal(getRuntimeServerBase(''), '')
  })
})

test('未配置后端地址时场景图保持 /static 相对路径', () => {
  assert.equal(assetUrl('/static/scenes/gugong.jpg'), '/static/scenes/gugong.jpg')
  assert.equal(assetUrl(''), '')
  assert.equal(assetUrl('https://example.com/a.jpg'), 'https://example.com/a.jpg')
})
