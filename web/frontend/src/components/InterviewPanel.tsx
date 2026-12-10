import { fmtDate } from '../utils/format'
import { useEffect, useState } from 'react'
import { Alert, Button, Collapse, Input, Spin, Tag, message } from 'antd'
import { api } from '../api'

const HINT: Record<string, string> = {
  daily_routine: '例：每天大約六點起床，七點出門去公園，八點半左右回家。',
  usual_places: '例：最常去公園和早市，走路大約十五分鐘。',
  recurring_schedule: '例：每週三下午固定去診所拿藥，週末會去市場。',
  away_duration: '例：通常一個小時左右，看診那天會久一點。',
  caregiver_notes: '例：最近比較容易迷路，或習慣晚上出門散步。',
}

type Profile = { types: { type: string; weight: number }[]
  is_new_type_candidate: boolean
  candidate_type_name?: string | null
  new_type_observation?: string | null
  source: string
  source_label: string
  updated_at: string
  answers: Record<string, string> | null }

/**
 * 生活習慣訪談（原「入住訪談」）。直接依長者 ID 取得資料，不依賴 Header 目前選擇的長者。
 * 同一個元件用在「長者個人管理頁」的訪談分頁，以及「新增照護對象」的 Step 3（wizard=true，提供「略過，稍後填寫」）。
 * API 與驗證邏輯沿用原入住訪談：GET/POST /elders/<id>/intake。
 */
export default function InterviewPanel({ elderId, wizard = false, onSubmitted, onSkip }: { elderId: string; wizard?: boolean; onSubmitted?: () => void; onSkip?: () => void }) {
  const [data, setData] = useState<any>(null)
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const [editing, setEditing] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [loadErr, setLoadErr] = useState('')

  const load = () => {
    setLoadErr('')
    api(`/elders/${elderId}/intake`).then(d => { setData(d); setAnswers(d.profile?.answers ?? {}) }).catch(e => setLoadErr(e.message))
  }
  useEffect(() => { setData(null); setEditing(false); setError(''); load() }, [elderId]) // eslint-disable-line react-hooks/exhaustive-deps

  if (loadErr) return <Alert type="error" showIcon message={loadErr} action={<Button size="small" onClick={load}>重試</Button>} />
  if (!data) return <div className="flex justify-center" style={{ padding: 32 }}><Spin /></div>

  const profile: Profile | null = data.profile
  const filled = Object.values(answers).filter(v => v && v.trim()).length
  const showForm = data.can_edit && (!data.completed || editing)
  const labelOf = (k: string) => data.questions.find((q: any) => q.key === k)?.question ?? k

  const submit = async () => {
    if (busy) return
    setBusy(true); setError('')
    try {
      const r = await api(`/elders/${elderId}/intake`, { method: 'POST', body: { answers } })
      setData({ ...data, completed: true, profile: r.profile }); setEditing(false)
      message.success('已完成生活習慣訪談')
      onSubmitted?.()
    } catch (e: any) { setError(e.message) } finally { setBusy(false) }   // 失敗時保留已填內容與已建立的長者，可直接重試
  }

  return (
    <div className="flex flex-col gap-3">
      {!wizard && (
        <div className="flex items-center gap-2 flex-wrap">
          <Tag color={data.completed ? 'green' : 'orange'} style={{ marginInlineEnd: 0 }}>{data.completed ? '訪談已完成' : '尚未完成訪談'}</Tag>
          {profile && <span className="text-gray-500 text-sm">最近訪談日期：{fmtDate(profile.updated_at)}</span>}
        </div>
      )}
      <Alert type="info" showIcon
        message="透過簡單的訪談了解長者的日常生活習慣，協助系統更準確地辨識異常活動。若生活習慣有所改變，可隨時重新填寫" />
      {!data.llm_available && <Alert type="warning" showIcon message="AI 分析服務目前無法使用，請聯絡系統管理員。" />}

      
      {data.completed && profile && !editing && (
        <>
          <div
            className="rounded-lg border border-green-200 bg-green-50 p-4"
          >
            <div
              className="text-sm font-medium"
              style={{ color: '#559a73' }}
            >
              {profile.source === 'llm'
                ? 'AI 生活習慣分析'
                : '生活習慣參考'}
            </div>

            <div
              className="mt-2 text-xl font-semibold"
              style={{ color: '#437c5c' }}
            >
              {profile.is_new_type_candidate
                ? (profile.candidate_type_name || '個人生活型態')
                    .replace(/（待審）|\(待審\)/g, '')
                    .trim()
                : profile.types[0]?.type || '個人生活型態'}
            </div>

            {profile.is_new_type_candidate &&
              profile.new_type_observation && (
                <>
                  <div className="mt-4 text-sm font-medium">
                    日常生活習慣
                  </div>

                  <div
                    className="mt-1 text-sm text-gray-600"
                    style={{ whiteSpace: 'pre-wrap', lineHeight: 1.8 }}
                  >
                    {profile.new_type_observation
                      .replace(/與既有五種型態存在明顯差異/g, '')
                      .replace(/無明確契合現有五種型態的特徵/g, '')
                      .replace(/與其他既有型態存在明顯差異/g, '')
                      .replace(/故標記為新型態候選/g, '')
                      .replace(/，。/g, '。')
                      .replace(/，，/g, '，')
                      .trim()}
                  </div>
                </>
              )}

            {!profile.is_new_type_candidate &&
              profile.types.length > 1 && (
                <div className="mt-3 text-sm text-gray-600">
                  其他生活習慣：
                  {profile.types
                    .slice(1)
                    .map(t => t.type)
                    .join('、')}
                </div>
              )}

            <div
              className="mt-4 pt-3 border-t border-green-200 text-sm"
              style={{ color: '#648373', lineHeight: 1.8 }}
            >
              系統將持續了解長者的日常活動，
              逐步建立更符合個人生活習慣的照護方式。
            </div>
          </div>

          <div className="text-gray-400 text-xs">
            分析更新時間：
            {profile.updated_at.slice(0, 16).replace('T', ' ')}
          </div>
            
          {profile.source !== 'llm' && <Alert type="warning" showIcon message="目前顯示的是參考資料，尚未完成 AI 生活習慣分析。" />}
          {profile.answers && Object.values(profile.answers).some(v => v && v.trim()) && (
            <Collapse size="small" items={[{ key: 'ans', label: `最近一次訪談內容（${fmtDate(profile.updated_at)}）`,
              children: <div className="flex flex-col gap-2">{data.questions.map((q: any) => profile.answers![q.key]?.trim() && (
                <div key={q.key}><div className="text-gray-500 text-xs">{labelOf(q.key)}</div><div style={{ whiteSpace: 'pre-wrap' }}>{profile.answers![q.key]}</div></div>))}</div> }]} />
          )}
          {data.can_edit
            ? <div><Button onClick={() => { setEditing(true); setError('') }} disabled={!data.llm_available}>重新訪談</Button></div>
            : <div className="text-gray-500 text-sm">只有主要聯絡人可以重新訪談。</div>}
        </>
      )}

      {!data.completed && !data.can_edit && <Alert type="info" showIcon message="尚未完成生活習慣訪談。只有主要聯絡人可以進行訪談。" />}

      {showForm && (
        <>
          {data.completed && <Alert type="warning" showIcon message="重新訪談後，系統將依照最新的生活習慣更新分析結果。" />}
          <Alert type="warning" showIcon message="您填寫的內容會送到外部 AI 服務（OpenAI）分析。請勿填寫姓名、身分證字號、電話、住址或病歷細節。" />
          {error && <Alert type="error" showIcon message={error} description={wizard ? '長者資料已建立並保留，您可以修改內容後再試一次，或先略過、之後再補填。' : undefined} role="alert" />}
          <div className="flex flex-col gap-4">
            {data.questions.map((q: any) => (
              <div key={q.key}>
                <div className="mb-1" style={{ fontWeight: 500 }}>{q.question}</div>
                <Input.TextArea value={answers[q.key] ?? ''} onChange={e => setAnswers({ ...answers, [q.key]: e.target.value })} autoSize={{ minRows: 2, maxRows: 5 }}
                  maxLength={data.max_answer} showCount placeholder={HINT[q.key]} disabled={busy} />
              </div>))}
          </div>
          <div className="flex items-center gap-3 flex-wrap">
            <Button type="primary" onClick={submit} loading={busy} disabled={filled < 2 || !data.llm_available}>送出訪談</Button>
            {wizard && <Button onClick={onSkip} disabled={busy}>略過，稍後填寫</Button>}
            {editing && <Button onClick={() => { setEditing(false); setError('') }} disabled={busy}>取消</Button>}
            <span className="text-gray-400 text-xs">{busy ? 'AI 分析中，約需 10～30 秒，請勿關閉頁面。' : '至少回答 2 題，回答越具體越準確。'}</span>
          </div>
        </>
      )}
      {wizard && !showForm && <div><Button type="primary" onClick={onSkip}>下一步</Button></div>}
    </div>
  )
}
