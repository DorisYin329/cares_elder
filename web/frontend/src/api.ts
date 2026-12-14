export type Meta = { data_mode: 'demo' | 'real'; data_label: string }

// 登入憑證是伺服器設定的 HttpOnly Cookie，前端讀不到也不儲存；只在記憶體保存 CSRF token。
let csrf: string | null = null
export const setCsrf = (t: string | null) => { csrf = t }
let onUnauthorized: (() => void) | null = null
export const setUnauthorizedHandler = (f: (() => void) | null) => { onUnauthorized = f }

export class ApiError extends Error {
  constructor(public status: number, msg: string, public field?: string) { super(msg) }
}

export async function api<T = any>(path: string, opts: { method?: string; body?: unknown } = {}): Promise<T> {
  const method = opts.method ?? 'GET'
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  if (method !== 'GET' && csrf) headers['X-CSRF-Token'] = csrf
  const r = await fetch(import.meta.env.BASE_URL + 'api' + path, { method, headers, credentials: 'same-origin', body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined })
  const j = await r.json().catch(() => ({}))
  if (r.status === 401 && !path.startsWith('/auth/login')) onUnauthorized?.()
  if (!r.ok) throw new ApiError(r.status, j.error || '請求失敗', j.field)
  return j
}
