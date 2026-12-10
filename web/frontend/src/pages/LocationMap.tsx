import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Alert, Button, Card, Empty, Select, Tag } from 'antd'
import { AimOutlined, RightOutlined } from '@ant-design/icons'
import { Circle, CircleMarker, MapContainer, Marker, Polyline, Popup, TileLayer, Tooltip, useMap } from 'react-leaflet'
import L from 'leaflet'
import { api } from '../api'
import { useElder } from '../context/ElderContext'
import ElderSelector from '../components/ElderSelector'
import { Loading } from '../components/ui'
import { fmtDate, fmtDateTime, fmtTime } from '../utils/format'
import { PALETTE } from '../components/MultiElderMap'
import type { LocInfo } from '../components/ElderMap'

type Pt = { point_id: string; lat: number; lng: number; recorded_at: string; source: string; accuracy_m: number | null }
const GAP_MIN = 30                     // 相鄰兩點相隔超過這個分鐘數，視為定位中斷，不連線
const MAP_H = 'clamp(300px, 52vh, 520px)'
const ok = (p?: { lat: number; lng: number } | null) => !!p && Number.isFinite(p.lat) && Number.isFinite(p.lng) && !(p.lat === 0 && p.lng === 0)
const mins = (a: string, b: string) => (new Date(b.replace(' ', 'T')).getTime() - new Date(a.replace(' ', 'T')).getTime()) / 60000
const hm = (s: string) => fmtTime(s)
const acc = (v: number | null | undefined) => (v && v > 0 ? `約 ${Math.round(v)} 公尺` : '未提供')
const fmtDT = (s: string) => fmtDateTime(s)

/** 依顯示模式調整地圖範圍：live＝最新位置（＋住家），history＝整天軌跡。 */
function View({ pts, nonce, mode }: { pts: [number, number][]; nonce: number; mode: 'live' | 'history' }) {
  const map = useMap()
  const key = pts.map(p => p.join(',')).join('|')
  useEffect(() => {
    map.invalidateSize()
    if (!pts.length) return
    if (mode === 'live') { map.setView(pts[0], 16, { animate: nonce > 0 }); return }
    map.fitBounds(pts, { padding: [40, 40], maxZoom: 16, animate: false })
  }, [key, nonce, mode])   // eslint-disable-line react-hooks/exhaustive-deps
  return null
}

const dot = (color: string, size = 14) => L.divIcon({ className: '', iconSize: [size, size], iconAnchor: [size / 2, size / 2],
  html: `<div style="width:${size}px;height:${size}px;border-radius:50%;background:${color};border:3px solid #fff;box-shadow:0 0 0 2px ${color}66"></div>` })

/** 事件重點（簡短）：取警示原因冒號後、第一個括號／逗號前的句子。 */
const briefOf = (r: string) => (r.match(/^[^：]*：([^（，。]{2,40})/)?.[1] ?? r.slice(0, 28)).trim()

export default function LocationMap({ mode }: { mode: 'live' | 'history' }) {
  const { selected, elders, loading } = useElder()
  const nav = useNavigate()
  const idx = Math.max(0, elders.findIndex(e => e.id === selected?.id))
  const color = PALETTE[idx % PALETTE.length]
  const [latest, setLatest] = useState<LocInfo | null>(null)
  const [dates, setDates] = useState<{ d: string; n: number }[] | null>(null)
  const [date, setDate] = useState<string | null>(null)
  const [data, setData] = useState<any>(null)
  const [err, setErr] = useState(false)
  const [nonce, setNonce] = useState(0)
  const eid = selected?.id

  // 切換長者：先清空，避免短暫顯示或沿用上一位長者的資料；回應若已過期（又切換了）就丟棄
  useEffect(() => {
    setLatest(null); setDates(null); setDate(null); setData(null); setErr(false); setNonce(0)
    if (!eid) return
    let dead = false
    if (mode === 'live') api(`/elders/${eid}/location/latest`).then(r => { if (!dead) setLatest(r) }).catch(() => { if (!dead) setErr(true) })
    else Promise.all([api(`/elders/${eid}/location/latest`), api(`/elders/${eid}/track-dates`)]).then(([l, t]) => {
      if (dead) return; setLatest(l); setDates(t.dates); setDate(t.dates[0]?.d ?? null)   // 預設：最新有 GPS 資料的日期
    }).catch(() => { if (!dead) setErr(true) })
    return () => { dead = true }
  }, [eid, mode])
  useEffect(() => {
    if (mode !== 'history' || !eid || !date) return
    let dead = false; setData(null)
    api(`/elders/${eid}/track?date=${date}`).then(r => { if (!dead) setData(r) }).catch(() => { if (!dead) setErr(true) })
    return () => { dead = true }
  }, [eid, date, mode])

  // 每 45 秒靜默更新（頁面在背景時不更新；不清空畫面、不改變目前選的日期）
  useEffect(() => {
    if (!eid) return
    let dead = false
    const t = setInterval(() => {
      if (document.hidden) return
      api(`/elders/${eid}/location/latest`).then(r => { if (!dead) setLatest(r) }).catch(() => {})
      if (mode === 'history') {
        api(`/elders/${eid}/track-dates`).then(r => { if (!dead) setDates(r.dates) }).catch(() => {})
        if (date) api(`/elders/${eid}/track?date=${date}`).then(r => { if (!dead) setData((old: any) => (old && old.points?.length === r.points?.length ? old : r)) }).catch(() => {})
      }
    }, 45000)
    return () => { dead = true; clearInterval(t) }
  }, [eid, mode, date])

  const pts: Pt[] = useMemo(() => (data?.points ?? []).filter(ok), [data])
  const segs = useMemo(() => {
    const out: [number, number][][] = []; const gaps: { from: string; to: string; min: number }[] = []
    pts.forEach((p, i) => {
      const prev = pts[i - 1]
      if (!prev || mins(prev.recorded_at, p.recorded_at) > GAP_MIN) {
        if (prev) gaps.push({ from: prev.recorded_at, to: p.recorded_at, min: Math.round(mins(prev.recorded_at, p.recorded_at)) })
        out.push([])
      }
      out[out.length - 1].push([p.lat, p.lng])
    })
    return { out, gaps }
  }, [pts])

  const demo = !!latest?.is_demo_data
  const title = mode === 'live' ? '即時定位' : '歷史軌跡'
  const sub = mode === 'live' ? '查看長者目前（最後一次）的位置。' : '查看長者在指定日期的移動路線。'

  const goAlert = async (a: any) => {
    try {
      const r = await api(`/notifications?limit=500&elder_id=${eid}`)
      const t = hm(a.alert_time); const date0 = a.alert_time.slice(0, 10)
      const its: any[] = r.items ?? []
      const hit = its.find(x => x.kind === 'realtime' && x.date === date0 && (x.message ?? '').includes(t)) ?? its.find(x => x.date === date0 && (x.message ?? '').includes(t))
      nav(`/notifications?elder=${eid}${hit ? `&focus=${hit.notification_id}` : ''}`)
    } catch { nav(`/notifications?elder=${eid}`) }
  }

  const home = latest?.home
  const lp = latest?.point && ok(latest.point) ? latest.point : null
  const stale = !!latest?.is_stale
  const pointById = (id: string) => pts.find(p => p.point_id === id)

  return (
    <div className="cp-page">
      <Card title={title}>
        <div className="cp-aux mb-3">{sub}</div>
        <div className="flex items-center justify-between gap-3 flex-wrap mb-3">
          <div style={{ minWidth: 0, flex: '1 1 260px' }}><ElderSelector /></div>
          {mode === 'history' && dates && dates.length > 0 && (
            <Select aria-label="選擇日期" value={date ?? undefined} onChange={setDate} popupMatchSelectWidth={false} className="cp-date-select"
              options={dates.map(x => ({ value: x.d, label: `${fmtDate(x.d)}（${x.n} 點）` }))} />)}
        </div>

        {loading || (!latest && !err && eid) ? <Loading height={240} />
          : !selected ? <Empty description="尚未選擇照護對象" />
          : err ? <Alert type="error" showIcon message="載入失敗，請稍後再試" />
          : latest && (
            <>
              <div className="flex items-center gap-2 flex-wrap mb-2">
                <h2 className="cp-sec-title">{mode === 'live' ? '最新位置' : '移動路線'}</h2>
                {demo && <Tag color="orange" style={{ marginInlineEnd: 0, fontWeight: 400 }}>模擬 GPS 資料</Tag>}
              </div>

              {!latest.available && <Alert type="warning" showIcon className="mb-3" message={latest.state === 'unbound' || latest.state === 'device_disabled' || (latest.state === 'waiting' && latest.is_real_elder) ? latest.label : '尚無定位資料'} description={latest.is_real_elder ? latest.detail : '此長者目前沒有任何 GPS 紀錄。沒有定位資料不代表長者安全。'} />}
              {mode === 'live' && lp && stale && <Alert type="warning" showIcon className="mb-3" message={`定位資料逾時：以下是最後已知位置（${fmtDT(lp.recorded_at)}），並非目前即時位置`} description="沒有新的定位資料，不代表長者目前安全。" />}
              {mode === 'live' && lp && !stale && demo && <div className="mb-2" style={{ fontSize: 'var(--cp-fs-aux)', color: '#8c8c8c' }}>展示資料不會隨時間更新；沒有新的定位資料時，不代表長者安全。</div>}

              {mode === 'live' && lp && (
                <div className="grid mb-3" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: '8px 16px', fontSize: 'var(--cp-fs-body)' }}>
                  <Info k="最後定位時間" v={fmtDT(lp.recorded_at)} />
                  <Info k="定位精度" v={acc(lp.accuracy_m)} />
                  <Info k="定位狀態" v={<Tag color={stale ? 'default' : 'green'} style={{ marginInlineEnd: 0 }}>{latest.state === 'device_disabled' ? latest.label : stale ? '定位資料逾時' : latest.label}</Tag>} />
                  <Info k="距離住家" v={latest.distance_from_home_m != null ? (latest.distance_from_home_m >= 1000 ? `${(latest.distance_from_home_m / 1000).toFixed(2)} 公里` : `${latest.distance_from_home_m} 公尺`) : '—'} />
                </div>)}

              {mode === 'history' && dates && dates.length === 0 && <Empty description="這位長者目前沒有可查詢的 GPS 軌跡" />}
              {mode === 'history' && date && !data && <Loading height={200} />}

              {home && ok(home) && ((mode === 'live' && lp) || (mode === 'history' && data && pts.length > 0)) && (
                <div className="relative">
                  <MapContainer key={`${eid}-${mode}`} center={[home.lat, home.lng]} zoom={15} style={{ height: MAP_H, width: '100%', borderRadius: 10 }} aria-label={mode === 'live' ? '長者最新位置地圖' : '長者歷史軌跡地圖'}>
                    <TileLayer attribution="&copy; OpenStreetMap" url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" />
                    <CircleMarker center={[home.lat, home.lng]} radius={9} pathOptions={{ color: '#437c5c', fillOpacity: 0.9 }}><Tooltip permanent direction="top">住家</Tooltip></CircleMarker>
                    {mode === 'live' && lp && (<>
                      {lp.accuracy_m && lp.accuracy_m > 0 && <Circle center={[lp.lat, lp.lng]} radius={lp.accuracy_m} pathOptions={{ color: stale ? '#8c8c8c' : color, weight: 1, fillOpacity: 0.1 }} />}
                      <Marker position={[lp.lat, lp.lng]} icon={dot(stale ? '#8c8c8c' : color, 20)} zIndexOffset={1000}>
                        <Tooltip permanent direction="bottom">{stale ? '最後已知位置' : '最新位置'} {hm(lp.recorded_at)}</Tooltip>
                      </Marker>
                      <View pts={[[lp.lat, lp.lng]]} nonce={nonce} mode="live" />
                    </>)}
                    {mode === 'history' && pts.length > 0 && (<>
                      {segs.out.map((s, i) => s.length > 1 && <Polyline key={i} positions={s} pathOptions={{ color, weight: 4, opacity: 0.85 }} />)}
                      {pts.map(p => (
                        <CircleMarker key={p.point_id} center={[p.lat, p.lng]} radius={5} pathOptions={{ color: '#fff', weight: 1.5, fillColor: color, fillOpacity: 1 }}>
                          <Popup><div style={{ lineHeight: 1.6 }}><b>{hm(p.recorded_at)}</b><div>定位精度：{acc(p.accuracy_m)}</div></div></Popup>
                        </CircleMarker>))}
                      <CircleMarker center={[pts[0].lat, pts[0].lng]} radius={9} pathOptions={{ color: '#2f7d4f', weight: 3, fillColor: '#fff', fillOpacity: 0.9 }}><Tooltip permanent direction="top">起點 {hm(pts[0].recorded_at)}</Tooltip></CircleMarker>
                      <CircleMarker center={[pts[pts.length - 1].lat, pts[pts.length - 1].lng]} radius={9} pathOptions={{ color: '#d46b08', weight: 3, fillColor: '#fff', fillOpacity: 0.9 }}><Tooltip permanent direction="bottom">終點 {hm(pts[pts.length - 1].recorded_at)}</Tooltip></CircleMarker>
                      {(data.alerts ?? []).map((a: any) => { const p = pointById(a.trigger_point_id); return p && (
                        <CircleMarker key={a.alert_time + a.tier} center={[p.lat, p.lng]} radius={13} pathOptions={{ color: a.tier === '推播警示' ? '#cf1322' : '#d4b106', fill: false, weight: 3 }}><Tooltip>{a.tier} {hm(a.alert_time)}</Tooltip></CircleMarker>) })}
                      <View pts={[...pts.map(p => [p.lat, p.lng] as [number, number]), [home.lat, home.lng]]} nonce={0} mode="history" />
                    </>)}
                  </MapContainer>
                  {mode === 'live' && lp && <Button className="cp-recenter" icon={<AimOutlined />} onClick={() => setNonce(n => n + 1)} aria-label="重新定位到最新位置">重新定位</Button>}
                </div>)}

              {mode === 'history' && data && date && pts.length === 0 && <Empty description={`${fmtDate(date)} 沒有可顯示的 GPS 定位點`} />}

              {mode === 'history' && pts.length > 0 && (
                <>
                  <div className="grid mt-3" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: '8px 16px', fontSize: 'var(--cp-fs-body)' }}>
                    <Info k="日期" v={date ? fmtDate(date) : ''} /><Info k="定位點數" v={pts.length} /><Info k="時間範圍" v={`${hm(pts[0].recorded_at)} – ${hm(pts[pts.length - 1].recorded_at)}`} />
                  </div>
                  {segs.gaps.length > 0 && <div className="mt-2" style={{ fontSize: 'var(--cp-fs-aux)', color: '#8c8c8c', lineHeight: 1.6 }}>
                    定位中斷（超過 {GAP_MIN} 分鐘沒有定位，地圖上不連線，不代表長者走過該路段）：{segs.gaps.map(g => `${hm(g.from)}–${hm(g.to)}（約 ${g.min} 分鐘）`).join('、')}</div>}
                  <div className="mt-3" style={{ fontSize: 'var(--cp-fs-body)', fontWeight: 600, color: '#1f2d26' }}>當日即時警示</div>
                  {(data.alerts ?? []).length === 0
                    ? <div style={{ fontSize: 'var(--cp-fs-aux)', color: '#8c8c8c', marginTop: 4 }}>當日沒有觀察中／推播警示（僅表示未觸發，不代表定位完整或長者安全）</div>
                    : <div className="flex flex-col mt-1">{(data.alerts as any[]).map(a => (
                      <button key={a.alert_time + a.tier} type="button" className="cp-alert-row" onClick={() => goAlert(a)} aria-label={`查看 ${hm(a.alert_time)} ${a.tier} 的完整通知`}>
                        <Tag color={a.tier === '推播警示' ? 'red' : 'gold'} style={{ marginInlineEnd: 0 }}>{a.tier}</Tag>
                        <span style={{ color: '#6b7280' }}>{hm(a.alert_time)}</span>
                        <span className="truncate" style={{ flex: 1, minWidth: 0 }}>{briefOf(a.reason ?? '')}</span>
                        <span style={{ color: '#437c5c', whiteSpace: 'nowrap' }}>查看完整通知 <RightOutlined /></span>
                      </button>))}</div>}
                </>)}
            </>)}
      </Card>
    </div>
  )
}

function Info({ k, v }: { k: string; v: any }) {
  return <div style={{ minWidth: 0 }}><div style={{ fontSize: 'var(--cp-fs-aux)', color: '#8c8c8c' }}>{k}</div><div style={{ color: '#1f2d26', fontWeight: 500, overflowWrap: 'anywhere' }}>{v}</div></div>
}
