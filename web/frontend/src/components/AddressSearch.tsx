import { useEffect, useState } from 'react'
import { Alert, Button, Input, List } from 'antd'
import { useMap } from 'react-leaflet'
import { api } from '../api'

export type GeoHit = { label: string; lat: number; lng: number }

/** 地址／地標搜尋：查到候選位置後由使用者點選確認，之後仍可在地圖上點選微調。只儲存座標，不儲存地址文字。 */
export function AddressSearch({ onPick }: { onPick: (h: GeoHit) => void }) {
  const [q, setQ] = useState('')
  const [busy, setBusy] = useState(false)
  const [hits, setHits] = useState<GeoHit[] | null>(null)
  const [err, setErr] = useState('')
  const search = async () => {
    const t = q.trim()
    if (busy) return
    if (t.length < 3) { setErr('請輸入至少 3 個字的地址或地標'); return }
    setBusy(true); setErr(''); setHits(null)
    try { const r = await api(`/geocode?q=${encodeURIComponent(t)}`); setHits(r.items) }
    catch (e: any) { setErr(e.message) } finally { setBusy(false) }
  }
  return (
    <div className="mb-3">
      <Input.Search placeholder="輸入地址或地標，例如：新北市板橋區文化路一段 188 巷" enterButton="查詢位置" loading={busy} value={q} onChange={e => setQ(e.target.value)} onSearch={search} allowClear />
      <div className="text-xs text-gray-400 mt-1">查詢時，輸入的文字會送到 OpenStreetMap 的地理編碼服務換算座標；系統只儲存座標，不儲存地址。查到的位置不一定精準，請確認後可再於地圖上點選微調。</div>
      {err && <Alert type="warning" showIcon className="mt-2" message={err} role="alert" />}
      {hits && (hits.length === 0
        ? <Alert type="info" showIcon className="mt-2" message="查不到這個地址，請換個寫法（例如加上縣市、區），或直接在地圖上點選位置" />
        : <List size="small" bordered className="mt-2" header="請選擇正確的位置" dataSource={hits} renderItem={h => (
            <List.Item actions={[<Button key="p" size="small" type="primary" onClick={() => { onPick(h); setHits(null) }}>使用這個位置</Button>]}>{h.label}</List.Item>)} />)}
    </div>
  )
}

/** 地圖飛到指定位置（地址查詢選定後呼叫） */
export function FlyTo({ target, zoom = 17 }: { target: { lat: number; lng: number } | null; zoom?: number }) {
  const map = useMap()
  // 只在目標「改變」時移動地圖，之後使用者點地圖微調時不會被拉回
  useEffect(() => { if (target) { map.invalidateSize(); map.setView([target.lat, target.lng], zoom, { animate: false }) } }, [target?.lat, target?.lng])
  return null
}
