import { useEffect, useState } from 'react'
import { Alert, Button, Card, InputNumber, Modal, Popconfirm, Radio, Table, Tag, message, Typography } from 'antd'
import { api } from '../api'
import { useElder } from '../context/ElderContext'
import ElderSelector from '../components/ElderSelector'
import { fmtDateTime } from '../utils/format'

export default function ManageFamily() {
  const { selected } = useElder()
  const [rows, setRows] = useState<any[]>([])
  const load = () => { if (selected) api(`/elders/${selected.id}/family`).then(r => setRows(r.items)) }
  useEffect(load, [selected])
  const change = async (lv: string) => {
    if (!selected) return
    try { await api(`/elders/${selected.id}/family/me`, { method: 'PUT', body: { notify_level: lv } }); message.success('已更新通知偏好'); load() }
    catch (e: any) { message.error(e.message) }
  }
  const isPrimary = !!rows.find(r => r.is_me)?.is_primary
  const [invites, setInvites] = useState<any[]>([])
  const [uses, setUses] = useState(1); const [hours, setHours] = useState(48)
  const [made, setMade] = useState<any>(null)
  const loadInv = () => { if (selected && isPrimary) api(`/elders/${selected.id}/invites`).then(r => setInvites(r.items)).catch(() => setInvites([])); else setInvites([]) }
  useEffect(loadInv, [selected, isPrimary])
  const create = async () => {
    if (!selected) return
    try { setMade(await api(`/elders/${selected.id}/invites`, { method: 'POST', body: { max_uses: uses, ttl_hours: hours } })); loadInv() }
    catch (e: any) { message.error(e.message) }
  }
  const revoke = async (id: string) => { if (!selected) return; try { await api(`/elders/${selected.id}/invites/${id}`, { method: 'DELETE' }); loadInv() } catch (e: any) { message.error(e.message) } }
  return (
    <div className="cp-page">
    <Card title="家屬綁定管理">
      <div className="mb-3"><ElderSelector /></div>
      <Alert type="info" showIcon className="mb-3" message="可檢視此長者的綁定家屬，並調整自己的通知偏好；無法修改其他家屬的設定。「只收高風險」只會收到高風險通知，其餘通知僅留存紀錄、不發送。" />
      <Table rowKey="name" dataSource={rows} pagination={false} scroll={{ x: 'max-content' }} columns={[
        { title: '家屬', dataIndex: 'name', render: (v: string, r: any) => <>{v}{r.is_me && <Tag className="ml-1" color="green">我</Tag>}{r.is_primary && <Tag color="blue">主要聯絡人</Tag>}</> },
        { title: '關係', dataIndex: 'relationship' },
        { title: '通知方式', dataIndex: 'notify_channel' },
        { title: '通知偏好', dataIndex: 'notify_level', render: (v: string, r: any) => r.is_me
          ? <Radio.Group value={v} onChange={e => change(e.target.value)} optionType="button" options={['全部', '只收高風險']} />
          : v },
      ]} />
    </Card>
    {isPrimary && <Card title="邀請家屬共同照護">
      <Alert type="info" showIcon className="mb-3" message="只有主要聯絡人可以建立邀請碼。邀請碼只會顯示一次，請直接提供給要加入的家屬；對方登入後到「照護對象管理」按「新增照護對象」，選擇「使用邀請碼綁定」輸入即可。" />
      <div className="flex gap-3 items-center flex-wrap mb-3">
        可使用次數 <InputNumber min={1} max={5} value={uses} onChange={v => setUses(v ?? 1)} />
        有效時數 <InputNumber min={1} max={168} value={hours} onChange={v => setHours(v ?? 48)} />
        <Button type="primary" onClick={create}>產生邀請碼</Button>
      </div>
      <Table rowKey="invite_id" size="small" dataSource={invites} pagination={false} locale={{ emptyText: '尚無邀請碼' }} scroll={{ x: 'max-content' }} columns={[
        { title: '建立時間', dataIndex: 'created_at', render: (v: string) => fmtDateTime(v) }, { title: '到期時間', dataIndex: 'expires_at', render: (v: string) => fmtDateTime(v) },
        { title: '使用', render: (_: any, r: any) => `${r.used_count}/${r.max_uses}` },
        { title: '狀態', dataIndex: 'status', render: (v: string) => <Tag color={v === '有效' ? 'green' : 'default'}>{v}</Tag> },
        { title: '', render: (_: any, r: any) => r.status === '有效' && <Popconfirm title="撤銷此邀請碼？" okText="撤銷" cancelText="取消" onConfirm={() => revoke(r.invite_id)}><Button size="small" danger>撤銷</Button></Popconfirm> },
      ]} />
    </Card>}
    <Modal open={!!made} onCancel={() => setMade(null)} title="邀請碼已產生" footer={<Button type="primary" onClick={() => setMade(null)}>我已複製／記下</Button>}>
      <Alert type="warning" showIcon className="mb-3" message="這個邀請碼只會顯示這一次" />
      <div className="text-center text-2xl font-mono tracking-widest my-3"><Typography.Text copyable>{made?.code}</Typography.Text></div>
      <div className="text-gray-500 text-sm">有效至 {fmtDateTime(made?.expires_at)}，可使用 {made?.max_uses} 次。</div>
    </Modal>
    </div>
  )
}
