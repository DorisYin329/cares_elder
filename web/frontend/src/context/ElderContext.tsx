import { createContext, useCallback, useContext, useEffect, useState, ReactNode } from 'react'
import { api } from '../api'
import { useAuth } from './AuthContext'

export type Elder = { id: string; name: string; age: number; gender: string; relationship: string; is_primary: boolean; status?: string }
type Ctx = { elders: Elder[]; selectedElderId: string | null; selected: Elder | null; setSelectedElderId: (id: string) => void; loading: boolean; refresh: (selectId?: string) => Promise<void> }
const C = createContext<Ctx>(null as any)
export const useElder = () => useContext(C)
const key = (m: string) => `carepath_elder_${m}`

export function ElderProvider({ children }: { children: ReactNode }) {
  const { member } = useAuth()
  const [elders, setElders] = useState<Elder[]>([])
  const [sel, setSel] = useState<string | null>(null)
  const [loadedFor, setLoadedFor] = useState<string | null>(null)
  // 已登入但尚未載入該使用者的授權長者之前，一律視為載入中（避免重新整理時先被誤判為「沒有長者」而導向歡迎頁）
  const loading = !!member && loadedFor !== member.member_id

  const refresh = useCallback(async (selectId?: string) => {
    if (!member) return
    const r = await api('/me/elders')
    const list: Elder[] = r.elders; setElders(list)
    let saved: string | null = null
    try { saved = localStorage.getItem(key(member.member_id)) } catch { /* ignore */ }
    // 優先：指定的長者 → 上次查看且仍有權限的長者 → 第一位授權長者
    const pick = list.find(e => e.id === selectId)?.id ?? list.find(e => e.id === saved)?.id ?? list[0]?.id ?? null
    setSel(pick)
    if (pick) try { localStorage.setItem(key(member.member_id), pick) } catch { /* ignore */ }
  }, [member])

  useEffect(() => {
    // 登出或換帳號：先清空，避免把上一位使用者的長者資料留給下一位
    setElders([]); setSel(null); setLoadedFor(null)
    if (!member) return
    const id = member.member_id
    refresh().finally(() => setLoadedFor(id))
  }, [member?.member_id])

  const set = (id: string) => { setSel(id); if (member) try { localStorage.setItem(key(member.member_id), id) } catch { /* ignore */ } }
  return <C.Provider value={{ elders, selectedElderId: sel, selected: elders.find(e => e.id === sel) ?? null, setSelectedElderId: set, loading, refresh }}>{children}</C.Provider>
}
