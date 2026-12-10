export default function Logo({ size = 36 }: { size?: number }) {
  return (
    <span className="inline-flex items-center gap-2">
      <svg width={size} height={size} viewBox="0 0 40 40" role="img" aria-label="CarePath">
        <rect width="40" height="40" rx="11" fill="#e8f3ec" />
        <path d="M20 31s-9-5.6-9-12a5.2 5.2 0 0 1 9-3.2A5.2 5.2 0 0 1 29 19c0 6.4-9 12-9 12z" fill="#559a73" />
        <path d="M9 33c6-3 9 0 13-2s7-3 10-1" stroke="#5b9bd5" strokeWidth="2.2" strokeLinecap="round" fill="none" />
      </svg>
      <span className="font-semibold text-brand-700" style={{ fontSize: size * 0.55 }}>CarePath <span className="text-gray-500 font-normal" style={{ fontSize: size * 0.36 }}>智慧照護平台</span></span>
    </span>
  )
}
