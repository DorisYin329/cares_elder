export const MENU = [
  { group: '照護服務', items: [
    { path: '/', label: '照護總覽', icon: 'home' },
    { path: '/location', label: '即時定位', icon: 'env' },
    { path: '/history', label: '歷史軌跡', icon: 'history' },
    { path: '/places', label: '熟悉地點', icon: 'pin' },
    { path: '/reschedule', label: '改期登記', icon: 'cal' },
    { path: '/notifications', label: '異常通知', icon: 'bell' },
    { path: '/analytics', label: '活動分析', icon: 'chart' },
    { path: '/summaries', label: '照護摘要', icon: 'file' },
  ] },
  { group: '帳號管理', items: [
    { path: '/manage/elders', label: '照護對象管理', icon: 'user' },
    { path: '/manage/family', label: '家屬綁定管理', icon: 'team' },
    { path: '/manage/settings', label: '帳號設定', icon: 'set' },
  ] },
]
