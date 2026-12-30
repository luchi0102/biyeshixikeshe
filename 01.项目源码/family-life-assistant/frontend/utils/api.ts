import type { ApiResult } from '~/types/api'

/** 从各类 $fetch 异常里取出后端 detail / 状态码，用于温和错误提示。 */
export function getApiErrorInfo(error: unknown): { message: string; status?: number } {
  const err = error as {
    data?: { detail?: unknown }
    statusCode?: number
    status?: number
    name?: string
    message?: string
    response?: { status?: number; _data?: { detail?: unknown } }
  } | null

  const status = err?.statusCode ?? err?.status ?? err?.response?.status
  const detail = err?.data?.detail ?? err?.response?._data?.detail

  if (typeof detail === 'string' && detail.trim()) {
    return { message: detail.trim(), status }
  }
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: string; loc?: unknown[] }
    const field = Array.isArray(first?.loc) ? String(first.loc[first.loc.length - 1] ?? '') : ''
    const label = field === 'question' ? '问题' : field === 'message' ? '消息' : '提交的内容'
    return { message: `${label}格式不太对，请检查后再试一次。`, status: status ?? 422 }
  }

  if (status === 404) return { message: '没有找到对应的内容，请确认后再试。', status }
  if (status === 422) return { message: '提交的内容格式不太对，请检查后再试一次。', status }
  if (status === 503) return { message: '家庭服务正在忙，请稍等片刻再试。', status }
  if (typeof status === 'number' && status >= 500) {
    return { message: '家庭服务暂时开小差了，请稍后重试。', status }
  }
  if (!status) {
    return {
      message: '没能连接到家庭服务。请确认 FastAPI 后端已启动（默认 http://127.0.0.1:8000），然后重试。'
    }
  }
  if (err?.name === 'FetchError' || /fetch|network|ECONN|connect|timeout/i.test(String(err?.message || ''))) {
    return {
      message: '没能连接到家庭服务。请确认 FastAPI 后端已启动（默认 http://127.0.0.1:8000），然后重试。'
    }
  }
  return { message: '家庭服务暂时没有回应，请稍后再试。', status }
}

export function apiErrorMessage(error: unknown): string {
  return getApiErrorInfo(error).message
}

/** 把一次请求收敛成 { ok, data } / { ok, message }，避免异常破坏页面渲染。 */
export async function toResult<T>(task: () => Promise<T>): Promise<ApiResult<T>> {
  try {
    return { ok: true, data: await task() }
  } catch (error) {
    const info = getApiErrorInfo(error)
    return { ok: false, message: info.message, ...(info.status ? { status: info.status } : {}) }
  }
}
