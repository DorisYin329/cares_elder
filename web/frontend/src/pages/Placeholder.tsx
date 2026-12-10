import { Card, Alert, Tag } from 'antd'
import { useElder } from '../context/ElderContext'

export default function Placeholder({ title, desc, api }: { title: string; desc: string; api: string[] }) {
  const { selected } = useElder()
  return (
    <Card title={title}>
      <Alert type="info" showIcon message="此頁面為路由骨架，功能將於後續階段實作" description={desc} />
      <p className="mt-4">目前照護對象：<b>{selected ? selected.name : "—"}</b></p>
      <p>對應 API：{api.map(a => <Tag key={a}>{a}</Tag>)}</p>
    </Card>
  )
}
