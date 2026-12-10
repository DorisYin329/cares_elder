import { Navigate, useSearchParams } from 'react-router-dom'

/** 舊路由 /manage/intake?tab=create|bind 保留相容：導向新的「新增照護對象」流程。 */
export default function AddElder() {
  const [sp] = useSearchParams()
  const t = sp.get('tab')
  return <Navigate to={t === 'bind' ? '/manage/elders/new?mode=bind' : t === 'create' ? '/manage/elders/new?mode=create' : '/manage/elders/new'} replace />
}
