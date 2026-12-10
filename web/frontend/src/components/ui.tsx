import { Spin, Tag } from 'antd'
import { riskStyle } from './riskStyle'

/** 全站頁面外層：所有頁面相同的起始位置、左右內距（由 Layout 的 Content 提供）與區塊間距。 */
export const PageShell = ({ children }: { children: React.ReactNode }) => <div className="cp-page">{children}</div>

/** 全站載入中樣式。 */
export const Loading = ({ height = 160 }: { height?: number | string }) => <div className="flex justify-center items-center" style={{ height }}><Spin /></div>

/** 風險等級標籤：正常綠、低風險黃、中風險橘、高風險紅、尚未分析灰。 */
export const RiskTag = ({ level, children }: { level?: string; children?: React.ReactNode }) => <Tag color={riskStyle(level).tag} style={{ marginInlineEnd: 0 }}>{children ?? level ?? '尚未分析'}</Tag>
