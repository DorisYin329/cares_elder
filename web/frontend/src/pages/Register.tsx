import { useState } from 'react'
import { Alert, Button, Checkbox, Form, Input, Modal } from 'antd'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import AuthShell from './AuthShell'

export default function Register() {
  const { register, config } = useAuth()
  const nav = useNavigate()
  const [form] = Form.useForm()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [policy, setPolicy] = useState(false)

  const onFinish = async (v: any) => {
    if (busy) return                      // 防止重複送出
    setBusy(true); setError('')
    try {
      await register({ name: v.name.trim(), email: v.email.trim(), phone: v.phone?.trim() || undefined, password: v.password, confirm_password: v.confirm_password, agree_terms: !!v.agree })
      nav('/login', { replace: true, state: { registered: true, email: v.email.trim() } })
    } catch (e: any) {
      if (e.field && ['name', 'email', 'phone', 'password', 'confirm_password'].includes(e.field)) form.setFields([{ name: e.field, errors: [e.message] }])
      else setError(e.message || '註冊失敗，請稍後再試')
    } finally { setBusy(false) }
  }

  if (config && !config.registration_enabled) return (
    <AuthShell title="建立家屬帳號" subtitle="註冊後可新增或綁定您要照護的長者" footer={<Link to="/login">返回登入</Link>}>
      <Alert type="info" showIcon message="目前暫停開放註冊" description="如需帳號，請聯絡管理員。" />
    </AuthShell>
  )

  return (
    <AuthShell title="建立家屬帳號" subtitle="註冊後可新增或綁定您要照護的長者" footer={<>已經有帳號？<Link to="/login">返回登入</Link></>}>
      {error && <Alert type="error" showIcon className="mb-4" message={error} role="alert" />}
      <Form form={form} layout="vertical" requiredMark={false} onFinish={onFinish} disabled={busy}>
        <Form.Item name="name" label="姓名" rules={[{ required: true, whitespace: true, message: '請輸入姓名' }, { max: 30, message: '姓名最多 30 字' }]}><Input size="large" autoComplete="name" /></Form.Item>
        <Form.Item name="email" label="電子郵件（登入帳號）" rules={[{ required: true, message: '請輸入電子郵件' }, { type: 'email', message: '電子郵件格式不正確' }]}><Input size="large" autoComplete="username" inputMode="email" /></Form.Item>
        <Form.Item name="phone" label="手機號碼（選填）" rules={[{ pattern: /^[0-9+\-() ]{6,20}$/, message: '電話格式不正確' }]}><Input size="large" autoComplete="tel" inputMode="tel" /></Form.Item>
        <Form.Item name="password" label="密碼" extra="至少 8 個字元，可使用較長的密碼或密碼管理工具產生的密碼" rules={[{ required: true, message: '請輸入密碼' }, { min: 8, message: '密碼至少需要 8 個字元' }, { max: 128, message: '密碼最多 128 個字元' }]}><Input.Password size="large" autoComplete="new-password" /></Form.Item>
        <Form.Item name="confirm_password" label="確認密碼" dependencies={['password']} rules={[{ required: true, message: '請再次輸入密碼' }, ({ getFieldValue }) => ({ validator: (_, v) => !v || getFieldValue('password') === v ? Promise.resolve() : Promise.reject(new Error('兩次輸入的密碼不一致')) })]}><Input.Password size="large" autoComplete="new-password" /></Form.Item>
        <Form.Item name="agree" valuePropName="checked" rules={[{ validator: (_, v) => v ? Promise.resolve() : Promise.reject(new Error('請勾選同意')) }]}>
          <Checkbox>我已閱讀並同意<a onClick={e => { e.preventDefault(); setPolicy(true) }} href="#policy">服務條款及隱私權政策</a>（開發中版本）</Checkbox>
        </Form.Item>
        <Button type="primary" htmlType="submit" size="large" block loading={busy}>註冊</Button>
      </Form>
      <Modal open={policy} onCancel={() => setPolicy(false)} footer={<Button onClick={() => setPolicy(false)}>我知道了</Button>} title="服務條款及隱私權政策">
        <Alert type="warning" showIcon message="開發中" description="本平台目前為開發版本，服務條款與隱私權政策尚在擬定中，尚未正式發布。正式上線前將提供完整內容並重新徵求您的同意。" />
        <p className="mt-3 text-gray-600">目前系統處理的長者資料（含位置與日常活動）皆為模擬資料，請勿輸入真實的長者個人資料。</p>
      </Modal>
    </AuthShell>
  )
}
