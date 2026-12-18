import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Alert, Button, Card, Empty, Grid, Input, Select, Tag, message } from 'antd'
import { CheckCircleOutlined, DownOutlined, WarningOutlined } from '@ant-design/icons'
import { api } from '../api'
import { useElder } from '../context/ElderContext'
import { riskStyle } from '../components/riskStyle'
import { parseDetail } from '../components/notifDetail'
import { Loading } from '../components/ui'
import { fmtDate as fd, fmtDateTime } from '../utils/format'
import NotifFeedback, { type Fb } from '../components/NotifFeedback'
import { MissedModal, RecordsDrawer } from '../components/FeedbackDialogs'

type UnknownPlace = {
  place_id: string
  place_name: string
  lat: number
  lng: number
  start_time: string | null
  end_time: string | null
  stay_minutes: number | null
  decision: '待確認' | '已設為熟悉地點' | '維持陌生地點'
  confirmed_name: string | null
}


type Notif = { notification_id: string; elder_id: string; elder_name: string; date: string; source: string; risk_level: string; sent_at: string | null; read_at: string | null; correction_of: string | null; alert_id: string | null; message: string | null; kind: string; brief: string | null
  unknown_places?: UnknownPlace[]
  can_confirm_places?: boolean
}

// 後端事件類型（批次／即時／更正）→ 家屬看得懂的名稱；只改顯示，不改後端欄位
const KIND_LABEL: Record<string, { text: string; color: string }> = {
  batch: { text: '每日分析', color: 'green' },
  followup: { text: '每日分析', color: 'green' },
  realtime: { text: '即時警示', color: 'volcano' },
  correction: { text: '更正通知', color: 'cyan' },
}
const READ_BG = '#f5f7f6', READ_TEXT = '#7d857f', UNREAD_DOT = '#5b9bd5'

const fmtDate = (s: string) => fd(s)
const timeOf = (n: Notif) => (n.sent_at && n.sent_at.slice(0, 10) === n.date ? n.sent_at.slice(11, 16) : '')   // 有發送時間且與通知日同一天才顯示

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return <div style={{ marginTop: 14 }}><div style={{ fontSize: 12, color: '#8c8c8c', marginBottom: 4, letterSpacing: 1 }}>{title}</div>{children}</div>
}

function UnknownPlaceCard({
  n,
  place,
  onDone
}: {
  n: Notif
  place: UnknownPlace
  onDone: () => Promise<void>
}) {

  const [name, setName] = useState('')
  const [saving, setSaving] = useState(false)

  const confirm = async (
    decision: 'familiar' | 'unfamiliar'
  ) => {

    if (decision === 'familiar' && !name.trim()) {
      message.warning('請輸入地點名稱')
      return
    }

    setSaving(true)

    try {

      const result = await api(
        `/notifications/${n.notification_id}/places/${place.place_id}/confirm`,
        {
          method: 'POST',
          body: {
            decision,
            name: name.trim()
          }
        }
      )

      message.success(
        result.decision === '已設為熟悉地點'
          ? `已確認熟悉地點：${result.confirmed_name}`
          : '已保留為陌生地點'
      )

      await onDone()

    } catch (e: any) {

      message.error(e.message || '地點確認失敗')

    } finally {

      setSaving(false)

    }
  }

  return (
    <div style={{
      border: '1px solid #e3ede7',
      background: '#f7faf8',
      borderRadius: 10,
      padding: 12
    }}>

      <div style={{ fontWeight: 600 }}>
        {place.place_name}
      </div>

      {place.start_time && (
        <div>
          抵達時間：{fmtDateTime(place.start_time)}
        </div>
      )}

      {place.stay_minutes !== null && (
        <div>停留時間：{place.stay_minutes} 分鐘</div>
      )}

      <div style={{ color: '#8c8c8c', fontSize: 12 }}>
        座標：{place.lat.toFixed(5)}, {place.lng.toFixed(5)}
      </div>

      {place.decision === '待確認' ? (

        n.can_confirm_places ? (

          <div style={{ marginTop: 10 }}>

            <Input
              value={name}
              onChange={e => setName(e.target.value)}
              placeholder="輸入熟悉地點名稱"
              maxLength={20}
              disabled={saving}
            />

            <div style={{
              display: 'flex',
              flexWrap: 'wrap',
              gap: 8,
              marginTop: 8
            }}>

              <Button
                type="primary"
                loading={saving}
                disabled={!name.trim()}
                onClick={() => confirm('familiar')}
              >
                設為熟悉地點
              </Button>

              <Button
                disabled={saving}
                onClick={() => confirm('unfamiliar')}
              >
                維持陌生地點
              </Button>

            </div>

          </div>

        ) : (
          <Tag>待主要聯絡人確認</Tag>
        )

      ) : (

        <Tag
          color={
            place.decision === '已設為熟悉地點'
              ? 'green'
              : 'orange'
          }
          style={{ marginTop: 8 }}
        >
          {place.decision}
          {place.confirmed_name
            ? `：${place.confirmed_name}`
            : ''}
        </Tag>

      )}

    </div>
  )
}


function Detail({ n, fb, onFeedback, onPlaceChanged }: { n: Notif; fb?: Fb; onFeedback: (v: string, c: string) => Promise<void> ; onPlaceChanged: () => Promise<void> }) {
  const d = useMemo(() => parseDetail(n.message, n.kind), [n.message, n.kind])
  const raw = (n.message ?? '').trim()
  const kind = KIND_LABEL[n.kind] ?? { text: n.source, color: 'default' }
  return (
    <div className="cp-notif-detail" style={{ padding: '4px 16px 16px 16px', fontSize: 14, lineHeight: 1.7, color: '#2b3a32' }}>
      <Section title="完整通知內容">
        {raw ? <div style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>{raw.replace(/([。；])(?!\n)(?=.)/g, '$1\n')}</div> : <span className="text-gray-400">這則通知沒有內文。</span>}
      </Section>
      {d.reasons.length > 0 && (
        <Section title="異常原因">
          <div className="flex flex-col gap-2">
            {d.reasons.map((r, i) => (
              <div key={i} style={{ background: '#f7faf8', border: '1px solid #e3ede7', borderRadius: 10, padding: '8px 12px' }}>
                <div style={{ fontWeight: 600 }}>{r.title}</div>
                {r.usual && r.actual && (
                  <div className="flex gap-x-6 gap-y-1 flex-wrap" style={{ fontSize: 13, marginTop: 2 }}>
                    <span><span className="text-gray-500">平常　</span>{r.usual}</span>
                    <span><span className="text-gray-500">這次　</span><b>{r.actual}</b></span>
                  </div>)}
              </div>))}
          </div>
        </Section>)}
      {d.relation && <Section title={n.kind === 'correction' ? '更正說明' : '即時警示與每日分析的關聯'}><div style={{ whiteSpace: 'pre-wrap' }}>{d.relation}</div></Section>}
      {d.notes.length > 0 && <Section title="補充說明"><ul className="m-0" style={{ paddingInlineStart: 18 }}>{d.notes.map((x, i) => <li key={i}>{x}</li>)}</ul></Section>}
      {(n.unknown_places?.length ?? 0) > 0 && (
        <Section title="陌生地點確認">
          <div className="flex flex-col gap-2">
            {n.unknown_places?.map(place => (
              <UnknownPlaceCard
                key={place.place_id}
                n={n}
                place={place}
                onDone={onPlaceChanged}
              />
            ))}
          </div>
        </Section>
      )}

      <Section title="通知資訊">
        <div className="text-gray-500" style={{ fontSize: 13 }}>
          {kind.text}・{fmtDate(n.date)}{timeOf(n) ? ` ${timeOf(n)}` : ''}・{n.elder_name}
          {n.sent_at && <>・發送於 {fmtDateTime(n.sent_at)}</>}
          {n.correction_of && <>・更正先前的通知</>}
          {n.alert_id && <>・對應即時警示</>}
        </div>
      </Section>
      <NotifFeedback fb={fb} onSubmit={onFeedback} />
    </div>
  )
}

function Item({ n, open, focused, mobile, fb, onToggle, onFeedback, onPlaceChanged }: { n: Notif; open: boolean; focused: boolean; mobile: boolean; fb?: Fb; onToggle: () => void; onFeedback: (v: string, c: string) => Promise<void>; onPlaceChanged: () => Promise<void> }) {
  const st = riskStyle(n.risk_level), read = !!n.read_at
  const kind = KIND_LABEL[n.kind] ?? { text: n.source, color: 'default' }
  const Ic = st.ok ? CheckCircleOutlined : WarningOutlined
  const time = timeOf(n)
  return (
    <div id={`notif-${n.notification_id}`} className="cp-notif-card" data-open={open} data-read={read}
      style={{ background: read ? READ_BG : '#fff', border: `1px solid ${focused ? '#559a73' : '#e3ede7'}`, boxShadow: focused ? '0 0 0 2px #cfe3d7' : undefined, borderRadius: 12, color: read ? READ_TEXT : 'inherit', overflow: 'hidden' }}>
      <div role="button" tabIndex={0} aria-expanded={open} className="cp-notif-head flex items-center gap-3"
        aria-label={`${read ? '已讀' : '未讀'}${fb ? '，已回饋' : ''}，${fmtDate(n.date)}，${n.elder_name}，${n.risk_level}，${kind.text}，${open ? '點擊收合' : '點擊展開'}`}
        onClick={onToggle} onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onToggle() } }}
        style={{ padding: mobile ? '12px 12px' : '14px 16px', cursor: 'pointer' }}>
        <div className="flex items-center justify-center shrink-0" style={{ width: 32, height: 32, borderRadius: 10, background: read ? '#e9ebe9' : st.bg, color: read ? '#a3aaa5' : st.fg, fontSize: 16 }}><Ic aria-hidden /></div>
        <div className="flex-1 min-w-0" style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', columnGap: 14, rowGap: 4 }}>
          <div style={{ minWidth: mobile ? '100%' : 150, display: 'flex', alignItems: 'baseline', gap: 8 }}>
            <span style={{ fontSize: 14, fontWeight: 600, color: read ? '#5f6b64' : '#1f2d26' }}>{fmtDate(n.date)}</span>
            {time && <span style={{ fontSize: 13, color: read ? '#7d857f' : '#6b7280' }}>{time}</span>}
          </div>
          <span style={{ background: st.bg, color: st.fg, borderRadius: 999, padding: '0 10px', fontSize: 13, fontWeight: 600, lineHeight: 1.7, whiteSpace: 'nowrap' }}>{n.risk_level}</span>
          <b style={{ fontWeight: 600, fontSize: 14, color: read ? '#5f6b64' : undefined }}>{n.elder_name}</b>
          <Tag color={read ? 'default' : kind.color} style={{ marginInlineEnd: 0 }}>{kind.text}</Tag>
        </div>
        {fb && <Tag color="green" bordered={false} data-testid="fb-tag" style={{ marginInlineEnd: 0, flexShrink: 0 }}>已回饋</Tag>}
        {!read ? <span className="shrink-0" style={{ fontSize: 12, color: UNREAD_DOT, display: 'flex', alignItems: 'center', gap: 4 }}><span aria-hidden style={{ width: 8, height: 8, borderRadius: '50%', background: UNREAD_DOT }} />{!mobile && '未讀'}</span>
          : !mobile && <span className="shrink-0" style={{ fontSize: 12 }}>已讀</span>}
        <DownOutlined aria-hidden className="shrink-0" style={{ fontSize: 12, color: read ? '#b3b9b4' : '#8c8c8c', transition: 'transform .2s', transform: open ? 'rotate(180deg)' : 'none' }} />
      </div>
      {open && <Detail n={n} fb={fb} onFeedback={onFeedback}  onPlaceChanged={onPlaceChanged}/>}
    </div>
  )
}

export default function Notifications() {
  const { elders, loading: eldersLoading } = useElder()
  const mobile = !Grid.useBreakpoint().md
  const [sp, setSp] = useSearchParams()
  const elderParam = sp.get('elder'), focus = sp.get('focus')
  // 篩選以網址 ?elder= 為準：沒有指定、或不是自己有權限的長者 → 全部長者
  const filter = elderParam && elders.some(e => e.id === elderParam) ? elderParam : 'all'
  const [items, setItems] = useState<Notif[] | null>(null)
  const [error, setError] = useState('')
  const [open, setOpen] = useState<Set<string>>(new Set())
  const handledFocus = useRef<string | null>(null)
  // 家屬回饋：以「通知」為單位（family_feedback.notification_id）；只取自己的回饋
  const [fbs, setFbs] = useState<Fb[]>([])
  const [missedOpen, setMissedOpen] = useState(false)
  const recordsOpen = sp.get('records') === '1'
  const loadFb = useCallback(() => {
    if (!elders.length) { setFbs([]); return Promise.resolve() }
    return Promise.all(elders.map(e => api(`/elders/${e.id}/feedback`).then(r => (r.items as Fb[]).map(f => ({ ...f, elder_id: e.id }))).catch(() => [] as Fb[])))
      .then(a => setFbs(a.flat().sort((x, y) => y.created_at.localeCompare(x.created_at))))
  }, [elders])
  useEffect(() => { if (!eldersLoading) loadFb() }, [loadFb, eldersLoading])
  const fbOf = useMemo(() => { const m = new Map<string, Fb>(); fbs.forEach(f => f.notification_id && m.set(f.notification_id, f)); return m }, [fbs])
  const sendFb = async (n: Notif, verdict: string, comment: string) => {
    try {
      await api(`/elders/${n.elder_id}/feedback`, { method: 'POST', body: { date: n.date, verdict, notification_id: n.notification_id, comment: comment || null } })
      message.success('已送出回饋，謝謝您')
    } catch (e: any) { message.error(e.message || '送出失敗') }
    await loadFb()   // 成功或重複(409)都以伺服器為準重新載入
  }
  const setRecords = (on: boolean) => { const q = new URLSearchParams(sp); on ? q.set('records', '1') : q.delete('records'); setSp(q, { replace: true }) }

  const load = useCallback(() => {
    setError('')
    return api(`/notifications?limit=200${filter !== 'all' ? `&elder_id=${encodeURIComponent(filter)}` : ''}`)
      .then(r => setItems(r.items)).catch(e => setError(e.message || '載入失敗'))
  }, [filter])
  useEffect(() => { if (eldersLoading) return; setItems(null); load() }, [load, eldersLoading])

  const markRead = async (n: Notif) => {
    if (n.read_at) return
    const stamp = new Date().toISOString()
    setItems(xs => xs && xs.map(x => x.notification_id === n.notification_id ? { ...x, read_at: stamp } : x))
    try { await api(`/notifications/${n.notification_id}/read`, { method: 'POST' }) }
    catch (e: any) { setItems(xs => xs && xs.map(x => x.notification_id === n.notification_id ? { ...x, read_at: null } : x)); message.error(e.message || '標示已讀失敗') }
    window.dispatchEvent(new Event('cp-notif-changed'))   // 同步 Header 鈴鐺的未讀數與面板
  }
  const toggle = (n: Notif) => {
    const opening = !open.has(n.notification_id)
    setOpen(s => { const t = new Set(s); opening ? t.add(n.notification_id) : t.delete(n.notification_id); return t })
    if (opening) markRead(n)
  }

  // 從 Header 鈴鐺跳轉：以通知 ID 定位、展開、同步已讀
  const found = !!focus && !!items?.some(n => n.notification_id === focus)
  useEffect(() => {
    if (!focus || !items || handledFocus.current === focus) return
    const n = items.find(x => x.notification_id === focus)
    if (!n) return
    handledFocus.current = focus
    setOpen(s => new Set(s).add(focus)); markRead(n)
    setTimeout(() => document.getElementById(`notif-${focus}`)?.scrollIntoView({ block: 'center', behavior: 'smooth' }), 80)
  }, [focus, items]) // eslint-disable-line react-hooks/exhaustive-deps

  const changeFilter = (v: string) => { setOpen(new Set()); handledFocus.current = null; setSp(v === 'all' ? {} : { elder: v }, { replace: true }) }
  const unread = items?.filter(n => !n.read_at).length ?? 0

  return (
    <div className="cp-page">
      <Card title="異常通知" extra={!mobile && <div className="flex items-center gap-2">
          <Button onClick={() => setRecords(true)}>我的回饋紀錄</Button>
          <Button type="primary" onClick={() => setMissedOpen(true)} disabled={!elders.length}>回報未通知異常</Button>
        </div>}>
        <div className="cp-aux mb-3">家人的異常提醒、即時警示與更正通知，點擊即可展開詳細內容。</div>
        <div className="flex items-center gap-2 flex-wrap">
          <Select style={{ width: mobile ? '100%' : 180 }} value={filter} onChange={changeFilter} aria-label="篩選長者"
            options={[{ value: 'all', label: '全部長者' }, ...elders.map(e => ({ value: e.id, label: e.name }))]} />
          {mobile && <>
            <Button type="primary" onClick={() => setMissedOpen(true)} disabled={!elders.length}>回報未通知異常</Button>
            <Button onClick={() => setRecords(true)}>我的回饋紀錄</Button></>}
        </div>
      <MissedModal open={missedOpen} elders={elders} defaultElder={filter !== 'all' ? filter : undefined} onClose={() => setMissedOpen(false)} onDone={() => loadFb()} />
      <RecordsDrawer open={recordsOpen} onClose={() => setRecords(false)} items={fbs} elders={elders}
        onJump={f => { const q = new URLSearchParams(); q.set('elder', f.elder_id); q.set('focus', f.notification_id!); handledFocus.current = null; setSp(q, { replace: true }) }} />

      <Alert type="info" showIcon className="mt-3" message="通知發送目前為模擬（尚未接 Email／App 推播）" />
      {focus && items && !found && <Alert type="warning" showIcon className="mt-3" message="找不到你點選的那筆通知" description="可能已超出顯示範圍，或不屬於目前選擇的照護對象。" />}
      {error && <Alert type="error" showIcon className="mt-3" message={error} />}

      {!items && !error ? <Loading height={160} /> : items && (
        items.length === 0 ? <Empty className="mt-4" description="沒有異常通知" /> : (
          <div className="flex flex-col mt-3" style={{ gap: 'var(--cp-gap-card)' }}>
            <div style={{ fontSize: 'var(--cp-fs-aux)', color: '#8c8c8c' }}>共 {items.length} 則{unread > 0 ? `・${unread} 則未讀` : '・全部已讀'}</div>
            {items.map(n => <Item key={n.notification_id} n={n} open={open.has(n.notification_id)} focused={focus === n.notification_id} mobile={mobile} fb={fbOf.get(n.notification_id)} onToggle={() => toggle(n)} onFeedback={(v, c) => sendFb(n, v, c)}  onPlaceChanged={load}/>)}
          </div>))}
      </Card>
    </div>
  )
}
