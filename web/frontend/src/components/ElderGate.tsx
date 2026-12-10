import { Spin } from 'antd'
import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { useElder } from '../context/ElderContext'

const OPEN = ['/welcome', '/manage/intake', '/manage/settings', '/manage/elders']
const isOpen = (p: string) => OPEN.includes(p) || p === '/manage/elders/new'   // 沒有長者時只開放新增流程；/manage/elders/<id> 需要有授權的長者

/** 尚未綁定任何長者時，只開放歡迎頁／新增綁定／帳號設定；其他頁面導向歡迎頁，不顯示任何假資料。 */
export default function ElderGate() {
  const { elders, loading } = useElder()
  const { pathname } = useLocation()
  if (loading) return <div className="p-20 text-center"><Spin /></div>
  if (elders.length === 0 && !isOpen(pathname)) return <Navigate to="/welcome" replace />
  if (elders.length > 0 && pathname === '/welcome') return <Navigate to="/" replace />
  return <Outlet />
}
