// 異常通知「展開後」的詳細內容整理：只把通知原文拆成段落顯示（異常原因、平常／實際比較、即時警示與每日分析的關聯）。
// 不推測、不新增原因；認不得的格式就只顯示完整原文。原始通知文字不會被修改或刪除。

export type Reason = { title: string; usual?: string; actual?: string }
export type Detail = { relation: string | null; reasons: Reason[]; notes: string[] }

/** 取出最外層全形括號（含巢狀）內容，回傳 [去掉括號後的文字, 括號內容們] */
function takeParens(s: string): [string, string[]] {
  let depth = 0, cur = '', out = '', groups: string[] = []
  for (const ch of s) {
    if (ch === '（') { if (depth === 0) cur = ''; else cur += ch; depth++; continue }
    if (ch === '）' && depth > 0) { depth--; if (depth === 0) groups.push(cur); else cur += ch; continue }
    if (depth > 0) cur += ch; else out += ch
  }
  return [out.trim(), groups]
}

function splitTop(s: string, sep: string): string[] {
  const parts: string[] = []; let depth = 0, cur = ''
  for (const ch of s) {
    if (ch === '（') depth++
    if (ch === '）' && depth) depth--
    if (ch === sep && depth === 0) { parts.push(cur); cur = '' } else cur += ch
  }
  parts.push(cur)
  return parts.map(x => x.trim()).filter(Boolean)
}

const CMP_OLD = /平常(?:大約|約)?\s*(.+?)[，,]\s*這次(?:是)?\s*(.+)$/
const CMP_NEW = /平常(?:大約|約)?\s*(.+?)[，,]\s*今天(?:是)?\s*(.+)$/

function toReason(seg: string, parens: string[]): Reason {
  let title = seg, usual: string | undefined, actual: string | undefined
  const m = seg.match(CMP_OLD)
  if (m) { usual = m[1]; actual = m[2]; title = seg.slice(0, seg.indexOf('平常')).replace(/[：:，,\s]+$/, '') }
  for (const p of parens) { const n = p.match(CMP_NEW) ?? p.match(CMP_OLD); if (n && !usual) { usual = n[1]; actual = n[2] } }
  return { title: title || seg, usual, actual }
}

export function parseDetail(message: string | null | undefined, kind: string): Detail {
  const text = (message ?? '').trim()
  const d: Detail = { relation: null, reasons: [], notes: [] }
  if (!text) return d

  // 更正通知：（後續更新：…）／（更正：…）整段就是關聯說明
  if (kind === 'correction' || /^（(後續更新|更正)：/.test(text)) {
    const m = text.match(/^（(?:後續更新|更正)：(.+)）$/s)
    d.relation = (m ? m[1] : text).trim(); return d
  }

  let body = text
  // 接續即時警示的每日分析：（接續HH:MM的即時通知：…）；舊格式含「——以下是當天完整資料分析後的結果」
  const pre = body.match(/^（接續(\d{1,2}:\d{2})的即時通知：(.*?)(?:——以下是當天完整資料分析後的結果)?）/s)
  if (pre) { d.relation = `這份每日分析接續 ${pre[1]} 的即時警示：${pre[2].trim()}。以下是當天完整資料分析後的結果。`; body = body.slice(pre[0].length).trim() }

  // 即時警示：即時通知：HH:MM ⚠️ …
  if (kind === 'realtime' || body.startsWith('即時通知')) {
    const t = body.replace(/^即時通知[：:]\s*/, '').replace(/^\d{1,2}:\d{2}\s*/, '').replace(/⚠️\s*/, '')
    const [main, ps] = takeParens(t)
    if (main) d.reasons.push({ title: main.replace(/[：:]\s*$/, '') })
    ps.forEach(p => d.notes.push(p)); return d
  }

  body = body.replace(/^\S+\s+\d{4}-\d{2}-\d{2}[：:]\s*/, '')   // 去掉「E003 2026-10-29：」

  // 新格式：「高風險。短句；短句（平常約…，今天…）。已連續3天出現異常。」
  if (/^(低風險|中風險|高風險|正常)。/.test(body)) {
    const sents = body.split('。').map(x => x.trim()).filter(Boolean)
    const main = sents[1] ?? ''
    for (const seg of splitTop(main, '；')) { const [t, ps] = takeParens(seg); d.reasons.push(toReason(t, ps)) }
    sents.slice(2).forEach(x => d.notes.push(x))
    return d
  }

  // 舊格式：「偵測到異常（高風險）— 原因；原因（補充）」
  const idx = body.indexOf('—')
  if (idx >= 0) {
    const [reasonsStr, tailParens] = takeParens(body.slice(idx + 1).trim())
    // 括號內的補充（登記改期、降級說明…）整段保留為補充說明
    for (const seg of splitTop(body.slice(idx + 1).trim(), '；')) {
      const [t, ps] = takeParens(seg)
      d.reasons.push(toReason(t, ps.filter(p => CMP_NEW.test(p) || CMP_OLD.test(p))))
      ps.filter(p => !(CMP_NEW.test(p) || CMP_OLD.test(p))).forEach(p => d.notes.push(p))
    }
    void reasonsStr; void tailParens
    return d
  }
  if (body.includes('整體行為模式與平常不同')) d.reasons.push({ title: '整體行為模式與平常不同' })
  return d
}
