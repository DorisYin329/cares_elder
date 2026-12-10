import { useEffect, useState } from 'react'
import { Button, DatePicker, Drawer, Empty, Form, Input, Modal, Select, Tag, message } from 'antd'
import dayjs from 'dayjs'
import { api } from '../api'
import { VCOLOR, type Fb } from './NotifFeedback'
import { fmtDate as fd, fmtDateTime } from '../utils/format'

type E = { id: string; name: string }
const fmtDate = (s: string) => fd(s)

/** 回報未通知異常（漏報）：系統沒產生通知，所以不能放在通知底下；沿用既有回饋 API，verdict＝漏報。 */
export function MissedModal({ open, elders, defaultElder, onClose, onDone }: { open: boolean; elders: E[]; defaultElder?: string; onClose: () => void; onDone: (elderId: string) => void }) {
  const [form] = Form.useForm(); const [busy, setBusy] = useState(false)
  useEffect(() => { if (open) { form.resetFields(); form.setFieldsValue({ elder: defaultElder ?? (elders.length === 1 ? elders[0].id : undefined) }) } }, [open])   // eslint-disable-line react-hooks/exhaustive-deps
  const submit = async (v: any) => {
    setBusy(true)
    try {
      await api(`/elders/${v.elder}/feedback`, { method: 'POST', body: { date: v.date.format('YYYY-MM-DD'), verdict: '漏報', notification_id: null, comment: v.comment.trim() } })
      message.success('已送出，謝謝您的回報'); onDone(v.elder); onClose()
    } catch (e: any) { message.error(e.message || '送出失敗') } finally { setBusy(false) }
  }
  return (
    <Modal open={open} title="回報未通知異常" onCancel={onClose} footer={null} destroyOnClose width={480}>
      <div className="text-gray-500" style={{ fontSize: 13, marginBottom: 12 }}>長者發生了異常，但系統沒有通知您時，請在這裡回報。</div>
      <Form form={form} layout="vertical" onFinish={submit} requiredMark={false}>
        <Form.Item name="elder" label="照護對象" rules={[{ required: true, message: '請選擇照護對象' }]}><Select placeholder="選擇照護對象" options={elders.map(e => ({ value: e.id, label: e.name }))} /></Form.Item>
        <Form.Item name="date" label="異常發生日期" rules={[{ required: true, message: '請選擇日期' }]}><DatePicker style={{ width: '100%' }} format="YYYY/MM/DD" disabledDate={d => d.isAfter(dayjs(), 'day')} inputReadOnly /></Form.Item>
        <Form.Item name="comment" label="異常情況說明" rules={[{ required: true, whitespace: true, message: '請簡單說明發生了什麼事' }, { max: 300, message: '最多 300 字' }]}><Input.TextArea rows={4} maxLength={300} showCount placeholder="例如：長者下午走失約一小時，家人自己找到，但沒有收到通知" /></Form.Item>
        <div className="flex justify-end gap-2"><Button onClick={onClose}>取消</Button><Button type="primary" htmlType="submit" loading={busy}>送出回饋</Button></div>
      </Form>
    </Modal>)
}

/** 我的回饋紀錄：所有有權限長者的回饋（含舊的日期層級紀錄與漏報）。只列清單，不放統計卡片。 */
export function RecordsDrawer({ open, onClose, items, elders, onJump }: { open: boolean; onClose: () => void; items: Fb[]; elders: E[]; onJump: (f: Fb) => void }) {
  const nameOf = (id: string) => elders.find(e => e.id === id)?.name ?? id
  return (
    <Drawer open={open} onClose={onClose} title="我的回饋紀錄" width={Math.min(480, typeof window !== 'undefined' ? window.innerWidth : 480)}>
      {items.length === 0 ? <Empty description="尚無回饋紀錄" /> : (
        <div className="flex flex-col">
          {items.map(f => (
            <div key={f.feedback_id} data-testid="fb-record" style={{ padding: '12px 0', borderBottom: '1px solid #eef3f0' }}>
              <div className="flex items-center gap-2 flex-wrap"><b>{fmtDate(f.date)}</b><span>{nameOf(f.elder_id)}</span><Tag color={VCOLOR[f.verdict]} style={{ marginInlineEnd: 0 }}>{f.verdict}</Tag></div>
              <div className="text-gray-500" style={{ fontSize: 13, marginTop: 2 }}>{f.notification_id ? '對應一則異常通知' : f.verdict === '漏報' ? '未通知的異常' : '當日回饋（舊紀錄，未對應單一通知）'}・{fmtDateTime(f.created_at)}</div>
              {f.comment && <div style={{ marginTop: 4, whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>{f.comment}</div>}
              {f.notification_id && <Button type="link" size="small" style={{ padding: 0 }} onClick={() => onJump(f)}>查看該則通知</Button>}
            </div>))}
        </div>)}
    </Drawer>)
}
