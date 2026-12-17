import { useCallback, useEffect, useState } from 'react'
import { Layout } from './components/Layout'
import { OnboardModal } from './components/OnboardModal'
import { ToastBanner } from './components/ToastBanner'
import { DashboardPage } from './pages/DashboardPage'
import { DeviceDetailPage } from './pages/DeviceDetailPage'
import { DevicesPage } from './pages/DevicesPage'
import { api } from './services/api'
import { parseRoute } from './services/configHelpers'

export default function App() {
  const [route, setRoute] = useState(() => parseRoute(window.location.hash))
  const [controllerOk, setControllerOk] = useState(null)
  const [summary, setSummary] = useState(null)
  const [devices, setDevices] = useState([])
  const [filters, setFilters] = useState({ search: '', healthStatus: '', syncStatus: '' })
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [autoRefresh, setAutoRefresh] = useState(true)
  const [refreshSignal, setRefreshSignal] = useState(0)
  const [onboardOpen, setOnboardOpen] = useState(false)
  const [onboarding, setOnboarding] = useState(false)
  const [notice, setNotice] = useState(null)

  useEffect(() => {
    const onHash = () => setRoute(parseRoute(window.location.hash))
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  const navigate = useCallback((hash) => {
    if (window.location.hash !== hash) {
      window.location.hash = hash
    } else {
      setRoute(parseRoute(hash))
    }
  }, [])

  const loadFleet = useCallback(
    async ({ silent = false } = {}) => {
      if (!silent) {
        setLoading(true)
        setRefreshing(true)
      }
      try {
        const listParams = route.name === 'devices' ? filters : {}
        const [health, sum, list] = await Promise.all([
          api.healthz(),
          api.getSummary(),
          api.listDevices(listParams),
        ])
        setControllerOk(health?.status === 'ok')
        setSummary(sum)
        setDevices(list)
      } catch (err) {
        setControllerOk(false)
        if (!silent) {
          setNotice({ tone: 'error', title: 'Controller Error', message: err.message })
        }
      } finally {
        setLoading(false)
        setRefreshing(false)
      }
    },
    [filters, route.name],
  )

  useEffect(() => {
    let active = true
    const listParams = route.name === 'devices' ? filters : {}
    Promise.all([api.healthz(), api.getSummary(), api.listDevices(listParams)])
      .then(([health, sum, list]) => {
        if (!active) return
        setControllerOk(health?.status === 'ok')
        setSummary(sum)
        setDevices(list)
      })
      .catch((err) => {
        if (!active) return
        setControllerOk(false)
        setNotice({ tone: 'error', title: 'Controller Error', message: err.message })
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [filters, route.name])

  const handleRefreshNow = useCallback(() => {
    loadFleet({ silent: true })
    setRefreshSignal((n) => n + 1)
  }, [loadFleet])

  useEffect(() => {
    if (!autoRefresh) return undefined
    const timer = setInterval(() => {
      loadFleet({ silent: true })
      setRefreshSignal((n) => n + 1)
    }, 5000)
    return () => clearInterval(timer)
  }, [autoRefresh, loadFleet])

  async function handleOnboard({ managementIp, grpcPort }) {
    setOnboarding(true)
    try {
      const created = await api.onboardDevice({ managementIp, grpcPort })
      setOnboardOpen(false)
      setNotice({
        tone: 'success',
        title: 'Device Onboarded',
        message: `${created.device_id} (${created.management_ip}) registered at v${created.desired_config_version}.`,
      })
      await loadFleet({ silent: true })
    } finally {
      setOnboarding(false)
    }
  }

  async function handleEditDevice(id, patch) {
    const updated = await api.updateDevice(id, patch)
    const synced = updated.sync_status === 'SYNCED'
    setNotice({
      tone: synced ? 'success' : 'warning',
      title: synced ? 'Device Updated' : 'Saved on Controller (Not Delivered)',
      message: synced
        ? `${updated.device_id} updated and synced (v${updated.applied_config_version}).`
        : `${updated.device_id} saved as v${updated.desired_config_version}, but sync status is ${updated.sync_status}.`,
    })
    await loadFleet({ silent: true })
  }

  async function handleDeleteDevice(device) {
    try {
      await api.deleteDevice(device.id)
      setNotice({
        tone: 'success',
        title: 'Device Removed',
        message: `${device.device_id} (${device.management_ip}) deleted.`,
      })
      await loadFleet({ silent: true })
    } catch (err) {
      setNotice({ tone: 'error', title: 'Delete Failed', message: err.message })
      throw err
    }
  }

  return (
    <Layout
      route={route}
      onNavigate={navigate}
      controllerOk={controllerOk}
      autoRefresh={autoRefresh}
      onToggleAutoRefresh={setAutoRefresh}
      onRefreshNow={handleRefreshNow}
      refreshing={refreshing}
    >
      <ToastBanner notice={notice} onDismiss={() => setNotice(null)} />

      {route.name === 'dashboard' && (
        <DashboardPage
          summary={summary}
          devices={devices}
          loading={loading}
          onNavigate={navigate}
          onOpenOnboard={() => setOnboardOpen(true)}
        />
      )}

      {route.name === 'devices' && (
        <DevicesPage
          devices={devices}
          loading={loading}
          filters={filters}
          onFiltersChange={setFilters}
          onNavigate={navigate}
          onOpenOnboard={() => setOnboardOpen(true)}
          onEditDevice={handleEditDevice}
          onDeleteDevice={handleDeleteDevice}
        />
      )}

      {route.name === 'detail' && (
        <DeviceDetailPage
          key={route.deviceId}
          deviceId={route.deviceId}
          refreshSignal={refreshSignal}
          onNavigate={navigate}
          onNotify={setNotice}
          onDeleted={(dev) => {
            setNotice({
              tone: 'success',
              title: 'Device Removed',
              message: `${dev.device_id} (${dev.management_ip}) deleted.`,
            })
            navigate('#/devices')
            loadFleet({ silent: true })
          }}
        />
      )}

      <OnboardModal
        open={onboardOpen}
        submitting={onboarding}
        onClose={() => setOnboardOpen(false)}
        onSubmit={handleOnboard}
      />
    </Layout>
  )
}
