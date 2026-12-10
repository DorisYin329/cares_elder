// 全站日期／時間顯示格式：日期 YYYY/MM/DD、時間 HH:mm、完整 YYYY/MM/DD HH:mm（台灣時區）。不直接顯示 ISO 8601 字串。
const TZ = 'Asia/Taipei'
const HAS_TZ = /(Z|[+-]\d{2}:?\d{2})$/
const fmt = new Intl.DateTimeFormat('en-GB', { timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })

type P = { date: string; time: string }
function parse(s?: string | null): P | null {
  if (!s) return null
  const m = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}))?/.exec(s)
  if (!m) return null
  if (m[4] != null && HAS_TZ.test(s)) {     // 帶時區的時間：轉成台灣時間再顯示
    const d = new Date(s)
    if (!isNaN(d.getTime())) {
      const o: Record<string, string> = {}; fmt.formatToParts(d).forEach(p => { o[p.type] = p.value })
      return { date: `${o.year}/${o.month}/${o.day}`, time: `${o.hour}:${o.minute}` }
    }
  }
  return { date: `${m[1]}/${m[2]}/${m[3]}`, time: m[4] != null ? `${m[4]}:${m[5]}` : '' }   // 沒有時區的字串視為台灣時間
}
export const fmtDate = (s?: string | null) => parse(s)?.date ?? (s ?? '')
export const fmtTime = (s?: string | null) => parse(s)?.time ?? ''
export const fmtDateTime = (s?: string | null) => { const p = parse(s); return p ? (p.time ? `${p.date} ${p.time}` : p.date) : (s ?? '') }
