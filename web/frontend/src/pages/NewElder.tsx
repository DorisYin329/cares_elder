import { useState } from 'react'
import { Alert, Button, Card, Form, Input, InputNumber, Radio, Result, Steps, message } from 'antd'
import { ArrowLeftOutlined, KeyOutlined, UserAddOutlined } from '@ant-design/icons'
import { MapContainer, TileLayer, CircleMarker, useMapEvents } from 'react-leaflet'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { useElder } from '../context/ElderContext'
import { AddressSearch, FlyTo } from '../components/AddressSearch'
import InterviewPanel from '../components/InterviewPanel'

function Picker({ onPick }: { onPick: (lat: number, lng: number) => void }) {
  useMapEvents({ click: e => onPick(Math.round(e.latlng.lat * 1e5) / 1e5, Math.round(e.latlng.lng * 1e5) / 1e5) })
  return null
}

type Basic = { display_name: string; age: number; gender: string; relationship: string }

/** 建立新的照護對象：基本資料 → 住家位置（此步驟送出時建立長者，只會建立一次）→ 生活習慣訪談（可略過／失敗可重試）→ 完成。 */
function CreateWizard() {
  const nav = useNavigate()
  const { refresh } = useElder()
  const [form] = Form.useForm()
  const [step, setStep] = useState(0)
  const [basic, setBasic] = useState<Basic | null>(null)
  const [home, setHome] = useState<{ lat: number; lng: number } | null>(null)
  const [fly, setFly] = useState<{ lat: number; lng: number } | null>(null)
  const [created, setCreated] = useState<{ id: string; name: string } | null>(null)   // 一旦建立就記住：之後只做訪談，不會再次建立
  const [interviewDone, setInterviewDone] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const next1 = async () => {
    let v: any
    try { v = await form.validateFields() } catch { return }   // 驗證未通過：欄位下方已顯示提示，停留在此步驟
    setBasic({ ...v, display_name: v.display_name.trim(), relationship: v.relationship.trim() }); setError(''); setStep(1)
  }
  const create = async () => {
    if (busy || created) return
    if (!basic) return
    if (!home) { setError('請輸入地址查詢，或在地圖上點選長者住家位置'); return }
    setBusy(true); setError('')
    try {
      const r = await api('/elders', { method: 'POST', body: { ...basic, home_lat: home.lat, home_lng: home.lng } })
      setCreated({ id: r.elder.id, name: r.elder.name ?? basic.display_name })
      message.success('已建立長者資料')
      await refresh(r.elder.id)
      setStep(2)
    } catch (e: any) { setError(e.message) } finally { setBusy(false) }
  }

  return (
    <div style={{ maxWidth: 760, width: '100%' }}>
      <Steps size="small" current={step} responsive={false} labelPlacement="vertical" className="mb-4 cp-steps"
        items={[{ title: '基本資料' }, { title: '住家位置' }, { title: '生活習慣' }, { title: '完成' }]} />
      <div className="cp-surface" style={{ padding: 'calc(var(--cp-pad-card) + 4px)' }}>
        {error && step < 2 && <Alert type="error" showIcon className="mb-3" message={error} role="alert" />}

        <div style={{ display: step === 0 ? 'block' : 'none' }}>
          <h2 className="mt-0" style={{ fontSize: 'var(--cp-fs-section)' }}>長者基本資料</h2>
          <Form form={form} layout="vertical" requiredMark={false} disabled={!!created}>
            <Form.Item name="display_name" label="長者稱呼" rules={[{ required: true, whitespace: true, message: '請輸入稱呼' }, { max: 20 }]}><Input placeholder="例：王奶奶" style={{ maxWidth: 360 }} /></Form.Item>
            <div className="flex gap-x-6 flex-wrap">
              <Form.Item name="age" label="年齡"
                rules={[
                  {
                    required: true,
                    message: '請輸入年齡',
                  },
                  {
                    type: 'integer',
                    min: 40,
                    max: 120,
                    message: '年齡需介於 40～120 歲',
                  },
                ]}
>
                <InputNumber
                  min={40}
                  max={120}
                  precision={0}
                  style={{ width: 140 }}
                />
              </Form.Item>
              <Form.Item name="gender" label="性別" rules={[{ required: true, message: '請選擇性別' }]}><Radio.Group options={['女', '男']} optionType="button" /></Form.Item>
            </div>
            <Form.Item name="relationship" label="您與長者的關係" rules={[{ required: true, whitespace: true, message: '請輸入關係' }, { max: 10 }]}><Input placeholder="例：女兒" style={{ width: 200 }} /></Form.Item>
          </Form>
          <div className="flex justify-end gap-2"><Button onClick={() => nav('/manage/elders')}>取消</Button><Button type="primary" onClick={next1}>下一步</Button></div>
        </div>

        {step === 1 && (
          <div>
            <h2 className="mt-0" style={{ fontSize: 'var(--cp-fs-section)' }}>住家位置</h2>
            <p className="text-gray-500 text-sm" style={{ marginTop: -4 }}>用來判斷長者離家的距離。按「建立並繼續」時才會建立長者資料。</p>
            <AddressSearch onPick={h => { setHome({ lat: h.lat, lng: h.lng }); setFly({ lat: h.lat, lng: h.lng }); setError('') }} />
            <div style={{ height: 'clamp(260px, 40vh, 360px)', borderRadius: 10, overflow: 'hidden' }}>
              <MapContainer center={[25.02, 121.48]} zoom={12} style={{ height: '100%', width: '100%' }}>
                <TileLayer attribution="&copy; OpenStreetMap" url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" />
                <Picker onPick={(lat, lng) => { setHome({ lat, lng }); setError('') }} />
                <FlyTo target={fly} />
                {home && <CircleMarker center={[home.lat, home.lng]} radius={9} pathOptions={{ color: '#437c5c', fillOpacity: 0.9 }} />}
              </MapContainer>
            </div>
            <div className="text-gray-500 text-xs mt-2">{home ? `已選擇：${home.lat}, ${home.lng}（可再點地圖微調）` : '請輸入地址查詢，或直接在地圖上點選住家位置'}</div>
            <div className="flex justify-between gap-2 mt-4"><Button onClick={() => { setError(''); setStep(0) }} disabled={busy}>上一步</Button><Button type="primary" onClick={create} loading={busy}>建立並繼續</Button></div>
          </div>
        )}

        {step === 2 && created && (
          <div>
            <Alert type="success" showIcon className="mb-3" message={`已建立「${created.name}」的資料`} description="接下來做生活習慣訪談，讓系統先了解長者的日常；也可以略過，之後隨時在長者管理頁補填。略過時系統會先以一般長者的活動基準開始，累積足夠天數的資料後才會顯示分析結果，在此之前不會顯示為「正常」。" />
            <h2 style={{ fontSize: 'var(--cp-fs-section)', marginTop: 0 }}>生活習慣訪談</h2>
            <InterviewPanel elderId={created.id} wizard onSubmitted={() => { setInterviewDone(true); setStep(3) }} onSkip={() => setStep(3)} />
          </div>
        )}

        {step === 3 && created && (
          <Result status="success" title={`已建立「${created.name}」`}
            subTitle={interviewDone ? '生活習慣訪談已完成，系統會以訪談結果作為初期判斷參考。' : '生活習慣訪談尚未填寫，可隨時到長者管理頁補填。'}
            extra={[<Button key="b" onClick={() => nav('/manage/elders')} type="primary">返回照護對象管理</Button>,
              <Button key="m" onClick={() => nav(`/manage/elders/${created.id}${interviewDone ? '' : '?tab=interview'}`)}>{interviewDone ? '查看長者資料' : '現在補填訪談'}</Button>]} />
        )}
      </div>
    </div>
  )
}

function BindElder() {
  const { refresh } = useElder()
  const nav = useNavigate()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const submit = async (v: any) => {
    if (busy) return
    setBusy(true); setError('')
    try {
      const r = await api('/invites/redeem', { method: 'POST', body: { code: v.code, relationship: v.relationship.trim() } })
      message.success('已綁定照護對象')
      await refresh(r.elder.id)
      nav('/manage/elders', { replace: true })
    } catch (e: any) { setError(e.message) } finally { setBusy(false) }
  }
  return (
    <div className="cp-surface" style={{ maxWidth: 560, padding: 'calc(var(--cp-pad-card) + 4px)' }}>
      <h2 className="mt-0" style={{ fontSize: 'var(--cp-fs-section)' }}>使用邀請碼綁定</h2>
      <Alert type="info" showIcon className="mb-3" message="請向這位長者的主要聯絡人索取邀請碼。邀請碼有使用期限與次數限制；綁定既有長者不需要重新建立資料或訪談。" />
      {error && <Alert type="error" showIcon className="mb-3" message={error} role="alert" />}
      <Form layout="vertical" requiredMark={false} onFinish={submit} disabled={busy}>
        <Form.Item name="code" label="邀請碼" rules={[{ required: true, message: '請輸入邀請碼' }]} normalize={(v: string) => (v ?? '').toUpperCase()}><Input size="large" placeholder="XXXX-XXXX-XXXX" maxLength={20} autoComplete="off" /></Form.Item>
        <Form.Item name="relationship" label="您與長者的關係" rules={[{ required: true, whitespace: true, message: '請輸入關係' }, { max: 10 }]}><Input placeholder="例：兒子" style={{ width: 200 }} /></Form.Item>
        <Button type="primary" htmlType="submit" loading={busy}>綁定</Button>
      </Form>
    </div>
  )
}

export default function NewElder() {
  const nav = useNavigate()
  const [sp, setSp] = useSearchParams()
  const mode = sp.get('mode') === 'bind' ? 'bind' : sp.get('mode') === 'create' ? 'create' : null
  return (
    <div className="cp-page">
      <Card title="新增照護對象" extra={<Button type="link" icon={<ArrowLeftOutlined />} onClick={() => (mode ? setSp({}) : nav('/manage/elders'))} style={{ paddingInline: 0 }}>{mode ? '重新選擇' : '返回照護對象管理'}</Button>}>
      <div className="cp-aux mb-3">{mode === 'create' ? '依序填寫基本資料與住家位置，再完成生活習慣訪談。' : mode === 'bind' ? '輸入主要聯絡人提供的邀請碼，加入共同照護。' : '選擇建立新的長者資料，或用邀請碼加入已建立的長者。'}</div>
      {mode === 'create' && <CreateWizard />}
      {mode === 'bind' && <BindElder />}
      {!mode && (
        <div style={{ display: 'grid', gap: 'var(--cp-gap-card)', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))' }}>
          {[{ k: 'create', icon: <UserAddOutlined />, t: '建立新的照護對象', d: '長者尚未在系統中？填寫基本資料、住家位置與生活習慣，您會成為這位長者的主要聯絡人。', primary: true, b: '開始建立' },
            { k: 'bind', icon: <KeyOutlined />, t: '使用邀請碼綁定', d: '家人已經建立長者？向主要聯絡人索取邀請碼，即可加入共同照護，不需重新填寫資料。', primary: false, b: '輸入邀請碼' }].map(o => (
            <Card key={o.k} hoverable onClick={() => setSp({ mode: o.k })} style={{ borderRadius: 'var(--cp-radius)', cursor: 'pointer' }}>
              <div style={{ fontSize: 28, color: '#437c5c' }}>{o.icon}</div>
              <div style={{ fontSize: 'var(--cp-fs-name)', fontWeight: 600, margin: '8px 0 4px' }}>{o.t}</div>
              <p className="text-gray-600 text-sm" style={{ minHeight: 44 }}>{o.d}</p>
              <Button type={o.primary ? 'primary' : 'default'}>{o.b}</Button>
            </Card>))}
        </div>
      )}
      </Card>
    </div>
  )
}
