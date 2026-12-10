import { useState } from 'react'
import { Layout as ALayout, Menu, Dropdown, Button, Tag, Drawer, Grid } from 'antd'
import { BellOutlined, HomeOutlined, EnvironmentOutlined, HistoryOutlined, PushpinOutlined, CalendarOutlined, BarChartOutlined, FileTextOutlined, MessageOutlined, UserOutlined, UserAddOutlined, TeamOutlined, SettingOutlined, MenuOutlined } from '@ant-design/icons'
import { Outlet, useLocation, useNavigate } from 'react-router-dom'
import NotificationBell from '../components/NotificationBell'
import { useAuth } from '../context/AuthContext'
import { useElder } from '../context/ElderContext'
import { MENU } from './menu'

const ICON: Record<string, any> = { home: <HomeOutlined />, env: <EnvironmentOutlined />, history: <HistoryOutlined />, pin: <PushpinOutlined />, cal: <CalendarOutlined />, bell: <BellOutlined />, chart: <BarChartOutlined />, file: <FileTextOutlined />, msg: <MessageOutlined />, user: <UserOutlined />, add: <UserAddOutlined />, team: <TeamOutlined />, set: <SettingOutlined /> }

/** 子頁（如 /manage/elders/E001）也要讓對應的 Sidebar 項目維持選取。 */
const ALL_PATHS = MENU.flatMap(g => g.items.map(i => i.path))
const activeKey = (p: string) => ALL_PATHS.filter(x => x === p || (x !== '/' && p.startsWith(x + '/'))).sort((a, b) => b.length - a.length)[0] ?? p

function SideMenu({ onNav }: { onNav?: () => void }) {
  const nav = useNavigate(); const loc = useLocation()
  const items = MENU.map(g => ({ type: 'group' as const, key: g.group, label: g.group, children: g.items.map(i => ({ key: i.path, icon: ICON[i.icon], label: i.label })) }))
  return <Menu mode="inline" selectedKeys={[activeKey(loc.pathname)]} items={items} style={{ borderInlineEnd: 0, background: 'transparent' }} onClick={e => { nav(e.key); onNav?.() }} />
}

export default function Layout() {
  const { currentUser: member, logout, dataLabel, isDemo } = useAuth()
  const { selectedElderId } = useElder()
  const nav = useNavigate(); const loc = useLocation()
  const mobile = !Grid.useBreakpoint().md
  const [open, setOpen] = useState(false)

  const logo = <div className="px-5 py-4 text-lg font-semibold text-brand-700">CarePath <span className="text-xs font-normal text-gray-500">智慧照護平台</span></div>
  return (
    <ALayout style={{ minHeight: '100vh', background: 'transparent' }}>
      {!mobile && <ALayout.Sider width={230} theme="light" style={{ background: '#fff', borderRight: '1px solid #e3ede7' }}>{logo}<SideMenu /></ALayout.Sider>}
      {mobile && <Drawer placement="left" open={open} onClose={() => setOpen(false)} width={250} styles={{ body: { padding: 0 } }}>{logo}<SideMenu onNav={() => setOpen(false)} /></Drawer>}
      <ALayout style={{ background: 'transparent' }}>
        <ALayout.Header style={{ background: '#fff', borderBottom: '1px solid #e3ede7', padding: '0 16px', display: 'flex', alignItems: 'center', gap: 12, height: 60 }}>
          {mobile && <Button type="text" icon={<MenuOutlined />} onClick={() => setOpen(true)} />}
          {isDemo && <Tag color="orange" style={{ marginInlineEnd: 0 }}>{mobile ? '展示' : `展示模式 · ${dataLabel}`}</Tag>}
          <div style={{ flex: 1 }} />
          <NotificationBell />
          <Dropdown menu={{ items: [{ key: 'set', label: '帳號設定', onClick: () => nav('/manage/settings') }, { key: 'out', label: '登出', onClick: async () => { await logout(); nav('/login', { replace: true }) } }] }}><Button type="text">{member?.name}</Button></Dropdown>
        </ALayout.Header>
        <ALayout.Content style={{ padding: mobile ? 12 : 24 }}><Outlet key={loc.pathname.startsWith('/manage/elders') || loc.pathname === '/notifications' ? 'static-page' : (selectedElderId ?? 'none')} /></ALayout.Content>
      </ALayout>
    </ALayout>
  )
}
