import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { ConfigProvider } from 'antd'
import zhTW from 'antd/locale/zh_TW'
import 'leaflet/dist/leaflet.css'
import './index.css'
import App from './App'
import { AuthProvider } from './context/AuthContext'
import { ElderProvider } from './context/ElderContext'

const theme = { token: { colorPrimary: '#559a73', colorInfo: '#5b9bd5', borderRadius: 10, fontFamily: '"Noto Sans TC","Microsoft JhengHei",system-ui,sans-serif' } }
ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode><ConfigProvider locale={zhTW} theme={theme}><BrowserRouter basename={import.meta.env.BASE_URL.slice(0, -1) || '/'}><AuthProvider><ElderProvider><App /></ElderProvider></AuthProvider></BrowserRouter></ConfigProvider></React.StrictMode>,
)
