import { useEffect, useState } from 'react'
import { Alert, Button, Card, DatePicker, Form, Input, List, Popconfirm, Tag, message } from 'antd'
import { api } from '../api'
import { useElder } from '../context/ElderContext'
import ElderSelector from '../components/ElderSelector'
import { fmtDate, fmtDateTime } from '../utils/format'

export default function Reschedule() {
  const { selected } = useElder()
  const [items, setItems] = useState<any[]>([])
  const [busy, setBusy] = useState(false)
  const [form] = Form.useForm()
  const load = () => { if (selected) api(`/elders/${selected.id}/reschedules`).then(r => setItems(r.items)) }
  useEffect(load, [selected])

  const submit = async (v: any) => {
    if (!selected) return
    setBusy(true)
    try {
      await api(`/elders/${selected.id}/reschedules`, { method: 'POST', body: { date: v.date.format('YYYY-MM-DD'), note: v.note, expected_place: v.expected_place || null, expected_time_window: v.expected_time_window || null } })
      message.success('已登記')
      form.resetFields()
      load()
    } catch (e: any) { message.error(e.message) } finally { setBusy(false) }
  }

  const remove = async (id: string) => {
    if (!selected) return
    try { await api(`/elders/${selected.id}/reschedules/${id}`, { method: 'DELETE' }); message.success('已刪除'); load() }
    catch (e: any) { message.error(e.message) }
  }

  return (
    <div className="flex flex-col gap-4">
      <Card title="登記行程改變">
        <div className="mb-3"><ElderSelector guard={() => form.isFieldsTouched()} /></div>
        <Alert type="info" showIcon className="mb-3" message="若長者當天因就醫、探訪等原因行程與平常不同，可事先登記。登記資料會在該日的每日分析時一併參考；登記後不會因此自動判定為正常。" />
        <Form form={form} layout="vertical" onFinish={submit} style={{ maxWidth: 480 }}>
          <Form.Item name="date" label="改期日期" rules={[{ required: true, message: '請選擇日期' }]}><DatePicker className="w-full" format="YYYY/MM/DD" /></Form.Item>
          <Form.Item name="note" label="說明" rules={[{ required: true, message: '請填寫說明' }, { max: 200 }]}><Input.TextArea rows={2} placeholder="例：改為週三回診" /></Form.Item>
          <Form.Item name="expected_place" label="預期地點（選填）" rules={[{ max: 50 }]}><Input placeholder="例：台大醫院" /></Form.Item>
          <Form.Item name="expected_time_window" label="預期出門時段（選填）" rules={[{ max: 30 }]}><Input placeholder="例：09:00-11:00" /></Form.Item>
          <Button type="primary" htmlType="submit" loading={busy}>送出登記</Button>
        </Form>
      </Card>
      <Card title="登記紀錄">
        <List dataSource={items} locale={{ emptyText: '尚無登記' }} renderItem={(r: any) => (
          <List.Item actions={[<Popconfirm key="d" title="確定刪除此登記？" okText="刪除" cancelText="取消" onConfirm={() => remove(r.reschedule_id)}><Button size="small" danger>刪除</Button></Popconfirm>]}>
            <List.Item.Meta
              title={<><span className="mr-2">{fmtDate(r.date)}</span>{r.consistency_result ? <Tag color="blue">{r.consistency_result}</Tag> : <Tag>尚未比對</Tag>}</>}
              description={<>{r.note}{r.expected_place && `｜地點：${r.expected_place}`}{r.expected_time_window && `｜時段：${r.expected_time_window}`}
                <div className="text-xs text-gray-400">{r.member_name} 於 {fmtDateTime(r.registered_at)} 登記</div></>} />
          </List.Item>)} />
      </Card>
    </div>
  )
}
