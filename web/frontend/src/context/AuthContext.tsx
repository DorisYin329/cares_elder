import { createContext, useCallback, useContext, useEffect, useState, ReactNode } from 'react'
import { api, setCsrf, setUnauthorizedHandler } from '../api'

export type Member = { member_id: string; name: string; email: string | null; phone: string | null; notify_channel: string; email_verified: boolean }
export type AuthConfig = { mode: string; demo_quick_login: boolean; registration_enabled: boolean; forgot_password_enabled: boolean; policies_ready: boolean }
export type RegisterPayload = { name: string; email: string; phone?: string; password: string; confirm_password: string; agree_terms: boolean }
type Ctx = {
  currentUser: Member | null; isAuthenticated: boolean; isLoading: boolean; config: AuthConfig | null
  login: (email: string, password: string) => Promise<void>
  register: (p: RegisterPayload) => Promise<void>
  logout: () => Promise<void>
  fetchCurrentUser: () => Promise<void>
  demoLogin: (memberId: string) => Promise<void>
  dataLabel: string; isDemo: boolean
  member: Member | null; ready: boolean   // 既有程式沿用的別名
}
const C = createContext<Ctx>(null as any)
export const useAuth = () => useContext(C)
const ELDER_KEY = 'carepath_elder_'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<Member | null>(null)
  const [isLoading, setLoading] = useState(true)
  const [config, setConfig] = useState<AuthConfig | null>(null)
  const [dataLabel, setLabel] = useState('')
  const [isDemo, setDemo] = useState(true)

  const apply = (r: any) => { setCsrf(r.csrf_token ?? null); setUser(r.member); if (r.data_label) setLabel(r.data_label); if (r.data_mode) setDemo(r.data_mode === 'demo') }
  const clear = useCallback(() => {
    // 登出／失效：清除使用者、CSRF 與長者選擇，避免殘留給下一位使用者
    try { Object.keys(localStorage).filter(k => k.startsWith(ELDER_KEY)).forEach(k => localStorage.removeItem(k)) } catch { /* ignore */ }
    setCsrf(null); setUser(null)
  }, [])

  const fetchCurrentUser = useCallback(async () => {
    try { apply(await api('/auth/me')) } catch { clear() }
  }, [clear])

  useEffect(() => {
    setUnauthorizedHandler(clear)
    api('/auth/config').then(setConfig).catch(() => setConfig(null))
    fetchCurrentUser().finally(() => setLoading(false))
    return () => setUnauthorizedHandler(null)
  }, [])

  const login = async (email: string, password: string) => { apply(await api('/auth/login', { method: 'POST', body: { email, password } })) }
  const register = async (p: RegisterPayload) => { await api('/auth/register', { method: 'POST', body: p }) }
  const logout = async () => { try { await api('/auth/logout', { method: 'POST' }) } catch { /* 即使失敗也清除本機狀態 */ } clear() }
  const demoLogin = async (memberId: string) => { apply(await api('/auth/demo-login', { method: 'POST', body: { member_id: memberId } })) }

  return <C.Provider value={{ currentUser: user, isAuthenticated: !!user, isLoading, config, login, register, logout, fetchCurrentUser, demoLogin, dataLabel, isDemo, member: user, ready: !isLoading }}>{children}</C.Provider>
}
