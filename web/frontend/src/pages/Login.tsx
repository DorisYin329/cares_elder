import { useEffect, useState } from 'react'
import { Alert, Button, Checkbox, Collapse, Form, Input, Spin } from 'antd'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../context/AuthContext'
import AuthShell from './AuthShell'

const REMEMBER = 'carepath_remember_email'   // 只記住 Email，不是登入憑證

export default function Login() {
  const { login, config, demoLogin } = useAuth()
  const nav = useNavigate(); const loc = useLocation()
  const st = (loc.state ?? {}) as { from?: string; registered?: boolean; email?: string }
  const saved = (() => { try { return localStorage.getItem(REMEMBER) ?? '' } catch { return '' } })()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [members, setMembers] = useState<{ member_id: string; name: string }[] | null>(null)

  useEffect(() => { if (config?.demo_quick_login) api('/auth/members').then(r => setMembers(r.members)).catch(() => setMembers([])) }, [config])

  const onFinish = async (v: { email: string; password: string; remember: boolean }) => {
    if (busy) return
    setBusy(true); setError('')
    try {
      await login(v.email.trim(), v.password)
      try { v.remember ? localStorage.setItem(REMEMBER, v.email.trim()) : localStorage.removeItem(REMEMBER) } catch { /* ignore */ }
      nav(st.from && st.from !== '/login' ? st.from : '/', { replace: true })
    } catch (e: any) { setError(e.message || '登入失敗，請稍後再試') } finally { setBusy(false) }
  }
  const quick = async (id: string) => { setBusy(true); setError(''); try { await demoLogin(id); nav('/', { replace: true }) } catch (e: any) { setError(e.message) } finally { setBusy(false) } }

  return (
    <AuthShell title="登入" subtitle="歡迎回來，請登入您的家屬帳號" footer={config?.registration_enabled ? <>尚未有帳號？<Link to="/register">立即註冊</Link></> : config ? <>目前暫停開放註冊，如需帳號請聯絡管理員</> : null}>
      {st.registered && <Alert type="success" showIcon className="mb-4" message="註冊成功，請使用剛才的電子郵件與密碼登入" />}
      {error && <Alert type="error" showIcon className="mb-4" message={error} role="alert" />}
      <Form layout="vertical" requiredMark={false} onFinish={onFinish} initialValues={{ email: st.email ?? saved, remember: !!saved }} disabled={busy}>
        <Form.Item name="email" label="電子郵件" rules={[{ required: true, message: '請輸入電子郵件' }, { type: 'email', message: '電子郵件格式不正確' }]}>
          <Input size="large" autoComplete="username" inputMode="email" autoFocus />
        </Form.Item>
        <Form.Item name="password" label="密碼" rules={[{ required: true, message: '請輸入密碼' }]}>
          <Input.Password size="large" autoComplete="current-password" />
        </Form.Item>
        <div className="flex justify-between items-center mb-4">
          <Form.Item name="remember" valuePropName="checked" noStyle><Checkbox>記住登入帳號</Checkbox></Form.Item>
          <Link to="/forgot-password">忘記密碼？</Link>
        </div>
        <Button type="primary" htmlType="submit" size="large" block loading={busy}>登入</Button>
      </Form>
      {config?.demo_quick_login && (
        <Collapse ghost className="mt-4" items={[{ key: 'demo', label: <span className="text-orange-600">開發展示模式（僅供開發測試，資料為模擬資料）</span>, children:
          members === null ? <Spin /> : <div className="flex flex-col gap-2">{members.map(m => <Button key={m.member_id} onClick={() => quick(m.member_id)} disabled={busy}>以「{m.name}」身分進入</Button>)}</div> }]} />
      )}
    </AuthShell>
  )
}
