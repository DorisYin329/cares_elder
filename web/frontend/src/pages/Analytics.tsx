import { useEffect, useMemo, useState } from 'react'
import { Card, Segmented, Alert, Empty, Statistic, Row, Col } from 'antd'
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api'
import { useElder } from '../context/ElderContext'
import ElderSelector from '../components/ElderSelector'
import { riskStyle, RISK_STYLE } from '../components/riskStyle'
import { fmtDate } from '../utils/format'

const METRICS: Record<string, { label: string; unit: string; fmt?: (v: number) => string }> = {
  total_distance_km: { label: '移動距離', unit: '公里' },
  outdoor_duration_minutes: { label: '外出時間', unit: '分鐘' },
  max_stay_minutes: { label: '單次最長停留', unit: '分鐘' },
  route_deviation_m: { label: '路線偏離', unit: '公尺' },
  departure_hour: { label: '出門時間', unit: '', fmt: v => { const t = Math.round(v * 60); return `${String(Math.floor(t / 60)).padStart(2, '0')}:${String(t % 60).padStart(2, '0')}` } },
  unknown_location_count: { label: '陌生地點數', unit: '個' },
}

export default function Analytics() {
  const { selected } = useElder()
  const [items, setItems] = useState<any[]>([])
  const [days, setDays] = useState(30)
  const [metric, setMetric] = useState('total_distance_km')
  useEffect(() => { if (selected) api(`/elders/${selected.id}/analytics?days=${days}`).then(r => setItems(r.items)) }, [selected, days])

  const m = METRICS[metric]
  const fmt = (v: any) => (v == null ? '—' : m.fmt ? m.fmt(v) : `${Math.round(v * 10) / 10}${m.unit}`)
  const baseline = useMemo(() => {
    const v = items.filter(i => i.risk_level === '正常' && i[metric] != null).map(i => i[metric] as number)
    return v.length >= 3 ? v.reduce((a, b) => a + b, 0) / v.length : null
  }, [items, metric])
  const abnormal = items.filter(i => i.risk_level && i.risk_level !== '正常').length

  const Dot = (p: any) => {
    const c = riskStyle(p.payload.risk_level).chart
    return <circle key={p.index} cx={p.cx} cy={p.cy} r={p.payload.risk_level && p.payload.risk_level !== '正常' ? 5 : 3} fill={c} stroke="#fff" />
  }

  return (
    <Card title="活動分析">
      <div className="mb-3"><ElderSelector /></div>
      <div className="flex gap-3 mb-3 flex-wrap">
        <div className="cp-scroll-x"><Segmented value={metric} onChange={v => setMetric(v as string)} options={Object.entries(METRICS).map(([k, v]) => ({ value: k, label: v.label }))} /></div>
        <Segmented value={days} onChange={v => setDays(v as number)} options={[{ value: 14, label: '14 天' }, { value: 30, label: '30 天' }, { value: 90, label: '90 天' }]} />
      </div>
      {items.length === 0 ? <Empty description="尚無活動資料" /> : (
        <>
          <Row gutter={16} className="mb-3">
            <Col span={8}><Statistic title="資料天數" value={items.length} suffix="天" valueStyle={{ fontSize: 22 }} /></Col>
            <Col span={8}><Statistic title="判定異常天數" value={abnormal} suffix="天" valueStyle={{ fontSize: 22 }} /></Col>
            <Col span={8}><Statistic title={`正常日平均（${m.label}）`} value={baseline == null ? '資料不足' : fmt(baseline)} valueStyle={{ fontSize: 22 }} /></Col>
          </Row>
          <div style={{ width: '100%', height: 320 }}>
            <ResponsiveContainer>
              <LineChart data={items} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="date" tickFormatter={(d: string) => fmtDate(d).slice(5)} minTickGap={20} />
                <YAxis tickFormatter={(v: number) => (m.fmt ? m.fmt(v) : String(v))} width={60} />
                <Tooltip formatter={(v: any) => [fmt(v), m.label]} labelFormatter={(l: any, p: any) => `${fmtDate(l)}　${p?.[0]?.payload?.risk_level ?? '尚未分析'}`} />
                {baseline != null && <ReferenceLine y={baseline} stroke="#8c8c8c" strokeDasharray="4 4" />}
                <Line type="monotone" dataKey={metric} stroke="#559a73" dot={<Dot />} connectNulls isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
          <div className="text-xs text-gray-500 mt-2">圓點顏色＝當日風險等級（紅＝高、橘＝中、黃＝低、綠＝正常、灰＝尚未分析）；虛線＝期間內正常日平均。</div>
          <Alert className="mt-3" type="info" showIcon message="圖表僅呈現已計算的每日特徵，風險等級以每日判斷結果為準。" />
        </>
      )}
    </Card>
  )
}
