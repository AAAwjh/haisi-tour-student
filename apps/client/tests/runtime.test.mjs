import test from 'node:test'
import assert from 'node:assert/strict'
import { assetUrl, DEFAULT_APP_SERVER, getRuntimeServerBase } from '../src/utils/runtime.js'

test('官方 App 默认后端指向已部署的云服务器 H5/API 入口', () => {
  assert.equal(DEFAULT_APP_SERVER, 'http://220.160.33.94:8080')
  assert.equal(new URL(DEFAULT_APP_SERVER).origin, 'http://220.160.33.94:8080')
})

test('安卓壳参数解析后端 origin 并去掉路径与末尾斜杠', () => {
  assert.equal(
    getRuntimeServerBase('?server=http%3A%2F%2F10.192.38.116%3A5000%2Fapi%2F'),
    'http://10.192.38.116:5000'
  )
  assert.equal(getRuntimeServerBase('?server=https://tour.example.edu/api'), 'https://tour.example.edu')
})

test('无参数或非法协议时保持普通 H5 相对路径', () => {
  assert.equal(getRuntimeServerBase(''), '')
  assert.equal(getRuntimeServerBase('?server=file%3A%2F%2F%2Fetc%2Fpasswd'), '')
  assert.equal(getRuntimeServerBase('?server=not-a-url'), '')
  assert.equal(getRuntimeServerBase('?server=javascript%3Aalert(1)'), '')
})

test('未配置后端地址时场景图保持 /static 相对路径', () => {
  assert.equal(assetUrl('/static/scenes/gugong.jpg'), '/static/scenes/gugong.jpg')
  assert.equal(assetUrl(''), '')
  assert.equal(assetUrl('https://example.com/a.jpg'), 'https://example.com/a.jpg')
})
