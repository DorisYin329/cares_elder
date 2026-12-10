import { useEffect, useMemo, useState } from 'react'
import { Alert, Button, Card, Empty, Grid, Tag } from 'antd'
import { AimOutlined, EnvironmentOutlined, RightOutlined, UserOutlined } from '@ant-design/icons'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { useElder } from '../context/ElderContext'
import type { LocInfo } from '../components/ElderMap'
import MultiElderMap, { PALETTE } from '../components/MultiElderMap'
import { riskStyle, RISK_NONE } from '../components/riskStyle'
import ElderSelector from '../components/ElderSelector'
import { Loading } from '../components/ui'
import { fmtDateTime } from '../utils/format'

const WEEK = ['日', '一', '二', '三', '四', '五', '六']
const fmtDay = (s: string) => { const d = new Date(s + 'T00:00:00'); return `${s.replace(/-/g, '/')} 星期${WEEK[d.getDay()]}` }
const fmtM = (m?: number | null) => (m == null ? '' : m >= 1000 ? `${(m / 1000).toFixed(1)} 公里` : `${m} 公尺`)
const fmtTs = (s?: string | null) => fmtDateTime(s)

type Dash = { today: string; reference_is_demo: boolean; status: string; status_label: string; latest_result: { risk_level: string } | null; location: LocInfo; intake?: { completed: boolean; can_edit: boolean } }

const Pill = ({ fg, bg, children }: { fg: string; bg: string; children: React.ReactNode }) =>
  <span className="inline-flex items-center gap-1" style={{ background: bg, color: fg, borderRadius: 999, padding: '2px 10px', fontSize: 'var(--cp-fs-aux)', fontWeight: 500, lineHeight: 1.6, whiteSpace: 'nowrap' }}>{children}</span>

/** 單一照護對象的總覽卡：姓名為主標題，風險等級醒目，定位資訊為輔助。不顯示模型分數或技術資訊。 */
function ElderCard({ name, color, d, failed, active, compact, inactive, onPick }: { name: string; color: string; d: Dash | null; failed: boolean; active: boolean; compact: boolean; inactive?: boolean; onPick: () => void }) {
  let pill: React.ReactNode
  if (inactive) pill = <Pill fg={RISK_NONE.fg} bg={RISK_NONE.bg}>已結束照護</Pill>
  else if (failed) pill = <Pill fg={RISK_NONE.fg} bg={RISK_NONE.bg}>暫時無法取得</Pill>
  else if (!d) pill = <Pill fg={RISK_NONE.fg} bg={RISK_NONE.bg}>載入中…</Pill>
  else if (d.status === 'ok') {
    const lv = d.latest_result?.risk_level ?? d.status_label, st = riskStyle(lv)
    pill = <Pill fg={st.fg} bg={st.bg}><span aria-hidden style={{ width: 7, height: 7, borderRadius: '50%', background: st.fg }} />{lv}</Pill>
  } else pill = <Pill fg={RISK_NONE.fg} bg={RISK_NONE.bg}>{d.status === 'insufficient' ? '資料累積中' : '尚未完成今日分析'}</Pill>   // 不把昨天（含更早）的分析結果當成今天
  const loc = d?.location, hasPt = !!loc?.point, stale = !!(hasPt && loc!.is_stale)
  const locLabel = !d ? '' : !hasPt ? (loc?.label ?? '尚無定位紀錄') : loc!.state === 'device_disabled' ? loc!.label : stale ? '定位未更新' : loc!.label
  const tone = stale ? { fg: '#8a6a1f', bg: '#f6f1e3' } : hasPt ? { fg: '#437c5c', bg: '#f0f6f2' } : { fg: RISK_NONE.fg, bg: RISK_NONE.bg }   // 定位狀態色（與風險色分開）
  const av = compact ? 32 : 40
  const inlinePill = !compact && d?.status === 'ok'   // 文字較長的狀態（尚未完成今日分析等）改放第二行，避免擠壓姓名區
  return (
    <div role="button" tabIndex={0} aria-pressed={active} className="cp-ecard" onClick={onPick}
      aria-label={`${name}，今日活動狀態，${locLabel}，點擊在地圖上查看`}
      onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onPick() } }}>
      <div className="flex items-center gap-3" style={{ minWidth: 0 }}>
        <span aria-hidden className="flex items-center justify-center shrink-0" style={{ width: av, height: av, borderRadius: '50%', background: color, color: '#fff', fontSize: compact ? 15 : 18 }}><UserOutlined /></span>
        <div style={{ minWidth: 0, flex: 1 }}>
          <div className="truncate" style={{ fontSize: 'var(--cp-fs-name)', fontWeight: 600, lineHeight: 1.35, color: '#1f2d26' }}>{name}</div>
          <div style={{ fontSize: 'var(--cp-fs-aux)', color: '#8c8c8c', lineHeight: 1.4 }}>今日活動狀態</div>
        </div>
        {inlinePill && pill}
      </div>
      {!inlinePill && <div>{pill}</div>}
      <div style={{ borderTop: '1px solid #eef3ef' }} />
      <div className="flex items-center gap-2 flex-wrap" style={{ fontSize: 'var(--cp-fs-aux)', color: '#6b7280', lineHeight: 1.5 }}>
        <Pill fg={tone.fg} bg={tone.bg}><EnvironmentOutlined aria-hidden />{locLabel}</Pill>
      </div>
      <div className="flex justify-between gap-x-3 flex-wrap" style={{ fontSize: 'var(--cp-fs-aux)', color: '#6b7280', lineHeight: 1.5, minHeight: 20 }}>
        {hasPt ? <>
          <span style={{ whiteSpace: 'nowrap' }}>最後定位 {fmtTs(loc!.last_recorded_at)}</span>
          {loc!.distance_from_home_m != null && <span style={{ whiteSpace: 'nowrap' }}>距住家 {fmtM(loc!.distance_from_home_m)}</span>}
        </> : d && <span>沒有定位資料不代表長者安全</span>}
      </div>
    </div>
  )
}

export default function Dashboard() {
  const { elders, loading } = useElder()
  const mobile = !Grid.useBreakpoint().md
  const [ds, setDs] = useState<Record<string, Dash | 'err'> | null>(null)
  const [focus, setFocus] = useState<string>('all')     // 只控制首頁地圖與卡片選取，不影響其他頁面的長者選擇
  const [nonce, setNonce] = useState(0)

  // 首頁資料不依賴 Header 目前選擇的長者：每位授權長者各呼叫既有的 /dashboard（後端逐一確認家屬權限；定位資訊已包含在內）
  const [tick, setTick] = useState(0)     // 每 45 秒靜默更新一次定位（不清空畫面）
  useEffect(() => { const t = setInterval(() => { if (!document.hidden) setTick(n => n + 1) }, 45000); return () => clearInterval(t) }, [])
  useEffect(() => {
    if (loading) return
    let alive = true
    if (tick === 0) setDs(null)
    Promise.allSettled(elders.map(e => api<Dash>(`/elders/${e.id}/dashboard`))).then(rs => {
      if (!alive) return
      const m: Record<string, Dash | 'err'> = {}
      elders.forEach((e, i) => { const r = rs[i]; m[e.id] = r.status === 'fulfilled' ? r.value : 'err' })
      setDs(m)
    })
    return () => { alive = false }
  }, [elders, loading, tick])

  const items = useMemo(() => elders.map((e, i) => { const x = ds?.[e.id]; return { id: e.id, name: e.name, color: PALETTE[i % PALETTE.length], loc: x && x !== 'err' ? x.location : null } }), [elders, ds])

  if (loading) return <Loading />
  if (elders.length === 0) return <Alert type="warning" showIcon message="尚未綁定任何照護對象" />

  const first = ds ? Object.values(ds).find((x): x is Dash => x !== 'err') : undefined
  const pick = (id: string) => { setFocus(id); setNonce(n => n + 1) }
  const noLoc = items.filter(e => !e.loc?.point)
  const anyLoc = items.some(e => e.loc?.point)
  const anyStale = items.some(e => e.loc?.point && e.loc.is_stale)
  const demoLoc = items.some(e => e.loc?.point && e.loc.is_demo_data)
  const focusItem = items.find(e => e.id === focus)
  const needIntake = elders.filter(e => { const x = ds?.[e.id]; return x && x !== 'err' && x.intake && !x.intake.completed && x.intake.can_edit }).map(e => e.name)
  // 地圖高度依視窗剩餘空間調整（有上下限），避免桌面版不必要的垂直捲動
  const mapH = mobile ? 'clamp(320px, 56vh, 480px)' : 'clamp(340px, calc(100vh - 560px), 680px)'
  const n = elders.length
  const grid = mobile ? (n > 1 ? 'repeat(2, minmax(0, 1fr))' : '1fr') : 'repeat(auto-fit, minmax(250px, 1fr))'

  return (
    <div className="cp-page">
      {needIntake.length > 0 && (
        <Alert type="info" showIcon banner message={<>{needIntake.join('、')}尚未完成生活習慣訪談，系統目前以一般長者的活動基準判斷。<Link to="/manage/elders" className="ml-2">前往填寫</Link></>} />
      )}

      <Card title="照護總覽" extra={first && <span className="cp-aux">{fmtDay(first.today)}</span>}>
        <div className="cp-aux" style={{ marginBottom: 12 }}>隨時掌握家人的活動狀態與最新位置。共 {n} 位長者。</div>
        {!ds ? <Loading height={96} /> : (
          <div style={{ display: 'grid', gap: 'var(--cp-gap-card)', gridTemplateColumns: grid }}>
            {elders.map((e, i) => { const x = ds[e.id]; return (
              <ElderCard key={e.id} name={e.name} color={PALETTE[i % PALETTE.length]} d={x && x !== 'err' ? x : null} failed={x === 'err'} inactive={e.status === '停用'} active={focus === e.id} compact={mobile} onPick={() => pick(e.id)} />) })}
          </div>)}
      </Card>

      {/* 主要視覺：多長者即時位置地圖 */}
      <Card title={<span className="flex items-center gap-2 flex-wrap">即時位置{demoLoc && <Tag color="orange" style={{ marginInlineEnd: 0, fontWeight: 400 }}>模擬 GPS 資料</Tag>}</span>}
        extra={<Link to="/location"><Button size="small">{mobile ? '完整地圖' : '查看完整地圖'} <RightOutlined style={{ fontSize: 11 }} /></Button></Link>}>
        <div className="flex items-center gap-2" style={{ marginBottom: 12, flexWrap: mobile ? 'wrap' : 'nowrap' }}>
          <div className="flex-1 min-w-0"><ElderSelector withAll value={focus} onChange={pick} /></div>
          {anyLoc && <Button icon={<AimOutlined />} onClick={() => setNonce(x => x + 1)} aria-label="重新定位">{mobile ? '' : '重新定位'}</Button>}
        </div>
        <div className="cp-aux" style={{ marginBottom: 8 }}>查看所有照護對象的位置{demoLoc ? '（模擬資料，非真實手機定位）' : ''}</div>

        {(noLoc.length > 0 && ds) && <div className="mb-2 cp-aux">尚無定位：{noLoc.map(e => e.name).join('、')}（沒有定位資料不代表長者安全）</div>}
        {focusItem && !focusItem.loc?.point && ds && <Alert type="info" showIcon className="mb-2" message={`${focusItem.name}尚無定位紀錄，地圖維持目前位置。`} />}

        {!ds ? <Loading height={mapH} />
          : anyLoc ? <MultiElderMap items={items} focus={focus} nonce={nonce} height={mapH} />
          : <Empty style={{ padding: '48px 0' }} description={<><div>目前沒有任何長者的定位紀錄</div><div className="text-gray-400 text-xs">沒有定位資料不代表長者安全；有資料後地圖會顯示在這裡。</div></>} />}

        {anyStale && <div className="mt-2 cp-aux" style={{ color: '#8a6a1f' }}>標示「非即時」的是最後已知位置，並非目前即時位置，也不代表長者目前安全。</div>}
      </Card>
    </div>
  )
}
