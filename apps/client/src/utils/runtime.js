/**
 * 运行时后端地址配置。
 *
 * 普通 H5 开发/部署仍使用相对路径 /api 与 /static；安卓离线壳通过
 * `index.html?server=http://电脑地址:5000` 传入后端地址，使同一个 APK
 * 可以在不同 WiFi / 热点网段下使用，不需要重新打包。
 */

function normalizeServerBase(value) {
  if (!value) return ''
  try {
    const parsed = new URL(String(value).trim())
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return ''
    return parsed.origin
  } catch {
    return ''
  }
}

/** 官方 App 首次启动时使用的默认云服务器后端地址，可在“我的”页面修改。 */
export const DEFAULT_APP_SERVER = 'http://220.160.33.94:8080'
// 新存储键：避免旧版本曾保存的局域网地址覆盖新的云服务器默认地址。
const APP_STORAGE_KEY = 'zhiguo_mobile_server_v2'

/**
 * 仅安卓轻量壳可通过查询参数指定后端地址；普通 H5/Node 固定同源，避免被
 * 伪造链接里的 ?server= 改写到第三方 origin。
 * @param {string} search location.search 形式的查询串
 * @returns {string} 形如 http://192.168.1.10:5000 的 origin，或空串
 */
export function getRuntimeServerBase(
  search = typeof window !== 'undefined' ? window.location.search : ''
) {
  // 普通浏览器 H5 没有原生桥接对象：忽略 ?server=，继续使用同源 /api 与 /static。
  if (typeof window === 'undefined' || !window.ZhiguoNative) return ''
  try {
    return normalizeServerBase(new URLSearchParams(search || '').get('server'))
  } catch {
    return ''
  }
}

const queryServerBase = getRuntimeServerBase()
let activeServerBase = queryServerBase

// #ifdef APP-PLUS
if (
  !activeServerBase &&
  typeof uni !== 'undefined' &&
  typeof uni.getStorageSync === 'function'
) {
  try {
    const saved =
      typeof uni.getStorageSync === 'function'
        ? normalizeServerBase(uni.getStorageSync(APP_STORAGE_KEY))
        : ''
    activeServerBase = saved || DEFAULT_APP_SERVER
  } catch {
    activeServerBase = DEFAULT_APP_SERVER
  }
}
// #endif

export const SERVER_BASE = activeServerBase

const ENV_ASSET_BASE = import.meta.env?.VITE_ASSET_BASE || ''

/** 官方 App 保存自定义后端地址；H5/Node 环境仅做格式校验，不修改运行时地址。 */
export function saveAppServerBase(value) {
  const normalized = normalizeServerBase(value)
  if (!normalized) return ''
  // #ifdef APP-PLUS
  try {
    if (typeof uni !== 'undefined' && typeof uni.setStorageSync === 'function') {
      uni.setStorageSync(APP_STORAGE_KEY, normalized)
      activeServerBase = normalized
    }
  } catch {
    return ''
  }
  // #endif
  return normalized
}

/**
 * 把后端返回的 /static/... 图片路径转换为浏览器/安卓 WebView 可加载的地址。
 * 未配置后端 origin 时保持原相对路径，不影响桌面 H5 的 Vite 代理。
 * @param {string} path 后端返回的图片路径或完整 URL
 * @returns {string}
 */
export function assetUrl(path) {
  if (!path) return ''
  const raw = String(path)
  if (/^(?:https?:|data:|blob:)/i.test(raw)) return raw
  const base = (SERVER_BASE || ENV_ASSET_BASE || '').replace(/\/+$/, '')
  if (!base) return raw
  return `${base}/${raw.replace(/^\/+/, '')}`
}
