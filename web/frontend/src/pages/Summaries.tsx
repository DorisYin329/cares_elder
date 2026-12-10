import { useEffect, useMemo, useState } from 'react'
import { Card, List, Tag, Alert, Segmented, Select, Empty, Tabs } from 'antd'
import { api } from '../api'
import { useElder } from '../context/ElderContext'
import ElderSelector from '../components/ElderSelector'
import { RISK_STYLE } from '../components/riskStyle'
import { fmtDate } from '../utils/format'

const COLOR: Record<string, string> = Object.fromEntries(Object.entries(RISK_STYLE).map(([k, v]) => [k, v.tag]))
const SRC: Record<string, string> = { llm: 'blue', fallback: 'default', mock: 'orange', other: 'default' }

export default function Summaries() {
  const { selected } = useElder()
  const [data, setData] = useState<any>(null)
  const [days, setDays] = useState(30)
  const [level, setLevel] = useState<string>('all')
  useEffect(() => { if (selected) api(`/elders/${selected.id}/summaries?days=${days}`).then(setData) }, [selected, days])

  const items = useMemo(() => (data?.daily ?? []).filter((d: any) => level === 'all' || d.risk_level === level), [data, level])
  const hasMock = data?.is_mock

  const daily = (
    <>
      {hasMock && <Alert type="warning" showIcon className="mb-3" message="部分摘要為模擬模板產生（非真實 LLM），已於各筆標示" />}
      <div className="flex gap-3 mb-3 flex-wrap items-center">
        <Segmented value={days} onChange={v => setDays(v as number)} options={[{ value: 14, label: '近 14 天' }, { value: 30, label: '近 30 天' }, { value: 90, label: '近 90 天' }]} />
        <Select value={level} onChange={setLevel} style={{ width: 140 }} options={[{ value: 'all', label: '全部風險等級' }, ...['高風險', '中風險', '低風險', '正常'].map(v => ({ value: v, label: v }))]} />
        <span className="text-gray-400 text-xs">共 {items.length} 筆</span>
      </div>
      <List dataSource={items} locale={{ emptyText: <Empty description="沒有符合的摘要" /> }} renderItem={(d: any) => (
        <List.Item>
          <List.Item.Meta
            title={<><span className="mr-2">{fmtDate(d.date)}</span>{d.risk_level && <Tag color={COLOR[d.risk_level]}>{d.risk_level}</Tag>}<Tag color={SRC[d.source]}>{d.source_label}</Tag></>}
            description={<p className="text-gray-800 m-0">{d.summary_text}</p>} />
        </List.Item>)} />
    </>
  )

  const weekly = (data?.weekly?.length ?? 0) === 0 ? <Empty description={data?.weekly_note ?? '尚無每週摘要'} /> : (
    <List dataSource={data.weekly} renderItem={(w: any) => (
      <List.Item>
        <List.Item.Meta
          title={<><span className="mr-2">{fmtDate(w.week_start)} ～ {fmtDate(w.week_end)}</span>{w.is_partial && <Tag>未滿一週，截至 {fmtDate(w.last_data_date).slice(5)}</Tag>}<Tag color={SRC[w.source]}>{w.source_label}</Tag></>}
          description={<p className="text-gray-800 m-0">{w.summary_text}</p>} />
      </List.Item>)} />
  )

  return (
    <Card title="每日及每週照護摘要">
      <div className="mb-3"><ElderSelector /></div>
      <Alert type="info" showIcon className="mb-3" message="摘要僅重新敘述系統已完成的分析結果，不會改變風險判定。" />
      <Tabs items={[
        { key: 'd', label: '每日摘要', children: daily },
        { key: 'w', label: '每週摘要', children: weekly },
      ]} />
    </Card>
  )
}
