import { useEffect } from 'react'
import { Circle, CircleMarker, MapContainer, Polyline, TileLayer, Tooltip, useMap } from 'react-leaflet'

export type LocInfo = {
  available: boolean; state: 'ok' | 'stale' | 'waiting' | 'inactive' | 'unbound' | 'device_disabled'; label: string; detail: string; is_stale: boolean; is_demo_data: boolean; is_real_elder?: boolean
  point: { lat: number; lng: number; accuracy_m: number | null; recorded_at: string } | null
  home: { lat: number; lng: number }; distance_from_home_m?: number; last_recorded_at: string | null
}

function View({ info, nonce }: { info: LocInfo; nonce: number }) {
  const map = useMap()
  const p = info.point
  useEffect(() => {
    map.invalidateSize()
    if (!p) return
    if (nonce > 0) { map.setView([p.lat, p.lng], 16, { animate: false }); return }       // 「重新定位」：置中到長者
    map.fitBounds([[p.lat, p.lng], [info.home.lat, info.home.lng]], { padding: [48, 48], maxZoom: 17, animate: false })
  }, [p?.lat, p?.lng, info.home.lat, info.home.lng, nonce])
  return null
}

/** 長者最後有效定位地圖（沿用既有 react-leaflet＋OpenStreetMap，不使用付費地圖）。沒有定位資料時不畫地圖、不使用預設座標。 */
export default function ElderMap({ info, name, nonce, height = 360 }: { info: LocInfo; name: string; nonce: number; height?: number }) {
  const p = info.point
  if (!p) return null
  const stale = info.is_stale
  const color = stale ? '#8c8c8c' : '#d46b08'
  const acc = p.accuracy_m && p.accuracy_m > 0 ? p.accuracy_m : null
  return (
    <MapContainer center={[p.lat, p.lng]} zoom={16} style={{ height, width: '100%', borderRadius: 10 }} aria-label={`${name}的最後定位地圖`}>
      <TileLayer attribution="&copy; OpenStreetMap" url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" />
      <View info={info} nonce={nonce} />
      {acc && <Circle center={[p.lat, p.lng]} radius={acc} pathOptions={{ color, weight: 1, fillOpacity: 0.12 }} />}
      <Polyline positions={[[info.home.lat, info.home.lng], [p.lat, p.lng]]} pathOptions={{ color: '#5b9bd5', weight: 2, dashArray: '6 6' }} />
      <CircleMarker center={[info.home.lat, info.home.lng]} radius={8} pathOptions={{ color: '#437c5c', fillColor: '#559a73', fillOpacity: 0.9 }}><Tooltip permanent direction="bottom">住家</Tooltip></CircleMarker>
      <CircleMarker center={[p.lat, p.lng]} radius={10} pathOptions={{ color, fillColor: color, fillOpacity: 0.9 }}>
        <Tooltip permanent direction="top">{name}　{p.recorded_at.slice(5, 16).replace('-', '/')}{stale ? '（非即時）' : ''}</Tooltip>
      </CircleMarker>
    </MapContainer>
  )
}
