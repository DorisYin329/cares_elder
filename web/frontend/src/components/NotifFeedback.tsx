import { useState } from 'react'
import { Button, Input, Radio, Tag, message } from 'antd'
import { CheckCircleFilled } from '@ant-design/icons'
import { fmtDateTime } from '../utils/format'

export type Fb = { feedback_id: string; elder_id: string; notification_id: string | null; date: string; verdict: string; reason_category: string | null; comment: string | null; created_at: string }
export const VCOLOR: Record<string, string> = { 準確: 'green', 誤報: 'orange', 漏報: 'red' }

/** 展開通知內容下方的家屬回饋：尚未回饋 → 表單；已回饋 → 顯示自己先前送出的內容（現有 API 不支援修改，所以只讀）。 */
export default function NotifFeedback({ fb, onSubmit }: { fb?: Fb; onSubmit: (verdict: string, comment: string) => Promise<void> }) {
  const [verdict, setVerdict] = useState<string>()
  const [comment, setComment] = useState('')
  const [busy, setBusy] = useState(false)
  const box: React.CSSProperties = { marginTop: 16, paddingTop: 12, borderTop: '1px dashed #dfe9e3' }
  const label = <div style={{ fontSize: 12, color: '#8c8c8c', marginBottom: 6, letterSpacing: 1 }}>家屬回饋</div>

  if (fb) return (
    <div style={box} data-testid="fb-done">
      {label}
      <div className="flex items-center gap-2 flex-wrap" style={{ fontSize: 14 }}>
        <CheckCircleFilled style={{ color: '#559a73' }} aria-hidden /><span>您已回饋</span><Tag color={VCOLOR[fb.verdict]} style={{ marginInlineEnd: 0 }}>{fb.verdict === '準確' ? '準確（確實有異常情況）' : fb.verdict === '誤報' ? '誤報（長者實際沒有異常）' : fb.verdict}</Tag>
        <span className="text-gray-400" style={{ fontSize: 12 }}>{fmtDateTime(fb.created_at)}</span>
      </div>
      {fb.comment && <div style={{ marginTop: 6, whiteSpace: 'pre-wrap', wordBreak: 'break-word', fontSize: 14 }}><span className="text-gray-500">補充說明　</span>{fb.comment}</div>}
      <div className="text-gray-400" style={{ fontSize: 12, marginTop: 6 }}>回饋會作為日後檢討判斷門檻的參考，不會立即改變系統的判斷結果。</div>
    </div>)

  const send = async () => {
    if (!verdict) { message.warning('請先選擇「準確」或「誤報」'); return }
    setBusy(true)
    try { await onSubmit(verdict, comment.trim()) } finally { setBusy(false) }
  }
  return (
    <div style={box} data-testid="fb-form">
      {label}
      <div style={{ fontSize: 14, fontWeight: 600, marginBottom: 8 }}>這次異常提醒是否符合長者的實際情況？</div>
      <Radio.Group value={verdict} onChange={e => setVerdict(e.target.value)} className="flex flex-col sm:flex-row gap-1" aria-label="這次異常提醒是否符合長者的實際情況">
        <Radio value="準確">準確（確實有異常情況）</Radio>
        <Radio value="誤報">誤報（長者實際沒有異常）</Radio>
      </Radio.Group>
      <Input.TextArea value={comment} onChange={e => setComment(e.target.value)} maxLength={300} showCount autoSize={{ minRows: 2, maxRows: 5 }} placeholder="補充說明（選填）" style={{ marginTop: 10 }} aria-label="補充說明（選填）" />
      <Button type="primary" onClick={send} loading={busy} style={{ marginTop: 10 }}>送出回饋</Button>
    </div>)
}
