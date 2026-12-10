import { useEffect, useState } from 'react'
import { Alert, Button, Card, Form, Input, Popconfirm, Radio, Table, Tag, message } from 'antd'
import { useNavigate } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../context/AuthContext'
import { useElder } from '../context/ElderContext'

export default function Settings() {
  const { fetchCurrentUser, logout } = useAuth()
  const { refresh } = useElder()
  const nav = useNavigate()
  const [d, setD] = useState<any>(null)
  const [busy, setBusy] = useState('')
  const [profileForm] = Form.useForm(); const [pwForm] = Form.useForm()
  const load = () => api('/settings/me').then(r => { setD(r); profileForm.setFieldsValue({ name: r.member.name, email: r.member.email ?? '', phone: r.member.phone ?? '', current_password: '' }) })
  useEffect(() => { load() }, [])

  const run = async (key: string, fn: () => Promise<any>, ok: string, fieldForm?: any) => {
    if (busy) return
    setBusy(key)
    try { await fn(); message.success(ok); await load(); await fetchCurrentUser() }
    catch (e: any) { if (e.field && fieldForm) fieldForm.setFields([{ name: e.field, errors: [e.message] }]); else message.error(e.message) }
    finally { setBusy('') }
  }
  if (!d) return null
  const m = d.member
  const emailChanged = (v: any) => (v ?? '').trim().toLowerCase() !== (m.email ?? '').toLowerCase()

  const unbind = async (id: string) => {
    try { const r = await api(`/elders/${id}/family/me`, { method: 'DELETE' }); message.success(r.primary_transferred ? '已解除綁定，主要聯絡人已轉給其他家屬' : '已解除綁定'); await load(); await refresh() }
    catch (e: any) { message.error(e.message) }
  }

  return (
    <div className="cp-page">
      <Card title="個人資料">
        <Form form={profileForm} layout="vertical" requiredMark={false} disabled={!!busy} style={{ maxWidth: 480 }}
          onFinish={v => run('profile', () => api('/settings/me', { method: 'PUT', body: { name: v.name, phone: v.phone ?? '', ...(emailChanged(v.email) ? { email: v.email, current_password: v.current_password } : {}) } }), '已儲存', profileForm)}>
          <Form.Item name="name" label="姓名" rules={[{ required: true, whitespace: true, message: '請輸入姓名' }, { max: 30 }]}><Input /></Form.Item>
          <Form.Item name="email" label={<>登入電子郵件 {m.email_verified ? <Tag color="green">已驗證</Tag> : <Tag>未驗證</Tag>}</>} rules={[{ required: true, message: '請輸入電子郵件' }, { type: 'email', message: '電子郵件格式不正確' }]}><Input autoComplete="username" /></Form.Item>
          <Form.Item noStyle shouldUpdate={(a, b) => a.email !== b.email}>{({ getFieldValue }) => emailChanged(getFieldValue('email')) && (
            <Form.Item name="current_password" label="目前密碼（修改登入電子郵件需確認）" rules={[{ required: true, message: '請輸入目前密碼' }]} extra="目前尚未串接 Email 發送服務，修改後信箱會顯示為「未驗證」。"><Input.Password autoComplete="current-password" /></Form.Item>)}</Form.Item>
          <Form.Item name="phone" label="聯絡電話" rules={[{ pattern: /^[0-9+\-() ]{6,20}$/, message: '電話格式不正確' }]}><Input autoComplete="tel" /></Form.Item>
          <Button type="primary" htmlType="submit" loading={busy === 'profile'}>儲存</Button>
        </Form>
      </Card>

      <Card title="修改密碼">
        <Form form={pwForm} layout="vertical" requiredMark={false} disabled={!!busy} style={{ maxWidth: 480 }}
          onFinish={v => run('pw', async () => { await api('/auth/change-password', { method: 'POST', body: v }); pwForm.resetFields() }, '密碼已更新，其他裝置已登出', pwForm)}>
          <Form.Item name="current_password" label="目前密碼" rules={[{ required: true, message: '請輸入目前密碼' }]}><Input.Password autoComplete="current-password" /></Form.Item>
          <Form.Item name="new_password" label="新密碼" extra="至少 8 個字元" rules={[{ required: true, message: '請輸入新密碼' }, { min: 8, message: '密碼至少需要 8 個字元' }, { max: 128 }]}><Input.Password autoComplete="new-password" /></Form.Item>
          <Form.Item name="confirm_password" label="確認新密碼" dependencies={['new_password']} rules={[{ required: true, message: '請再次輸入' }, ({ getFieldValue }) => ({ validator: (_, v) => !v || getFieldValue('new_password') === v ? Promise.resolve() : Promise.reject(new Error('兩次輸入的密碼不一致')) })]}><Input.Password autoComplete="new-password" /></Form.Item>
          <Button type="primary" htmlType="submit" loading={busy === 'pw'}>更新密碼</Button>
        </Form>
      </Card>

      <Card title="通知方式">
        <Alert type="info" showIcon className="mb-3" message="通知發送目前為模擬（尚未接簡訊、Email 或 App 推播），此處選擇會記錄為您的偏好。" />
        <Radio.Group value={m.notify_channel} optionType="button" options={['App 推播', '簡訊', 'Email']} onChange={e => run('ch', () => api('/settings/me', { method: 'PUT', body: { notify_channel: e.target.value } }), '已更新通知方式')} />
        <div className="text-xs text-gray-400 mt-1">選擇簡訊需先留存電話，選擇 Email 需先有電子郵件。</div>
      </Card>

      <Card title="我的照護對象" extra={<Button onClick={() => nav('/manage/elders/new')}>新增／綁定</Button>}>
        <Table rowKey="id" dataSource={d.elders} pagination={false} size="small" locale={{ emptyText: '尚未綁定任何長者' }} scroll={{ x: 'max-content' }} columns={[
          { title: '稱呼', dataIndex: 'name' }, { title: '關係', dataIndex: 'relationship' }, { title: '通知偏好', dataIndex: 'notify_level' },
          { title: '', key: 'op', render: (_: any, r: any) => <Popconfirm title="確定解除綁定？" description="只會移除您對此長者的存取權，長者的資料與紀錄不會被刪除。" okText="解除綁定" cancelText="取消" onConfirm={() => unbind(r.id)}><Button size="small" danger>解除綁定</Button></Popconfirm> },
        ]} />
        <div className="text-xs text-gray-400 mt-2">通知偏好可在「家屬綁定管理」調整。若您是唯一的照護者，將無法解除綁定。</div>
      </Card>

      <Card title="登出"><Button onClick={async () => { await logout(); nav('/login', { replace: true }) }}>登出</Button></Card>
    </div>
  )
}
