import { Routes, Route, Navigate } from 'react-router-dom'
import ProtectedRoute, { PublicOnlyRoute } from './components/ProtectedRoute'
import ElderGate from './components/ElderGate'
import Register from './pages/Register'
import ForgotPassword from './pages/ForgotPassword'
import Welcome from './pages/Welcome'
import AddElder from './pages/AddElder'
import NewElder from './pages/NewElder'
import ElderProfile from './pages/ElderProfile'
import Interview from './pages/Interview'
import Layout from './layout/Layout'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import Notifications from './pages/Notifications'
import LocationMap from './pages/LocationMap'
import Summaries from './pages/Summaries'
import Analytics from './pages/Analytics'
import Reschedule from './pages/Reschedule'
import KnownPlaces from './pages/KnownPlaces'
import ManageElders from './pages/ManageElders'
import ManageFamily from './pages/ManageFamily'
import Settings from './pages/Settings'

export default function App() {
  return (
    <Routes>
      <Route element={<PublicOnlyRoute />}>
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
      </Route>
      <Route element={<ProtectedRoute />}>
      <Route element={<Layout />}>
      <Route element={<ElderGate />}>
        <Route path="welcome" element={<Welcome />} />
        <Route index element={<Dashboard />} />
        <Route path="location" element={<LocationMap mode="live" />} />
        <Route path="history" element={<LocationMap mode="history" />} />
        <Route path="places" element={<KnownPlaces />} />
        <Route path="reschedule" element={<Reschedule />} />
        <Route path="notifications" element={<Notifications />} />
        <Route path="analytics" element={<Analytics />} />
        <Route path="summaries" element={<Summaries />} />
        <Route path="feedback" element={<Navigate to="/notifications?records=1" replace />} />
        <Route path="manage/elders" element={<ManageElders />} />
        <Route path="manage/elders/new" element={<NewElder />} />
        <Route path="manage/elders/:id" element={<ElderProfile />} />
        <Route path="manage/intake" element={<AddElder />} />
        <Route path="manage/interview" element={<Interview />} />
        <Route path="manage/family" element={<ManageFamily />} />
        <Route path="manage/settings" element={<Settings />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
      </Route>
      </Route>
    </Routes>
  )
}
