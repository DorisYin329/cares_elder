import { ReactNode } from 'react'
import Logo from '../components/Logo'

export default function AuthShell({ title, subtitle, children, footer }: { title: string; subtitle?: string; children: ReactNode; footer?: ReactNode }) {
  return (
    <div className="min-h-screen flex items-center justify-center p-4 bg-gradient-to-br from-brand-50 via-white to-sky-50">
      <main className="w-full" style={{ maxWidth: 440 }}>
        <div className="text-center mb-5"><Logo size={44} /></div>
        <div className="bg-white rounded-2xl shadow-sm border border-brand-100 p-6 sm:p-8" style={{ borderColor: '#e3ede7' }}>
          <h1 className="text-xl font-semibold m-0 mb-1">{title}</h1>
          {subtitle && <p className="text-gray-500 mt-0 mb-4">{subtitle}</p>}
          {children}
        </div>
        {footer && <div className="text-center mt-4 text-gray-600">{footer}</div>}
      </main>
    </div>
  )
}
