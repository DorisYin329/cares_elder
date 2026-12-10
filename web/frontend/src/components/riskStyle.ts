// 風險等級與通知性質的共用顯示設定（全站共用）。
// 風險顏色：正常＝綠、低風險＝黃、中風險＝橘、高風險＝紅、尚未分析／資料不足＝灰。
// 風險顏色與「長者識別色」（MultiElderMap 的 PALETTE）、「定位狀態色」分開管理，請勿混用。
export const RISK_STYLE: Record<string, { fg: string; bg: string; ok: boolean; tag: string; chart: string }> = {
  正常: { fg: '#3f8f5e', bg: '#eaf6ee', ok: true, tag: 'green', chart: '#52a873' },
  低風險: { fg: '#9a7a0a', bg: '#fcf6dc', ok: false, tag: 'gold', chart: '#d4b106' },
  中風險: { fg: '#c2630f', bg: '#fff0e1', ok: false, tag: 'orange', chart: '#e8832a' },
  高風險: { fg: '#c0392b', bg: '#fdeceb', ok: false, tag: 'red', chart: '#cf4a3c' },
}
export const RISK_NONE = { fg: '#6b7280', bg: '#f1f3f2', ok: false, tag: 'default', chart: '#9aa09b' }   // 尚未分析／資料不足
export const riskStyle = (level?: string) => RISK_STYLE[level ?? ''] ?? RISK_NONE

export const KIND_TAG: Record<string, { text: string; color: string }> = {
  realtime: { text: '即時警示', color: 'volcano' },
  correction: { text: '更正通知', color: 'cyan' },
  followup: { text: '接續即時警示', color: 'volcano' },
}

export const mmdd = (s?: string | null) => (s && s.length >= 10 ? `${s.slice(5, 7)}/${s.slice(8, 10)}` : s ?? '')

/** 通知日期時間：有發送時間且與通知日同一天，顯示「YYYY/MM/DD HH:mm」，否則只顯示日期。 */
export const notifTime = (n: { date: string; sent_at?: string | null }) =>
  n.sent_at && n.sent_at.slice(0, 10) === n.date ? `${n.date.replace(/-/g, '/')} ${n.sent_at.slice(11, 16)}` : n.date.replace(/-/g, '/')
