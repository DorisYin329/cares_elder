import { Button, Modal } from 'antd'
import { TeamOutlined } from '@ant-design/icons'
import { useElder } from '../context/ElderContext'
import { PALETTE } from './MultiElderMap'

/**
 * 全站共用的長者切換（頁面標題下方、主要內容上方）。
 * 依登入家屬實際綁定的長者動態產生；選中＝綠色實心，未選＝白底邊框；每位長者保留識別色。
 * 預設切換全域目前長者（跨頁沿用，且只會是有權限的長者）；傳入 value／onChange 時改為頁面自己的選擇（如首頁「全部長者」）。
 * guard：回傳 true 表示有未儲存內容，切換前會先詢問。
 */
export default function ElderSelector({ value, onChange, withAll, guard }: { value?: string; onChange?: (id: string) => void; withAll?: boolean; guard?: () => boolean }) {
  const { elders, selectedElderId, setSelectedElderId } = useElder()
  if (!elders.length) return null
  const cur = value ?? selectedElderId
  const pick = (id: string) => {
    if (id === cur) return
    const go = () => (onChange ? onChange(id) : setSelectedElderId(id))
    if (guard?.()) Modal.confirm({ title: '尚有未儲存的內容', content: '切換長者會放棄目前尚未儲存的內容，確定要切換嗎？', okText: '放棄並切換', cancelText: '留在這裡', centered: true, onOk: go })
    else go()
  }
  return (
    <div className="flex gap-2" style={{ overflowX: 'auto', paddingBottom: 2, minWidth: 0 }} role="group" aria-label="切換長者">
      {withAll && <Button shape="round" type={cur === 'all' ? 'primary' : 'default'} aria-pressed={cur === 'all'} icon={<TeamOutlined />} onClick={() => pick('all')} style={{ flexShrink: 0 }}>全部長者</Button>}
      {elders.map((e, i) => {
        const on = cur === e.id
        return (
          <Button key={e.id} shape="round" type={on ? 'primary' : 'default'} aria-pressed={on} onClick={() => pick(e.id)} style={{ flexShrink: 0 }}
            icon={<span aria-hidden style={{ display: 'inline-block', width: 10, height: 10, borderRadius: '50%', background: PALETTE[i % PALETTE.length], boxShadow: on ? '0 0 0 2px #fff' : undefined }} />}>{e.name}</Button>
        )
      })}
    </div>
  )
}
