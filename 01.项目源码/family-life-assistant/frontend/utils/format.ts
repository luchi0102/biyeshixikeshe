/** 拾光家 · 展示层格式化工具（纯函数，SSR / 客户端一致） */

const HTML_ESCAPES: Record<string, string> = {
  '&': '&amp;',
  '<': '&lt;',
  '>': '&gt;',
  '"': '&quot;',
  "'": '&#39;'
}

export function escapeHtml(input: unknown): string {
  return String(input ?? '').replace(/[&<>"']/g, (char) => HTML_ESCAPES[char] || char)
}

/**
 * 把回答转成安全的展示 HTML：
 * 先完全转义，再把契约里的 [片段N] 引用标记渲染成小书签上标，换行保留。
 */
export function renderAnswer(input: string | null | undefined): string {
  const escaped = escapeHtml(input ?? '')
  return escaped
    .replace(/\[片段\s*(\d+)\]/g, '<sup class="citation-mark" title="引用片段 $1">$1</sup>')
    .replace(/\r?\n/g, '<br>')
}

function shanghaiParts(value: string | number | Date): Record<string, string> | null {
  const date = value instanceof Date ? value : new Date(value)
  if (Number.isNaN(date.getTime())) return null
  try {
    const formatter = new Intl.DateTimeFormat('zh-CN', {
      timeZone: 'Asia/Shanghai',
      year: 'numeric',
      month: 'numeric',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
      hourCycle: 'h23'
    })
    return Object.fromEntries(formatter.formatToParts(date).map((part) => [part.type, part.value]))
  } catch {
    return null
  }
}

/** 12月28日 10:00 */
export function formatDateTime(value?: string | number | Date | null, fallback = ''): string {
  if (value === null || value === undefined || value === '') return fallback
  const parts = shanghaiParts(value)
  if (!parts) return typeof value === 'string' ? value : fallback
  return `${parts.month}月${parts.day}日 ${parts.hour}:${parts.minute}`
}

/** 2026年12月28日 */
export function formatDate(value?: string | number | Date | null, fallback = ''): string {
  if (value === null || value === undefined || value === '') return fallback
  const parts = shanghaiParts(value)
  if (!parts) return typeof value === 'string' ? value : fallback
  return `${parts.year}年${parts.month}月${parts.day}日`
}

/** 14:05（聊天时间戳） */
export function formatClock(value?: string | number | Date | null): string {
  if (!value) return ''
  const parts = shanghaiParts(value)
  if (!parts) return ''
  return `${parts.hour}:${parts.minute}`
}

/** 820 → 820 ms；1350 → 1.35 s */
export function formatLatency(ms?: number | null): string {
  if (ms === null || ms === undefined || Number.isNaN(Number(ms))) return ''
  const value = Number(ms)
  if (value < 1000) return `${Math.round(value)} ms`
  return `${(value / 1000).toFixed(2)} s`
}

/** 0.9512 → 0.951 */
export function formatScore(score?: number | null, digits = 3): string {
  if (score === null || score === undefined || Number.isNaN(Number(score))) return '—'
  return Number(score).toFixed(digits)
}

/** 把 [0,1] 的分数映射为进度条宽度百分比 */
export function scorePercent(score?: number | null): number {
  if (score === null || score === undefined || Number.isNaN(Number(score))) return 0
  return Math.max(0, Math.min(100, Math.round(Number(score) * 100)))
}

/** "540.00" → "¥540.00" */
export function formatMoney(amount?: string | number | null): string {
  if (amount === null || amount === undefined || amount === '') return ''
  const numeric = typeof amount === 'number' ? amount : Number(amount)
  if (Number.isNaN(numeric)) return `¥${amount}`
  return `¥${numeric.toFixed(2)}`
}

export function formatJson(value: unknown): string {
  if (value === null || value === undefined) return '（无参数）'
  if (typeof value === 'string') return value
  try {
    return JSON.stringify(value, null, 2) ?? String(value)
  } catch {
    return String(value)
  }
}

/** 生成 ${memberId}-xxxxxx 形式的新会话 thread_id，保留 memberId 以便继续召回长期画像 */
export function makeThreadId(memberId: string): string {
  const alphabet = 'abcdefghjkmnpqrstuvwxyz23456789'
  let suffix = ''
  const cryptoApi = typeof globalThis.crypto !== 'undefined' ? globalThis.crypto : null
  if (cryptoApi && typeof cryptoApi.getRandomValues === 'function') {
    const buffer = new Uint8Array(6)
    cryptoApi.getRandomValues(buffer)
    suffix = Array.from(buffer, (byte) => alphabet[byte % alphabet.length]).join('')
  } else {
    suffix = Math.random().toString(36).slice(2, 8).padEnd(6, '0')
  }
  return `${memberId}-${suffix}`
}

/** 从 thread_id 前缀推断成员 id（用于展示/带参） */
export function inferMemberFromThread(threadId: string, memberIds: string[]): string | null {
  const normalized = String(threadId || '')
  const hit = memberIds.find((id) => normalized === id || normalized.startsWith(`${id}-`))
  return hit || null
}

/** 把长 thread_id 缩短一点用于 chip 展示（完整值仍通过 title 可见） */
export function shortThreadId(threadId: string, max = 22): string {
  const value = String(threadId || '')
  return value.length > max ? `${value.slice(0, max - 1)}…` : value
}

/** 为元素生成按序递增的入场延迟（毫秒） */
export function staggerDelay(index: number, step = 70, base = 0): string {
  return `${base + index * step}ms`
}
