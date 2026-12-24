/**
 * 语音合成的短期音频地址解析。
 *
 * BASE_URL 在 H5 是相对 `/api`、在官方 App 是 `http://电脑IP:5000/api`；
 * 后端返回的 `audio_url` 以 `/speech/tts/audio/...` 开头，这里只拼接一次。
 * @param {string} baseUrl
 * @param {string} audioUrl
 */
export function resolveTtsAudioUrl(baseUrl, audioUrl) {
  const path = String(audioUrl || '').trim()
  if (!path) return ''
  if (/^https?:\/\//i.test(path)) return path
  const base = String(baseUrl || '').trim().replace(/\/+$/, '')
  return `${base}${path.startsWith('/') ? '' : '/'}${path}`
}
