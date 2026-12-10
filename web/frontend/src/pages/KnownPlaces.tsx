import { useEffect, useState } from 'react'
import { Alert, Button, Card, Input, List, Popconfirm, Tag, message } from 'antd'
import { CircleMarker, MapContainer, TileLayer, Tooltip, useMap, useMapEvents } from 'react-leaflet'
import { api } from '../api'
import { useElder } from '../context/ElderContext'
import { AddressSearch, FlyTo } from '../components/AddressSearch'
import ElderSelector from '../components/ElderSelector'

type Place = { name: string; lat: number; lng: number; note?: string; source?: string }

function Clicker({ onPick }: { onPick: (lat: number, lng: number) => void }) {
  useMapEvents({ click: e => onPick(Math.round(e.latlng.lat * 1e6) / 1e6, Math.round(e.latlng.lng * 1e6) / 1e6) })
  return null
}
function Recenter({ lat, lng }: { lat: number; lng: number }) {
  const map = useMap()
  useEffect(() => { map.invalidateSize(); map.setView([lat, lng], 15, { animate: false }) }, [lat, lng])
  return null
}

export default function KnownPlaces() {
  const { selected } = useElder()
  const [places, setPlaces] = useState<Place[]>([])
  const [saved, setSaved] = useState('[]')
  const [home, setHome] = useState<{ lat: number; lng: number } | null>(null)
  const [pick, setPick] = useState<{ lat: number; lng: number } | null>(null)
  const [fly, setFly] = useState<{ lat: number; lng: number } | null>(null)
  const [name, setName] = useState('')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)

  const load = () => { if (selected) api(`/elders/${selected.id}/known-places`).then(r => { setPlaces(r.places); setSaved(JSON.stringify(r.places)); setHome(r.home) }) }
  useEffect(() => { load(); setPick(null) }, [selected])
  const dirty = JSON.stringify(places) !== saved

  const add = () => {
    if (!pick) return
    const n = name.trim()
    if (!n) return message.warning('請輸入地點名稱')
    if (n.length > 20) return message.warning('名稱最多 20 字')
    if (places.length >= 30) return message.warning('最多 30 個地點')
    setPlaces([...places, { name: n, lat: pick.lat, lng: pick.lng, note: note.trim() || undefined, source: 'family' }])
    setPick(null); setName(''); setNote('')
  }
  const save = async () => {
    if (!selected) return
    setBusy(true)
    try { await api(`/elders/${selected.id}/known-places`, { method: 'PUT', body: { places } }); message.success('已儲存'); load() }
    catch (e: any) { message.error(e.message) } finally { setBusy(false) }
  }

  if (!home) return null
  return (
    <Card title="熟悉地點" extra={<Button type="primary" disabled={!dirty} loading={busy} onClick={save}>儲存變更</Button>}>
      <div className="mb-3"><ElderSelector guard={() => dirty || !!pick} /></div>
      <AddressSearch onPick={h => { setPick({ lat: h.lat, lng: h.lng }); setFly({ lat: h.lat, lng: h.lng }); if (!name) setName(h.label.split(',')[0].slice(0, 20)) }} />
      <div className="flex gap-4 flex-wrap">
        <div style={{ flex: '1 1 420px', height: 420, minWidth: 300 }}>
          <MapContainer center={[home.lat, home.lng]} zoom={15} style={{ height: '100%', width: '100%' }}>
            <TileLayer attribution="&copy; OpenStreetMap" url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" />
            <Recenter lat={home.lat} lng={home.lng} />
            <Clicker onPick={(lat, lng) => setPick({ lat, lng })} />
            <FlyTo target={fly} />
            <CircleMarker center={[home.lat, home.lng]} radius={9} pathOptions={{ color: '#1677ff', fillColor: '#1677ff', fillOpacity: 0.9 }}><Tooltip permanent direction="top">住家</Tooltip></CircleMarker>
            {places.map((p, i) => <CircleMarker key={i} center={[p.lat, p.lng]} radius={7} pathOptions={{ color: '#389e0d', fillColor: '#52c41a', fillOpacity: 0.85 }}><Tooltip>{p.name}</Tooltip></CircleMarker>)}
            {pick && <CircleMarker center={[pick.lat, pick.lng]} radius={8} pathOptions={{ color: '#d46b08', fillColor: '#fa8c16', fillOpacity: 0.9 }}><Tooltip permanent direction="top">新地點</Tooltip></CircleMarker>}
          </MapContainer>
        </div>
        <div style={{ flex: '1 1 280px' }}>
          {pick ? (
            <div className="mb-3 p-3 border rounded">
              <div className="text-xs text-gray-500 mb-2">已選位置：{pick.lat}, {pick.lng}</div>
              <Input className="mb-2" placeholder="地點名稱（必填，最多 20 字）" maxLength={20} value={name} onChange={e => setName(e.target.value)} />
              <Input className="mb-2" placeholder="備註（選填）" maxLength={100} value={note} onChange={e => setNote(e.target.value)} />
              <Button type="primary" onClick={add} className="mr-2">加入</Button><Button onClick={() => setPick(null)}>取消</Button>
            </div>
          ) : <div className="mb-3 text-gray-500 text-sm">點選地圖上的位置以新增地點</div>}
          {dirty && <Tag color="orange" className="mb-2">尚有未儲存的變更</Tag>}
          <List size="small" dataSource={places} locale={{ emptyText: '尚未標註任何地點' }} renderItem={(p, i) => (
            <List.Item actions={[<Popconfirm key="d" title="移除此地點？" okText="移除" cancelText="取消" onConfirm={() => setPlaces(places.filter((_, j) => j !== i))}><Button size="small" danger>移除</Button></Popconfirm>]}>
              <List.Item.Meta title={p.name} description={<>{p.note}<div className="text-xs text-gray-400">{p.lat}, {p.lng}</div></>} />
            </List.Item>)} />
        </div>
      </div>
      <Alert type="info" showIcon className="mt-3" style={{ padding: '6px 12px', fontSize: 13 }} message={<span style={{ fontSize: 13 }}>請在地圖上點選長者常去的地方（如市場、公園、診所、親友家），再輸入名稱後加入，最後按「儲存變更」。目前這些地點僅儲存起來，尚未納入每日異常分析的判斷；納入後才會影響「陌生地點」的計算。</span>} />
    </Card>
  )
}
