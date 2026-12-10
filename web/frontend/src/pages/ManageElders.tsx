import { useEffect, useState } from 'react'
import { Alert, Button, Card, Empty, Grid, Tag } from 'antd'
import { PlusOutlined, UserOutlined, TeamOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import { api } from '../api'
import { Loading } from '../components/ui'

type Row = { id: string; name: string; age: number; gender: string; status: string; relationship: string; is_primary: boolean; family_count: number; intake_completed: boolean }

function ElderCard({ r, color, onOpen }: { r: Row; color: string; onOpen: (tab?: string) => void }) {
  return (
    <div className="cp-surface flex flex-col" style={{ padding: 'var(--cp-pad-card)', gap: 12, minWidth: 0 }}>
      <div className="flex items-center gap-3" style={{ minWidth: 0 }}>
        <span aria-hidden className="flex items-center justify-center shrink-0" style={{ width: 40, height: 40, borderRadius: '50%', background: color, color: '#fff', fontSize: 18 }}><UserOutlined /></span>
        <div style={{ minWidth: 0, flex: 1 }}>
          <div className="truncate" style={{ fontSize: 'var(--cp-fs-name)', fontWeight: 600, color: '#1f2d26', lineHeight: 1.4 }}>{r.name}</div>
          <div style={{ fontSize: 'var(--cp-fs-aux)', color: '#8c8c8c' }}>{r.age} 歲・{r.gender}</div>
        </div>
        <Tag color={r.status === '使用中' ? 'green' : 'default'} style={{ marginInlineEnd: 0 }}>{r.status === '使用中' ? '照護中' : '已結束照護'}</Tag>
      </div>
      <div style={{ borderTop: '1px solid #eef3ef' }} />
      <dl className="m-0 grid" style={{ gridTemplateColumns: 'auto 1fr', gap: '6px 12px', fontSize: 'var(--cp-fs-body)' }}>
        <dt className="text-gray-500">我的關係</dt>
        <dd className="m-0">{r.relationship}{r.is_primary && <Tag color="blue" className="ml-2" style={{ marginInlineEnd: 0 }}>主要聯絡人</Tag>}</dd>
        <dt className="text-gray-500">生活習慣訪談</dt>
        <dd className="m-0">{r.intake_completed ? <Tag color="green" style={{ marginInlineEnd: 0 }}>已完成</Tag> : <Tag color="orange" style={{ marginInlineEnd: 0 }}>尚未完成</Tag>}</dd>
        <dt className="text-gray-500">綁定家屬</dt>
        <dd className="m-0"><TeamOutlined className="mr-1" />{r.family_count} 位</dd>
      </dl>
      <div className="flex gap-2 flex-wrap" style={{ marginTop: 'auto' }}>
        <Button type="primary" onClick={() => onOpen()}>管理資料</Button>
        <Button onClick={() => onOpen('interview')}>生活習慣訪談</Button>
      </div>
    </div>
  )
}

export default function ManageElders() {
  const nav = useNavigate()
  const mobile = !Grid.useBreakpoint().md
  const [rows, setRows] = useState<Row[] | null>(null)
  const [error, setError] = useState('')
  useEffect(() => { api('/manage/elders').then(r => setRows(r.elders)).catch(e => setError(e.message)) }, [])
  const PALETTE = ['#e0752d', '#3b82c4', '#8e5ea2', '#2e9e83', '#c9577a', '#7a8b2d']

  return (
    <div className="cp-page">
      <Card title="照護對象管理" extra={<Button type="primary" icon={<PlusOutlined />} onClick={() => nav('/manage/elders/new')}>新增照護對象</Button>}>
        <div className="cp-aux mb-3">管理家人的基本資料、生活習慣及照護設定。{rows ? `目前照護 ${rows.length} 位長者。` : ''}</div>
        {error && <Alert type="error" showIcon message={error} />}
        {!rows && !error && <Loading />}
        {rows && rows.length === 0 && (
          <Empty description={<><div style={{ fontWeight: 600 }}>還沒有照護對象</div><div className="text-gray-500 text-sm">建立新的長者資料，或使用家人提供的邀請碼加入共同照護。</div></>}>
            <div className="flex gap-2 justify-center flex-wrap">
              <Button type="primary" icon={<PlusOutlined />} onClick={() => nav('/manage/elders/new?mode=create')}>建立新的照護對象</Button>
              <Button onClick={() => nav('/manage/elders/new?mode=bind')}>使用邀請碼綁定</Button>
            </div>
          </Empty>
        )}
        {rows && rows.length > 0 && (
          <div style={{ display: 'grid', gap: 'var(--cp-gap-card)', gridTemplateColumns: mobile ? '1fr' : 'repeat(auto-fill, minmax(320px, 1fr))' }}>
            {rows.map((r, i) => <ElderCard key={r.id} r={r} color={PALETTE[i % PALETTE.length]} onOpen={tab => nav(`/manage/elders/${r.id}${tab ? `?tab=${tab}` : ''}`)} />)}
          </div>
        )}
      </Card>
    </div>
  )
}
