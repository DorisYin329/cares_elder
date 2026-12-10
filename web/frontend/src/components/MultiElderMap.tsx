import { useEffect, useMemo } from 'react'
import L from 'leaflet'
import { MapContainer, Marker, Popup, TileLayer, useMap } from 'react-leaflet'
import type { LocInfo } from './ElderMap'
import { fmtDateTime } from '../utils/format'

export type MapElder = { id: string; name: string; color: string; loc: LocInfo | null }

export const PALETTE = ['#e0752d', '#3b82c4', '#8e5ea2', '#2e9e83', '#c9577a', '#7a8b2d']

const fmtTime = (s: string) => fmtDateTime(s)

function pinIcon(name: string, color: string, stale: boolean, active: boolean) {
  const root = document.createElement('div')
  root.className = `cp-pin${active ? ' cp-active' : ''}${stale ? ' cp-stale' : ''}`
  root.style.setProperty('--c', color)
  const label = document.createElement('span'); label.className = 'cp-label'; label.textContent = name + (stale ? '（非即時）' : '')   // textContent：不會把姓名當 HTML 解析
  const dot = document.createElement('span'); dot.className = 'cp-dot'
  root.append(label, dot)
  return L.divIcon({ html: root, className: 'cp-pin-wrap', iconSize: [0, 0], iconAnchor: [0, 0] })
}

/** 依「全部／指定長者」自動調整地圖範圍；沒有定位的長者不會出現在地圖上（不產生假座標）。 */
function Controller({ pts, focus, nonce }: { pts: { id: string; lat: number; lng: number }[]; focus: string; nonce: number }) {
  const map = useMap()
  const key = pts.map(p => `${p.id}:${p.lat},${p.lng}`).join('|')
  useEffect(() => {
    map.invalidateSize()
    if (focus === 'all') {
      if (pts.length === 1) map.setView([pts[0].lat, pts[0].lng], 16, { animate: false })
      else if (pts.length > 1) map.fitBounds(L.latLngBounds(pts.map(p => [p.lat, p.lng] as [number, number])), { padding: [64, 64], maxZoom: 16, animate: false })
      return
    }
    const p = pts.find(x => x.id === focus)
    if (p) map.flyTo([p.lat, p.lng], 16, { duration: 0.6 })
  }, [focus, nonce, key])   // eslint-disable-line react-hooks/exhaustive-deps
  return null
}

export default function MultiElderMap({ items, focus, nonce, height }: { items: MapElder[]; focus: string; nonce: number; height: number | string }) {
  const shown = items.filter(e => e.loc?.point)
  const pts = useMemo(() => shown.map(e => ({ id: e.id, lat: e.loc!.point!.lat, lng: e.loc!.point!.lng })), [shown.map(e => e.id + e.loc!.point!.lat + e.loc!.point!.lng).join('|')])   // eslint-disable-line react-hooks/exhaustive-deps
  if (!shown.length) return null
  const first = shown[0].loc!.point!
  return (
    <MapContainer center={[first.lat, first.lng]} zoom={15} style={{ height, width: '100%', borderRadius: 10 }} aria-label="長者即時定位地圖">
      <TileLayer attribution="&copy; OpenStreetMap" url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" />
      <Controller pts={pts} focus={focus} nonce={nonce} />
      {shown.map(e => {
        const p = e.loc!.point!, stale = e.loc!.is_stale, active = focus === e.id
        return (
          <Marker key={`${e.id}-${active}-${stale}`} position={[p.lat, p.lng]} icon={pinIcon(e.name, e.color, stale, active)} zIndexOffset={active ? 1000 : 0}>
            <Popup>
              <div style={{ minWidth: 150, lineHeight: 1.6 }}>
                <b>{e.name}</b>
                <div>最後定位：{fmtTime(p.recorded_at)}</div>
                <div>定位狀態：{stale ? '定位資料逾時' : e.loc!.label}</div>
                {stale && <div style={{ color: '#b94a4a' }}>這是最後已知位置，並非目前即時位置。</div>}
              </div>
            </Popup>
          </Marker>
        )
      })}
    </MapContainer>
  )
}
