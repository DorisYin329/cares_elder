import { useCallback, useEffect, useState } from 'react'
import { Badge, Button, Empty, Grid, Popover, Select, Spin, Tag } from 'antd'
import { BellOutlined, CheckCircleOutlined, CheckOutlined, RightOutlined, WarningOutlined } from '@ant-design/icons'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { api } from '../api'
import { useElder } from '../context/ElderContext'
import { KIND_TAG, notifTime, riskStyle } from './riskStyle'

type Notif = { notification_id: string; elder_id: string; elder_name: string; date: string; risk_level: string; sent_at: string | null; read_at: string | null; kind: string; brief: string | null }

const UNREAD_DOT = '#5b9bd5'
const READ_BG = '#f3f4f3'
const READ_TEXT = '#9aa09b'

function Row({ n, onOpen }: { n: Notif; onOpen: (n: Notif) => void }) {
  const st = riskStyle(n.risk_level)
  const read = !!n.read_at
  const Ic = st.ok ? CheckCircleOutlined : WarningOutlined
  const text = n.brief ?? '詳細內容請點擊查看'
  return (
    <div role="button" tabIndex={0} className="flex items-center gap-3 cursor-pointer"
      aria-label={`${read ? '已讀' : '未讀'}，${n.elder_name}，${n.risk_level}，${text}，查看完整通知`}
      onClick={() => onOpen(n)} onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onOpen(n) } }}
      style={{ padding: '10px 16px', borderBottom: '1px solid #eef1ef', background: read ? READ_BG : '#fff', color: read ? READ_TEXT : 'inherit' }}>
      <div className="flex items-center justify-center shrink-0" style={{ width: 40, height: 40, borderRadius: 12, background: read ? '#e9ebe9' : st.bg, color: read ? '#a3aaa5' : st.fg, fontSize: 18 }}><Ic aria-hidden /></div>
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 flex-wrap" style={{ lineHeight: 1.5, fontSize: 13 }}>
          <b style={{ fontWeight: 600 }}>{n.elder_name}</b>
          <span style={{ color: read ? '#a3aaa5' : st.fg }}>{n.risk_level}</span>
          {KIND_TAG[n.kind] && <Tag color={read ? 'default' : KIND_TAG[n.kind].color} style={{ marginInlineEnd: 0, fontSize: 11, lineHeight: '16px', padding: '0 4px' }}>{KIND_TAG[n.kind].text}</Tag>}
          <span style={{ color: read ? '#b3b9b4' : '#8c8c8c', fontSize: 12 }}>{notifTime(n)}</span>
        </div>
        <div style={{ fontSize: 14, lineHeight: 1.45, marginTop: 2, display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden' }}>{text}</div>
      </div>
      {!read && <span aria-hidden style={{ width: 8, height: 8, borderRadius: '50%', background: UNREAD_DOT, flexShrink: 0 }} />}
      <RightOutlined aria-hidden style={{ color: read ? '#b3b9b4' : '#8c8c8c', fontSize: 12 }} />
    </div>
  )
}

/** Header 右上角鈴鐺：未讀總數（所有授權長者）＋下拉通知面板。已讀狀態由後端依「每位家屬」各自記錄。 */
export default function NotificationBell() {
  const { elders } = useElder()
  const nav = useNavigate(); const loc = useLocation()
  const mobile = !Grid.useBreakpoint().md
  const [open, setOpen] = useState(false)
  const [filter, setFilter] = useState<string>('all')
  const [items, setItems] = useState<Notif[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [total, setTotal] = useState(0)

  const loadUnread = useCallback(() => api('/notifications/unread-summary').then(r => setTotal(r.total)).catch(() => {}), [])
  const loadItems = useCallback((f: string) => {
    setLoading(true); setError('')
    return api(`/notifications?limit=30${f !== 'all' ? `&elder_id=${encodeURIComponent(f)}` : ''}`)
      .then(r => setItems(r.items)).catch(e => setError(e.message || '載入失敗')).finally(() => setLoading(false))
  }, [])

  useEffect(() => { loadUnread() }, [loc.pathname, loadUnread])
  useEffect(() => { const t = setInterval(() => { loadUnread(); if (open) loadItems(filter) }, 60000); return () => clearInterval(t) }, [open, filter, loadUnread, loadItems])
  useEffect(() => { if (open) loadItems(filter) }, [open, filter, loadItems])
  // 異常通知頁展開／標示已讀後同步未讀數與面板
  useEffect(() => { const h = () => { loadUnread(); if (open) loadItems(filter) }; window.addEventListener('cp-notif-changed', h); return () => window.removeEventListener('cp-notif-changed', h) }, [open, filter, loadUnread, loadItems])

  const openNotif = async (n: Notif) => {
    setOpen(false)
    if (!n.read_at) {
      setItems(xs => xs.map(x => x.notification_id === n.notification_id ? { ...x, read_at: new Date().toISOString() } : x))
      setTotal(t => Math.max(0, t - 1))
      try { await api(`/notifications/${n.notification_id}/read`, { method: 'POST' }) } catch { /* 下面會重新取得實際未讀數 */ }
      loadUnread()
    }
    nav(`/notifications?elder=${encodeURIComponent(n.elder_id)}&focus=${encodeURIComponent(n.notification_id)}`)
  }

  const readAll = async () => {
    try { await api('/notifications/read-all', { method: 'POST', body: filter === 'all' ? {} : { elder_id: filter } }) } catch (e: any) { setError(e.message || '操作失敗') }
    const now = new Date().toISOString()
    setItems(xs => xs.map(x => x.read_at ? x : { ...x, read_at: now }))
    loadUnread()
  }

  const unreadInList = items.some(x => !x.read_at)
  const allLink = filter === 'all' ? '/notifications?scope=all' : `/notifications?elder=${encodeURIComponent(filter)}`

  const panel = (
    <div style={{ display: 'flex', flexDirection: 'column', maxHeight: 'min(72vh, 560px)' }}>
      <div className="flex items-center justify-between" style={{ padding: '12px 16px 8px' }}>
        <b style={{ fontSize: 14, fontWeight: 600 }}>最近通知</b>
        <Button type="link" size="small" icon={<CheckOutlined />} disabled={!unreadInList && total === 0} onClick={readAll} style={{ paddingInline: 0 }}>全部標為已讀</Button>
      </div>
      <div style={{ padding: '0 16px 10px' }}>
        <Select style={{ width: '100%' }} value={filter} onChange={setFilter} aria-label="篩選長者"
          options={[{ value: 'all', label: '全部長者' }, ...elders.map(e => ({ value: e.id, label: e.name }))]} />
      </div>
      <div style={{ overflowY: 'auto', flex: 1, borderTop: '1px solid #eef1ef', minHeight: 120 }}>
        {loading && items.length === 0 ? <div className="flex justify-center" style={{ padding: 32 }}><Spin /></div>
          : error ? <div style={{ padding: 24, textAlign: 'center', color: '#b94a4a' }}>{error}</div>
          : items.length === 0 ? <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="沒有通知" style={{ padding: '24px 0' }} />
          : items.map(n => <Row key={n.notification_id} n={n} onOpen={openNotif} />)}
      </div>
      <div style={{ padding: '10px 16px', borderTop: '1px solid #eef1ef', textAlign: 'center' }}>
        <Link to={allLink} onClick={() => setOpen(false)}>查看全部異常通知 →</Link>
      </div>
    </div>
  )

  return (
    <Popover open={open} onOpenChange={setOpen} trigger="click" placement="bottomRight" arrow={false} content={panel}
      overlayInnerStyle={{ padding: 0, overflow: 'hidden' }} rootClassName={mobile ? 'cp-bell-pop-m' : undefined} overlayStyle={mobile ? undefined : { width: 400, maxWidth: 'calc(100vw - 16px)', paddingTop: 4 }}>
      <Badge count={total} size="small" overflowCount={99}>
        <Button type="text" shape="circle" aria-label={`通知，${total} 則未讀`} icon={<BellOutlined style={{ fontSize: 18 }} />} />
      </Badge>
    </Popover>
  )
}
