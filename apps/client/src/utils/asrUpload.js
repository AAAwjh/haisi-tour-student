/**
 * 官方 App 原生录音上传的纯逻辑。
 *
 * 独立于 uni/request.js 便于 Node 单元测试；实际运行时由 api/ai.js 注入
 * uni.uploadFile 与后端地址/设备 ID，返回后端统一响应的 data。
 */

/**
 * @param {{tempFilePath: string, baseUrl: string, apiPath: string, deviceId: string}} params
 */
export function buildAppAsrUploadOptions({ tempFilePath, baseUrl, apiPath, deviceId }) {
  return {
    url: `${baseUrl}${apiPath}`,
    filePath: tempFilePath,
    name: 'audio',
    header: {
      Accept: 'application/json',
      'X-Device-Id': deviceId
    },
    timeout: 30000
  }
}

function parseUploadBody(raw) {
  if (raw && typeof raw === 'object' && !Array.isArray(raw)) return raw
  if (typeof raw !== 'string') return null
  try {
    const parsed = JSON.parse(raw)
    return parsed && typeof parsed === 'object' ? parsed : null
  } catch {
    return null
  }
}

/**
 * 把 uni.uploadFile 的成功/失败回包解析为统一结果，不吞掉后端真实提示。
 * @param {any} res uploadFile success 回调参数
 */
export function parseAsrUploadResponse(res) {
  const statusCode = Number(res?.statusCode) || 0
  const body = parseUploadBody(res?.data)
  if (statusCode >= 200 && statusCode < 300 && body && body.code === 0) {
    return { ok: true, data: body.data }
  }
  const message =
    (body && typeof body.message === 'string' && body.message) ||
    (statusCode === 503
      ? '语音服务暂时不可用'
      : statusCode === 415
        ? '录音格式不受支持'
        : '语音识别失败，请稍后重试')
  return {
    ok: false,
    message,
    code: body && typeof body.code === 'number' ? body.code : statusCode,
    data: body ? body.data : null,
    statusCode
  }
}

/**
 * 用原生 uni.uploadFile 上传本地录音文件；网络失败以固定文案拒绝。
 * @param {(options: any) => any} uploadFile
 * @param {{tempFilePath: string, baseUrl: string, apiPath: string, deviceId: string}} params
 */
export function uploadAppAudio(uploadFile, params) {
  return new Promise((resolve, reject) => {
    uploadFile({
      ...buildAppAsrUploadOptions(params),
      success(res) {
        const parsed = parseAsrUploadResponse(res)
        if (parsed.ok) {
          resolve(parsed.data)
        } else {
          const error = new Error(parsed.message)
          error.code = parsed.code
          error.data = parsed.data
          error.statusCode = parsed.statusCode
          reject(error)
        }
      },
      fail() {
        const error = new Error('网络连接失败，请检查网络后重试')
        error.code = 0
        error.statusCode = 0
        error.network = true
        reject(error)
      }
    })
  })
}
