import { Spin } from 'antd'
import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'

/** 未登入導向 /login（並記住原本要去的頁面）。實際權限仍由後端每個 API 驗證，這裡只負責畫面導向。 */
export default function ProtectedRoute() {
  const { isAuthenticated, isLoading } = useAuth()
  const loc = useLocation()
  if (isLoading) return <div className="p-20 text-center"><Spin /></div>
  if (!isAuthenticated) return <Navigate to="/login" replace state={{ from: loc.pathname + loc.search }} />
  return <Outlet />
}

export function PublicOnlyRoute() {
  const { isAuthenticated, isLoading } = useAuth()
  if (isLoading) return <div className="p-20 text-center"><Spin /></div>
  return isAuthenticated ? <Navigate to="/" replace /> : <Outlet />
}
