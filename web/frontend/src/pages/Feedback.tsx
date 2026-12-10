import { useEffect, useMemo, useState } from 'react'
import { Alert, Button, Card, Col, Form, Input, List, Radio, Row, Select, Statistic, Tag, message } from 'antd'
import { api } from '../api'
import { useElder } from '../context/ElderContext'

const VCOLOR: Record<string, string> = { 準確: 'green', 誤報: 'orange', 漏報: 'red' }
const REASONS: Record<string, string[]> = {
  準確: [],
  誤報: ['當天行程有改變', '陪同外出', '去了新的但正常的地點', '其他'],
  漏報: ['長者實際有異常但沒收到通知', '通知太晚才收到', '其他'],
}

export default function Feedback() {
  const { selected } = useElder()
  const [fb, setFb] = useState<any>({ items: [], counts: {} })
  const [timeline, setTimeline] = useState<any[]>([])
  const [notifs, setNotifs] = useState<any[]>([])
  const [busy, setBusy] = useState(false)
  const [form] = Form.useForm()
  const verdict = Form.useWatch('verdict', form) as string | undefined
  const date = Form.useWatch('date', form) as string | undefined

  const load = () => {
    if (!selected) return
    api(`/elders/${selected.id}/feedback`).then(setFb)
    api(`/elders/${selected.id}/timeline?days=60`).then(r => setTimeline(r.items))
    api(`/notifications?elder_id=${selected.id}`).then(r => setNotifs(r.items))
  }
  useEffect(load, [selected])
  useEffect(() => { form.setFieldsValue({ notification_id: undefined, reason_category: undefined }) }, [date, verdict])

  const dayNotifs = useMemo(() => notifs.filter(n => n.date === date), [notifs, date])

  const submit = async (v: any) => {
    if (!selected) return
    setBusy(true)
    try {
      await api(`/elders/${selected.id}/feedback`, { method: 'POST', body: { date: v.date, verdict: v.verdict, reason_category: v.reason_category || null, notification_id: v.notification_id || null, comment: v.comment || null } })
      message.success('已送出回饋，謝謝您')
      form.resetFields()
      load()
    } catch (e: any) { message.error(e.message) } finally { setBusy(false) }
  }

  return (
    <div className="flex flex-col gap-4">
      <Card title="回報通知是否準確">
        <Alert type="info" showIcon className="mb-3" message="您的回饋會被記錄並統計，作為日後檢討判斷門檻的參考；不會立即改變系統的判斷結果。" />
        <Form form={form} layout="vertical" onFinish={submit} style={{ maxWidth: 520 }}>
          <Form.Item name="date" label="日期" rules={[{ required: true, message: '請選擇日期' }]}>
            <Select placeholder="選擇要回報的日期" showSearch options={timeline.filter(t => t.analyzed).map(t => ({ value: t.date, label: `${t.date}　${t.risk_level}` }))} />
          </Form.Item>
          <Form.Item name="verdict" label="判斷" rules={[{ required: true, message: '請選擇' }]}>
            <Radio.Group>
              <Radio.Button value="準確">準確</Radio.Button>
              <Radio.Button value="誤報">誤報（沒事卻通知）</Radio.Button>
              <Radio.Button value="漏報">漏報（有事沒通知）</Radio.Button>
            </Radio.Group>
          </Form.Item>
          {verdict && verdict !== '漏報' && dayNotifs.length > 0 && (
            <Form.Item name="notification_id" label="對應通知（選填）">
              <Select allowClear placeholder="選擇該日收到的通知" options={dayNotifs.map(n => ({ value: n.notification_id, label: `${n.source}｜${n.risk_level}｜${n.message.slice(0, 24)}…` }))} />
            </Form.Item>
          )}
          {verdict && REASONS[verdict].length > 0 && (
            <Form.Item name="reason_category" label="原因（選填）"><Select allowClear options={REASONS[verdict].map(r => ({ value: r, label: r }))} /></Form.Item>
          )}
          <Form.Item name="comment" label="補充說明（選填）" rules={[{ max: 300 }]}><Input.TextArea rows={3} /></Form.Item>
          <Button type="primary" htmlType="submit" loading={busy}>送出回饋</Button>
        </Form>
      </Card>
      <Card title="我的回饋紀錄">
        <Row gutter={16} className="mb-3">
          {['準確', '誤報', '漏報'].map(k => <Col span={8} key={k}><Statistic title={k} value={fb.counts?.[k] ?? 0} suffix="筆" /></Col>)}
        </Row>
        <List dataSource={fb.items} locale={{ emptyText: '尚無回饋' }} renderItem={(r: any) => (
          <List.Item>
            <List.Item.Meta
              title={<><span className="mr-2">{r.date}</span><Tag color={VCOLOR[r.verdict]}>{r.verdict}</Tag>{r.reason_category && <Tag>{r.reason_category}</Tag>}</>}
              description={<>{r.notification_message && <div className="text-gray-500">通知：{r.notification_message}</div>}{r.comment && <div>{r.comment}</div>}<div className="text-xs text-gray-400">{r.created_at}</div></>} />
          </List.Item>)} />
      </Card>
    </div>
  )
}
