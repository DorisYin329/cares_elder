import { Button, Card, Col, Row } from 'antd'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'

export default function Welcome() {
  const { currentUser } = useAuth()
  const nav = useNavigate()
  return (
    <div style={{ maxWidth: 760, margin: '0 auto' }}>
      <h2 className="mt-2">歡迎加入 CarePath，{currentUser?.name}</h2>
      <p className="text-gray-600">請先新增或綁定您的照護對象，開始建立家庭照護空間。完成前不會顯示任何長者的資料或分析結果。</p>
      <Row gutter={[16, 16]}>
        <Col xs={24} md={12}><Card title="建立新的長者資料" hoverable>
          <p className="text-gray-600">長者尚未在系統中？填寫基本資料並建立，您會成為這位長者的主要聯絡人。</p>
          <Button type="primary" onClick={() => nav('/manage/elders/new?mode=create')}>建立長者資料</Button></Card></Col>
        <Col xs={24} md={12}><Card title="綁定已存在的長者" hoverable>
          <p className="text-gray-600">家人已在系統中建立長者？向主要聯絡人索取邀請碼即可加入共同照護。</p>
          <Button onClick={() => nav('/manage/elders/new?mode=bind')}>輸入邀請碼</Button></Card></Col>
      </Row>
    </div>
  )
}
