import { Alert, Button, Form, Input } from 'antd'
import { Link } from 'react-router-dom'
import AuthShell from './AuthShell'

export default function ForgotPassword() {
  return (
    <AuthShell title="忘記密碼" footer={<Link to="/login">返回登入</Link>}>
      <Alert type="warning" showIcon className="mb-4" message="此功能尚未啟用" description="目前尚未串接 Email 發送服務，無法寄送重設密碼信件。若無法登入，請聯絡系統管理人員協助。" />
      <Form layout="vertical" disabled>
        <Form.Item label="電子郵件"><Input size="large" placeholder="尚未啟用" /></Form.Item>
        <Button type="primary" size="large" block disabled>寄送重設連結</Button>
      </Form>
    </AuthShell>
  )
}
