import { useCallback, useEffect, useState } from 'react'
import { Alert, Button, Input, Modal, Radio, Table, Tag, message } from 'antd'
import { CopyOutlined } from '@ant-design/icons'
import { api, ApiError } from '../api'
import { fmtDateTime } from '../utils/format'
import { Loading } from './ui'

type Dev = { device_id: string; device_name: string; status: '啟用' | '停用'; created_at: string; last_seen_at: string | null; last_battery: number | null; revoked_at: string | null }
type Payload = { devices: Dev[]; can_manage: boolean; ingest_enabled: boolean; is_real_elder: boolean; ingest_url: string; lan_candidates: string[]; is_local_only: boolean; fresh_minutes: number }
type Created = { credentials: { device_id: string; key: string; device_name: string }; owntracks_config: Record<string, unknown>; ingest_url: string; lan_candidates: string[]; is_local_only: boolean }

/** 複製文字：優先用剪貼簿 API；在非 HTTPS（如區網 IP）環境改用 textarea 備援。 */
async function copyText(t: string) {
  try { await navigator.clipboard.writeText(t); return true } catch { /* 備援 */ }
  const ta = document.createElement('textarea'); ta.value = t; ta.style.position = 'fixed'; ta.style.opacity = '0'
  document.body.appendChild(ta); ta.select()
  let ok = false; try { ok = document.execCommand('copy') } catch { ok = false }
  document.body.removeChild(ta); return ok
}

const Row = ({ k, v }: { k: string; v: React.ReactNode }) => (
  <div className="flex gap-3" style={{ lineHeight: 1.8, fontSize: 'var(--cp-fs-body)' }}>
    <span style={{ width: 110, color: '#8c8c8c', flexShrink: 0 }}>{k}</span><span style={{ minWidth: 0, wordBreak: 'break-all' }}>{v}</span>
  </div>)

/** 照護對象管理 →「定位裝置」分頁：新增／重新綁定／停用 OwnTracks 裝置，並顯示電量與最後定位時間。 */
export default function DevicePanel({ code }: { code: string }) {
  const [p, setP] = useState<Payload | null>(null)
  const [loc, setLoc] = useState<any>(null)
  const [err, setErr] = useState(false)
  const [open, setOpen] = useState<null | 'new' | 'rebind'>(null)
  const [name, setName] = useState('長者手機')
  const [busy, setBusy] = useState(false)
  const [formErr, setFormErr] = useState('')
  const [created, setCreated] = useState<Created | null>(null)
  const [url, setUrl] = useState('')

  const load = useCallback(() => {
    Promise.all([api<Payload>(`/elders/${code}/devices`), api(`/elders/${code}/location/latest`)])
      .then(([d, l]) => { setP(d); setLoc(l); setErr(false) }).catch(() => setErr(true))
  }, [code])
  useEffect(() => { setP(null); load() }, [load])
  useEffect(() => { const t = setInterval(() => { if (!document.hidden) load() }, 45000); return () => clearInterval(t) }, [load])

  const act = p?.devices.find(d => d.status === '啟用')
  const submit = async () => {
    const n = name.trim()
    if (!n || n.length > 30) { setFormErr('裝置名稱需為 1～30 個字'); return }
    setBusy(true); setFormErr('')
    try {
      const r = await api<Created>(`/elders/${code}/devices${open === 'rebind' ? '/rebind' : ''}`, { method: 'POST', body: { device_name: n } })
      setCreated(r); setUrl(r.lan_candidates[0] ?? r.ingest_url); setOpen(null); load()
    } catch (e) { setFormErr(e instanceof ApiError ? e.message : '建立失敗，請稍後再試') }
    setBusy(false)
  }
  const disable = (d: Dev) => Modal.confirm({
    title: '停用此定位裝置？', content: '停用後手機將無法再上傳定位，金鑰立即失效；已收到的定位會保留。', okText: '停用', cancelText: '取消', okButtonProps: { danger: true },
    onOk: async () => { try { await api(`/elders/${code}/devices/${d.device_id}/disable`, { method: 'POST' }); message.success('已停用'); load() } catch (e) { message.error(e instanceof ApiError ? e.message : '停用失敗') } },
  })
  const doCopy = async (t: string, what: string) => { const ok = await copyText(t); if (ok) message.success(`已複製${what}`); else message.error('無法自動複製，請手動選取') }

  if (err) return <Alert type="error" showIcon message="載入失敗，請稍後再試" />
  if (!p) return <Loading height={160} />

  const cfgText = created ? `OwnTracks 連線設定（HTTP 模式）\n連線網址：${url}\n裝置帳號（Username）：${created.credentials.device_id}\n金鑰（Password）：${created.credentials.key}` : ''
  const cfgJson = created ? JSON.stringify({ ...created.owntracks_config, url }, null, 2) : ''
  const lastFix = loc?.last_recorded_at as string | null | undefined
  const stateTag = !p.devices.length ? <Tag style={{ marginInlineEnd: 0 }}>尚未綁定</Tag>
    : act ? <Tag color="green" style={{ marginInlineEnd: 0 }}>啟用中</Tag> : <Tag style={{ marginInlineEnd: 0 }}>已停用</Tag>
  const blocked = !p.ingest_enabled ? '目前為展示模式，不能建立真實定位裝置。' : !p.is_real_elder ? '此長者為模擬資料，不能綁定真實定位裝置。' : ''

  return (
    <div>
      {blocked && <Alert type="info" showIcon className="mb-3" message={blocked} />}
      <div className="flex items-center justify-between gap-2 flex-wrap mb-2">
        <h2 className="cp-sec-title">定位裝置（OwnTracks）</h2>
        {p.can_manage && !blocked && (
          <div className="flex gap-2 flex-wrap">
            {!act && <Button type="primary" onClick={() => { setName('長者手機'); setFormErr(''); setOpen('new') }}>新增定位裝置</Button>}
            {act && <Button onClick={() => { setName(act.device_name); setFormErr(''); setOpen('rebind') }}>重新綁定</Button>}
            {act && <Button danger onClick={() => disable(act)}>停用</Button>}
          </div>)}
      </div>
      {!p.can_manage && <div className="cp-aux mb-2">只有主要聯絡人可以新增、重新綁定或停用定位裝置。</div>}

      <div className="mb-3" style={{ padding: '4px 0' }}>
        <Row k="裝置狀態" v={stateTag} />
        {act && <Row k="裝置名稱" v={act.device_name} />}
        {act && <Row k="裝置電量" v={act.last_battery != null ? `${act.last_battery}%` : '尚未回報'} />}
        {act && <Row k="最後上線時間" v={act.last_seen_at ? fmtDateTime(act.last_seen_at) : '尚未收到'} />}
        <Row k="最後定位時間" v={lastFix ? <>{fmtDateTime(lastFix)}{loc?.is_stale && <span style={{ color: '#8a6a1f' }}>（已逾時，超過 {p.fresh_minutes} 分鐘未更新）</span>}</> : '尚未收到定位'} />
        <Row k="定位狀態" v={loc?.label ?? '—'} />
      </div>
      <div className="cp-aux mb-3">「最後上線時間」是伺服器最近一次收到手機訊息的時間；「最後定位時間」是 GPS 實際定位的時間。手機離線後補傳的舊定位會進入歷史軌跡，不會讓目前定位變成「正常」。</div>

      {p.devices.length > 0 && (
        <Table size="small" rowKey="device_id" pagination={false} scroll={{ x: 'max-content' }} dataSource={p.devices}
          columns={[
            { title: '名稱', dataIndex: 'device_name' },
            { title: '狀態', dataIndex: 'status', render: (s: string) => <Tag color={s === '啟用' ? 'green' : 'default'} style={{ marginInlineEnd: 0 }}>{s}</Tag> },
            { title: '建立時間', dataIndex: 'created_at', render: (s: string) => fmtDateTime(s) },
            { title: '停用時間', dataIndex: 'revoked_at', render: (s: string | null) => (s ? fmtDateTime(s) : '—') },
          ]} />)}

      <Modal open={!!open} title={open === 'rebind' ? '重新綁定定位裝置' : '新增定位裝置'} onCancel={() => setOpen(null)} okText="建立" cancelText="取消" onOk={submit} confirmLoading={busy} destroyOnClose>
        {open === 'rebind' && <Alert type="warning" showIcon className="mb-3" message="舊裝置與舊金鑰會立即失效，需在新手機重新設定 OwnTracks。已收到的定位會保留。" />}
        <div className="mb-1">裝置名稱</div>
        <Input value={name} maxLength={30} onChange={e => setName(e.target.value)} onPressEnter={submit} aria-label="裝置名稱" />
        {formErr && <div style={{ color: '#cf1322', marginTop: 6 }} role="alert">{formErr}</div>}
        <div className="cp-aux mt-2">建立後會產生一組上傳金鑰，<b>只顯示一次</b>。每位長者同時只能有一支啟用中的裝置。</div>
      </Modal>

      <Modal open={!!created} title="OwnTracks 連線設定" onCancel={() => setCreated(null)} width={560} destroyOnClose
        footer={<Button type="primary" onClick={() => setCreated(null)}>我已複製並保存</Button>}>
        {created && <>
          <Alert type="warning" showIcon className="mb-3" message="金鑰只顯示這一次，關閉後無法再查看；遺失時請重新綁定產生新金鑰。" />
          {created.is_local_only && (
            <Alert type="info" showIcon className="mb-3" message="目前是用 localhost 開啟，手機無法連到 localhost"
              description={created.lan_candidates.length ? '請改選下方「同一 Wi-Fi 的電腦位址」。若連不上，請檢查 Windows 防火牆（見 Windows 後端啟動教學）。' : '請查出這台電腦在 Wi-Fi 的 IP，並把網址中的 localhost 換成該 IP（見 Windows 後端啟動教學）。'} />)}
          {created.lan_candidates.length > 0 && (
            <Radio.Group value={url} onChange={e => setUrl(e.target.value)} className="mb-2" style={{ display: 'grid', gap: 4 }}>
              {created.lan_candidates.map(u => <Radio key={u} value={u}>同一 Wi-Fi 的電腦位址：{u}</Radio>)}
              <Radio value={created.ingest_url}>目前網址：{created.ingest_url}</Radio>
            </Radio.Group>)}
          <Row k="連線網址" v={url} />
          <Row k="裝置帳號" v={created.credentials.device_id} />
          <Row k="金鑰" v={<code style={{ userSelect: 'all' }}>{created.credentials.key}</code>} />
          <div className="flex gap-2 flex-wrap mt-3">
            <Button icon={<CopyOutlined />} onClick={() => doCopy(cfgText, '連線設定')}>複製連線設定</Button>
            <Button icon={<CopyOutlined />} onClick={() => doCopy(cfgJson, ' OwnTracks 設定檔（JSON）')}>複製設定檔 JSON</Button>
          </div>
          <div className="cp-aux mt-2">請把資料傳到手機後，在 OwnTracks 選擇 HTTP 模式並填入網址、帳號與金鑰；或匯入設定檔 JSON。詳細步驟見「OwnTracks 手機設定教學」。</div>
        </>}
      </Modal>
    </div>
  )
}
