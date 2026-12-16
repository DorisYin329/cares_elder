import { useEffect, useState } from 'react'
import { Alert, Button, Card, Descriptions, Empty, Grid, Input, InputNumber, Select, Modal, Result, Spin, Tabs, Tag, message } from 'antd'
import { ArrowLeftOutlined, EditOutlined } from '@ant-design/icons'
import { CircleMarker, MapContainer, TileLayer, Tooltip, useMapEvents} from 'react-leaflet'
import { AddressSearch, FlyTo } from '../components/AddressSearch'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { useElder } from '../context/ElderContext'
import InterviewPanel from '../components/InterviewPanel'
import DevicePanel from '../components/DevicePanel'

function HomePicker({
  onPick
}: {
  onPick: (lat: number, lng: number) => void
}) {
  useMapEvents({
    click: e => onPick(
      Math.round(e.latlng.lat * 1e5) / 1e5,
      Math.round(e.latlng.lng * 1e5) / 1e5
    )
  })

  return null
}

type Row = { id: string; name: string; age: number; gender: string; status: string; relationship: string; is_primary: boolean; family_count: number; intake_completed: boolean }

/** 長者個人管理頁：直接依網址上的長者 ID 取得資料（後端逐一確認家屬權限），不依賴 Header 的長者選擇。 */
export default function ElderProfile() {
  const { id = '' } = useParams()
  const nav = useNavigate()
  const [sp, setSp] = useSearchParams()
  const mobile = !Grid.useBreakpoint().md
  const { refresh } = useElder()
  const [unbinding, setUnbinding] = useState(false)
  const tab = ['basic', 'interview', 'device'].includes(sp.get('tab') ?? '') ? sp.get('tab')! : 'basic'
  const [row, setRow] = useState<Row | null | undefined>(undefined)     // undefined = 載入中、null = 找不到／無權限
  const [family, setFamily] = useState<any[] | null>(null)
  const [home, setHome] = useState<{ lat: number; lng: number } | null>(null)
  // 住家位置編輯
  const [editingHome, setEditingHome] = useState(false)
  const [savingHome, setSavingHome] = useState(false)

  const [editHome, setEditHome] = useState<{
    lat: number
    lng: number
  } | null>(null)

  const [homeFly, setHomeFly] = useState<{
    lat: number
    lng: number
  } | null>(null)


  // 長者基本資料編輯
  const [editingProfile, setEditingProfile] = useState(false)
  const [savingProfile, setSavingProfile] = useState(false)
  const [editName, setEditName] = useState('')
  const [editAge, setEditAge] = useState<number | null>(null)
  const [editGender, setEditGender] = useState('')

  const [busyCare, setBusyCare] = useState(false)
  const [delOpen, setDelOpen] = useState(false)
  const [delName, setDelName] = useState('')
  const [delErr, setDelErr] = useState('')
  const load = (keep = false) => {
    if (!keep) { setRow(undefined); setFamily(null); setHome(null) }
    return api('/manage/elders').then(r => {
      const x = (r.elders as Row[]).find(e => e.id === id) ?? null
      setRow(x)
      if (!x) return
      api(`/elders/${id}/family`).then(f => setFamily(f.items)).catch(() => setFamily([]))
      api(`/elders/${id}/location/latest`).then(l => setHome(l.home ?? null)).catch(() => setHome(null))
    }).catch(() => setRow(null))
  }
  useEffect(() => {
    setEditingProfile(false)
    setEditingHome(false)
    setEditHome(null)
    setHomeFly(null)
    load()
  }, [id]) // eslint-disable-line react-hooks/exhaustive-deps

  // 開始編輯長者基本資料
  const startEditProfile = () => {
    if (!row || !row.is_primary || row.status !== '使用中') return

    setEditName(row.name)
    setEditAge(row.age)
    setEditGender(row.gender)
    setEditingProfile(true)
  }

  // 取消編輯
  const cancelEditProfile = () => {
    setEditingProfile(false)
  }

  // 儲存長者基本資料
  const saveProfile = async () => {
    if (!row || !row.is_primary || savingProfile) return

    const name = editName.trim()

    if (!name || name.length > 20) {
      message.warning('請輸入長者稱呼（最多 20 字）')
      return
    }

    if (
      editAge === null ||
      !Number.isInteger(editAge) ||
      editAge < 40 ||
      editAge > 120
    ) {
      message.warning('年齡需介於 40～120 歲')
      return
    }

    if (!['男', '女'].includes(editGender)) {
      message.warning('請選擇性別')
      return
    }

    setSavingProfile(true)

    try {
      await api(`/elders/${id}/profile`, {
        method: 'PATCH',
        body: {
          display_name: name,
          age: editAge,
          gender: editGender,
        },
      })

      setRow(prev => prev ? {
        ...prev,
        name,
        age: editAge,
        gender: editGender,
      } : prev)

      setEditingProfile(false)
      message.success('長者基本資料已更新')

      await refresh()
      await load(true)

    } catch (e: any) {
      message.error(e.message || '更新失敗，請稍後再試')
    } finally {
      setSavingProfile(false)
    }
  }

  // 開始更改住家
  const startEditHome = () => {
    if (!row || !row.is_primary || row.status !== '使用中') return

    setEditHome(home ? { ...home } : null)
    setHomeFly(null)
    setEditingHome(true)
  }

  // 取消更改
  const cancelEditHome = () => {
    setEditingHome(false)
    setEditHome(null)
    setHomeFly(null)
  }

  // 儲存新的住家位置
  const saveHome = async () => {
    if (
      !row ||
      !row.is_primary ||
      row.status !== '使用中' ||
      savingHome
    ) return

    if (!editHome) {
      message.warning('請選擇新的住家位置')
      return
    }

    setSavingHome(true)

    try {
      const r = await api(`/elders/${id}/home`, {
        method: 'PATCH',
        body: {
          home_lat: editHome.lat,
          home_lng: editHome.lng,
        },
      })

      setHome(r.home)
      setEditingHome(false)
      setEditHome(null)
      setHomeFly(null)

      message.success('住家位置已更新')

    } catch (e: any) {
      message.error(e.message || '更新住家位置失敗')
    } finally {
      setSavingHome(false)
    }
  }

  const careCall = async (path: string, ok: string) => {
    setBusyCare(true)
    try { await api(`/elders/${id}/${path}`, { method: 'POST' }); message.success(ok); await refresh(); await load(true) }
    catch (e: any) { message.error(e.message || '操作失敗'); throw e } finally { setBusyCare(false) }
  }
  const endCare = () => Modal.confirm({
    title: `結束「${row!.name}」的照護？`, okText: '結束照護', cancelText: '取消', okButtonProps: { danger: true }, centered: true,
    content: <div className="text-sm">適用於家屬不再需要照護時。結束後長者會標示為「已停用」，不能再做訪談；所有資料都會保留，之後可以恢復，也可以再選擇永久刪除。</div>,
    onOk: () => careCall('deactivate', '已結束照護'),
  })
  const reopen = () => careCall('reactivate', '已恢復照護')
  const doDelete = async () => {
    setBusyCare(true); setDelErr('')
    try {
      await api(`/elders/${id}`, { method: 'DELETE', body: { confirm_name: delName.trim() } })
      message.success(`已永久刪除「${row!.name}」`)
      setDelOpen(false)
      await refresh()
      nav('/manage/elders', { replace: true })
    } catch (e: any) { setDelErr(e.message || '刪除失敗') } finally { setBusyCare(false) }
  }

  const onlyCaregiver = !!family && family.length <= 1
  const inactive = row?.status === '停用'
  const unbind = () => Modal.confirm({
    title: `解除與「${row!.name}」的綁定？`, okText: '解除綁定', cancelText: '取消', okButtonProps: { danger: true }, centered: true,
    content: <div className="text-sm">解除後您將不會再看到這位長者的資料與通知。長者本身、定位與分析紀錄，以及其他家屬的資料都會保留。{row!.is_primary && <div className="mt-2" style={{ color: '#b45309' }}>您是主要聯絡人，解除後會自動轉給最早綁定的家屬。</div>}<div className="mt-2">之後如需重新加入，需要主要聯絡人提供新的邀請碼。</div></div>,
    onOk: async () => {
      setUnbinding(true)
      try {
        await api(`/elders/${row!.id}/family/me`, { method: 'DELETE' })
        message.success(`已解除與「${row!.name}」的綁定`)
        await refresh()
        nav('/manage/elders', { replace: true })
      } catch (e: any) { message.error(e.message || '解除綁定失敗'); throw e } finally { setUnbinding(false) }
    },
  })

  if (row === undefined) return <div className="flex justify-center" style={{ padding: 48 }}><Spin /></div>
  if (row === null) return <Result status="404" title="找不到這位照護對象" subTitle="這位長者不存在，或您沒有查看的權限。" extra={<Button type="primary" onClick={() => nav('/manage/elders')}>返回照護對象管理</Button>} />

  const basic = (
    <div className="flex flex-col" style={{ gap: 'var(--cp-gap-card)' }}>
      <div className="cp-surface" style={{ padding: 'var(--cp-pad-card)' }}>
        
        <div
          className="flex items-center justify-between"
          style={{ marginBottom: 16, gap: 12 }}
        >
          <h3
            className="m-0"
            style={{ fontSize: 'var(--cp-fs-section)' }}
          >
            長者基本資料
          </h3>

          {row.is_primary &&
            row.status === '使用中' &&
            !editingProfile && (
              <Button
                icon={<EditOutlined />}
                onClick={startEditProfile}
              >
                編輯資料
              </Button>
            )}
        </div>

        <Descriptions
          column={{ xs: 1, md: 2 }}
          size="middle"
          labelStyle={{ color: '#8c8c8c' }}
        >
          <Descriptions.Item label="稱呼">
            {editingProfile ? (
              <Input
                value={editName}
                maxLength={20}
                placeholder="請輸入長者稱呼"
                disabled={savingProfile}
                onChange={e => setEditName(e.target.value)}
                style={{ width: '100%', maxWidth: 240 }}
              />
            ) : (
              row.name
            )}
          </Descriptions.Item>

          <Descriptions.Item label="年齡">
            {editingProfile ? (
              <InputNumber
                value={editAge}
                min={40}
                max={120}
                precision={0}
                disabled={savingProfile}
                onChange={value => setEditAge(value)}
                addonAfter="歲"
                style={{ width: 140 }}
              />
            ) : (
              `${row.age} 歲`
            )}
          </Descriptions.Item>

          <Descriptions.Item label="性別">
            {editingProfile ? (
              <Select
                value={editGender}
                disabled={savingProfile}
                onChange={value => setEditGender(value)}
                style={{ width: 140 }}
                options={[
                  { label: '男', value: '男' },
                  { label: '女', value: '女' },
                ]}
              />
            ) : (
              row.gender
            )}
          </Descriptions.Item>

          <Descriptions.Item label="照護狀態">
            <Tag
              color={row.status === '使用中' ? 'green' : 'default'}
              style={{ marginInlineEnd: 0 }}
            >
              {row.status === '使用中'
                ? '照護中'
                : '已結束照護'}
            </Tag>
          </Descriptions.Item>

          <Descriptions.Item label="我與長者的關係">
            {row.relationship}
            {row.is_primary && (
              <Tag
                color="blue"
                className="ml-2"
                style={{ marginInlineEnd: 0 }}
              >
                主要聯絡人
              </Tag>
            )}
          </Descriptions.Item>

          <Descriptions.Item label="綁定家屬">
            {row.family_count} 位
          </Descriptions.Item>
        </Descriptions>

        {editingProfile ? (
          <div
            className="flex justify-end"
            style={{ gap: 8, marginTop: 16 }}
          >
            <Button
              disabled={savingProfile}
              onClick={cancelEditProfile}
            >
              取消
            </Button>

            <Button
              type="primary"
              loading={savingProfile}
              onClick={saveProfile}
            >
              儲存變更
            </Button>
          </div>
        ) : (
          <Alert
            type="info"
            showIcon
            className="mt-2"
            message={
              row.status !== '使用中'
                ? '目前已結束照護，基本資料僅供檢視。'
                : row.is_primary
                  ? '您為主要聯絡人，可編輯長者基本資料。'
                  : '僅主要聯絡人可修改長者基本資料。'
            }
          />
        )}

      </div>
            <div
        className="cp-surface"
        style={{ padding: 'var(--cp-pad-card)' }}
      >
        <div
          className="flex items-center justify-between flex-wrap"
          style={{ marginBottom: 16, gap: 12 }}
        >
          <h3
            className="m-0"
            style={{ fontSize: 'var(--cp-fs-section)' }}
          >
            住家位置
          </h3>

          {row.is_primary &&
            row.status === '使用中' &&
            !editingHome && (
              <Button
                icon={<EditOutlined />}
                onClick={startEditHome}
              >
                更改住家
              </Button>
            )}
        </div>

        {editingHome ? (
          <>
            <Alert
              type="info"
              showIcon
              className="mb-3"
              message="請選擇新的住家位置"
              description="儲存後，系統將使用新的住家位置進行後續路徑分析。"
            />

            <AddressSearch
              onPick={h => {
                if (savingHome) return

                setEditHome({
                  lat: h.lat,
                  lng: h.lng
                })

                setHomeFly({
                  lat: h.lat,
                  lng: h.lng
                })
              }}
            />

            <div
              style={{
                height: mobile ? 260 : 320,
                borderRadius: 10,
                overflow: 'hidden'
              }}
            >
              <MapContainer
                center={
                  editHome
                    ? [editHome.lat, editHome.lng]
                    : [25.02, 121.48]
                }
                zoom={editHome ? 16 : 12}
                style={{
                  height: '100%',
                  width: '100%'
                }}
              >
                <TileLayer
                  attribution="&copy; OpenStreetMap"
                  url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
                />

                <HomePicker
                  onPick={(lat, lng) => {
                    if (!savingHome) {
                      setEditHome({ lat, lng })
                    }
                  }}
                />

                <FlyTo target={homeFly} />

                {editHome && (
                  <CircleMarker
                    center={[editHome.lat, editHome.lng]}
                    radius={9}
                    pathOptions={{
                      color: '#437c5c',
                      fillColor: '#559a73',
                      fillOpacity: 0.9
                    }}
                  >
                    <Tooltip permanent direction="top">
                      新住家
                    </Tooltip>
                  </CircleMarker>
                )}
              </MapContainer>
            </div>

            <div className="text-gray-500 text-xs mt-2">
              {editHome
                ? `已選擇：${editHome.lat}, ${editHome.lng}（可再點地圖微調）`
                : '請搜尋地址或在地圖上選擇住家位置'}
            </div>

            <div
              className="flex justify-end"
              style={{ gap: 8, marginTop: 16 }}
            >
              <Button
                disabled={savingHome}
                onClick={cancelEditHome}
              >
                取消
              </Button>

              <Button
                type="primary"
                loading={savingHome}
                disabled={!editHome}
                onClick={saveHome}
              >
                儲存變更
              </Button>
            </div>
          </>
        ) : home ? (
          <div
            style={{
              height: mobile ? 220 : 280,
              borderRadius: 10,
              overflow: 'hidden'
            }}
          >
            <MapContainer
              key={`${home.lat}-${home.lng}`}
              center={[home.lat, home.lng]}
              zoom={16}
              scrollWheelZoom={false}
              style={{
                height: '100%',
                width: '100%'
              }}
              aria-label={`${row.name}的住家位置`}
            >
              <TileLayer
                attribution="&copy; OpenStreetMap"
                url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
              />

              <CircleMarker
                center={[home.lat, home.lng]}
                radius={9}
                pathOptions={{
                  color: '#437c5c',
                  fillColor: '#559a73',
                  fillOpacity: 0.9
                }}
              >
                <Tooltip permanent direction="top">
                  住家
                </Tooltip>
              </CircleMarker>
            </MapContainer>
          </div>
        ) : (
          <Empty
            image={Empty.PRESENTED_IMAGE_SIMPLE}
            description="尚未設定住家位置"
          />
        )}
      </div>
      
      <div className="cp-surface" style={{ padding: 'var(--cp-pad-card)' }}>
        <h3 className="mt-0" style={{ fontSize: 'var(--cp-fs-section)' }}>家屬與長者的關係</h3>
        {!family ? <Spin /> : family.length === 0 ? <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="沒有資料" /> : (
          <div className="flex flex-col">
            {family.map(f => (
              <div key={f.name} className="flex items-center justify-between gap-2 flex-wrap" style={{ padding: '10px 0', borderBottom: '1px solid #eef3ef' }}>
                <div><b>{f.name}</b>{f.is_me && <Tag color="green" className="ml-2" style={{ marginInlineEnd: 0 }}>我</Tag>}</div>
                <div className="text-gray-500 text-sm">{f.relationship}{f.is_primary && <Tag color="blue" className="ml-2" style={{ marginInlineEnd: 0 }}>主要聯絡人</Tag>}</div>
              </div>))}
          </div>)}
      </div>
      <div className="cp-surface" style={{ padding: 'var(--cp-pad-card)', borderColor: '#f0d6d6' }}>
        <h3 className="mt-0" style={{ fontSize: 'var(--cp-fs-section)', color: '#b94a4a' }}>危險操作</h3>
        {row.is_primary ? (
          <div className="flex flex-col" style={{ gap: 12, paddingBottom: 12, marginBottom: 12, borderBottom: '1px solid #f3e3e3' }}>
            {inactive && <Alert type="warning" showIcon message="此長者已結束照護（已停用）" description="資料仍保留，可恢復照護；若確定不再需要，可永久刪除。" />}
            <div className="flex items-center justify-between gap-3 flex-wrap">
              <div style={{ minWidth: 0, flex: '1 1 260px' }}>
                <div style={{ fontWeight: 600 }}>{inactive ? '恢復照護' : '結束照護'}</div>
                <div className="text-gray-500 text-sm">{inactive ? '把長者改回「使用中」。' : '如家屬不再需要照護時使用。資料會保留，可隨時恢復。'}</div>
              </div>
              {inactive ? <Button onClick={reopen} loading={busyCare}>恢復照護</Button> : <Button danger onClick={endCare} loading={busyCare}>結束照護</Button>}
            </div>
            {inactive && (
              <div className="flex items-center justify-between gap-3 flex-wrap">
                <div style={{ minWidth: 0, flex: '1 1 260px' }}>
                  <div style={{ fontWeight: 600 }}>永久刪除</div>
                  <div className="text-gray-500 text-sm">刪除這位長者的全部資料，所有家屬都將無法再查看，且無法復原。</div>
                </div>
                <Button danger type="primary" onClick={() => { setDelName(''); setDelErr(''); setDelOpen(true) }}>永久刪除</Button>
              </div>)}
          </div>
        ) : <div className="text-gray-500 text-sm" style={{ marginBottom: 12 }}>只有主要聯絡人可以結束照護或永久刪除。</div>}
        <div className="flex items-center justify-between gap-3 flex-wrap">
          <div style={{ minWidth: 0, flex: '1 1 260px' }}>
            <div style={{ fontWeight: 600 }}>解除綁定</div>
            <div className="text-gray-500 text-sm">把自己從這位長者的照護名單移除。不會刪除長者或其他家屬的資料。{onlyCaregiver && <span style={{ color: '#b45309' }}>您是唯一的照護者，無法解除綁定。{row.is_primary && '若不再需要照護，請改用「結束照護」。'}</span>}</div>
          </div>
          <Button danger onClick={unbind} loading={unbinding} disabled={!family || onlyCaregiver}>解除綁定</Button>
        </div>
      </div>
    </div>
  )

  return (
    <div className="cp-page">
      <Card title={<span className="flex items-baseline gap-2 flex-wrap">{row.name}<span className="cp-aux" style={{ fontWeight: 400 }}>{row.age} 歲・{row.gender}</span></span>}
        extra={<Button type="link" icon={<ArrowLeftOutlined />} onClick={() => nav('/manage/elders')} style={{ paddingInline: 0 }}>返回照護對象管理</Button>}>
      {inactive && <Alert type="warning" showIcon message="此長者已結束照護（已停用）" />}
      <Modal open={delOpen} onCancel={() => !busyCare && setDelOpen(false)} centered title={`永久刪除「${row.name}」？`} destroyOnClose
        okText="永久刪除" cancelText="取消" okButtonProps={{ danger: true, disabled: delName.trim() !== row.name, loading: busyCare }} cancelButtonProps={{ disabled: busyCare }} onOk={doDelete}>
        <Alert type="error" showIcon className="mb-3" message="這個操作無法復原" description={<>會刪除這位長者的全部資料：基本資料、定位與軌跡、分析結果、通知、每日／每週摘要、生活習慣訪談、家屬回饋與邀請碼。{row.family_count > 1 ? <>目前還有 <b>{row.family_count} 位</b>家屬綁定，他們也會立刻看不到這位長者。</> : null}</>} />
        <div className="mb-1">請輸入長者稱呼「<b>{row.name}</b>」確認：</div>
        <Input value={delName} onChange={e => setDelName(e.target.value)} placeholder={row.name} autoComplete="off" onPressEnter={() => delName.trim() === row.name && doDelete()} />
        {delErr && <Alert type="error" showIcon className="mt-2" message={delErr} role="alert" />}
      </Modal>
      <Tabs activeKey={tab} onChange={k => setSp({ tab: k }, { replace: true })} destroyInactiveTabPane items={[
        { key: 'basic', label: '基本資料', children: basic },
        { key: 'interview', label: '生活習慣訪談', children: <div className="cp-surface" style={{ padding: 'var(--cp-pad-card)' }}><InterviewPanel elderId={row.id} /></div> },
        { key: 'device', label: '定位裝置', children: <div className="cp-surface" style={{ padding: 'var(--cp-pad-card)' }}><DevicePanel code={row.id} /></div> },
      ]} />
      </Card>
    </div>
  )
}
