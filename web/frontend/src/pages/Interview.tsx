import { Navigate } from 'react-router-dom'
import { Spin } from 'antd'
import { useElder } from '../context/ElderContext'

/** 舊路由 /manage/interview 保留相容：導向目前長者的「生活習慣訪談」分頁（訪談已整合進照護對象管理）。 */
export default function Interview() {
  const { selected, loading } = useElder()
  if (loading) return <Spin />
  return <Navigate to={selected ? `/manage/elders/${selected.id}?tab=interview` : '/manage/elders'} replace />
}
