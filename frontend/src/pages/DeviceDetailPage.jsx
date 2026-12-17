import { useCallback, useEffect, useState } from 'react'
import { ConfigForm } from '../components/ConfigForm'
import { ConfirmModal } from '../components/ConfirmModal'
import { StatusBadge } from '../components/StatusBadge'
import { api } from '../services/api'
import { CONFIG_FIELDS, formatTimestamp } from '../services/configHelpers'

const FIELD_LABELS = {
  device_name: 'Device Name',
  mac_address: 'MAC Address',
  ssid: 'SSID',
  vlan_id: 'VLAN ID',
  location: 'Location',
  device_type: 'Device Type',
}

export function DeviceDetailPage({
  deviceId,
  refreshSignal,
  onNavigate,
  onNotify,
  onDeleted,
}) {
  const [device, setDevice] = useState(null)
  const [configView, setConfigView] = useState(null)
  const [history, setHistory] = useState([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [saving, setSaving] = useState(false)
  const [fieldErrors, setFieldErrors] = useState({})
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [deleting, setDeleting] = useState(false)

  const loadAll = useCallback(async () => {
    try {
      const [dev, cfg, hist] = await Promise.all([
        api.getDevice(deviceId),
        api.getDeviceConfig(deviceId),
        api.getDeviceHistory(deviceId, { limit: 50 }),
      ])
      setDevice(dev)
      setConfigView(cfg)
      setHistory(hist)
      setLoadError('')
    } catch (err) {
      setLoadError(err.message || 'Could not load device details')
    } finally {
      setLoading(false)
    }
  }, [deviceId])

  useEffect(() => {
    let active = true
    Promise.all([
      api.getDevice(deviceId),
      api.getDeviceConfig(deviceId),
      api.getDeviceHistory(deviceId, { limit: 50 }),
    ])
      .then(([dev, cfg, hist]) => {
        if (!active) return
        setDevice(dev)
        setConfigView(cfg)
        setHistory(hist)
        setLoadError('')
      })
      .catch((err) => {
        if (active) setLoadError(err.message || 'Could not load device details')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [deviceId, refreshSignal])

  async function handleSaveConfig(patch) {
    setSaving(true)
    setFieldErrors({})
    try {
      const res = await api.updateDeviceConfig(deviceId, patch)
      onNotify({
        tone: res.delivered ? 'success' : 'warning',
        title: res.delivered ? 'Configuration Applied' : 'Saved on Controller (Not Delivered)',
        message: res.message,
      })
      await loadAll()
      return res.desired
    } catch (err) {
      setFieldErrors(err.fieldErrors || {})
      onNotify({
        tone: 'error',
        title: 'Configuration Update Failed',
        message: err.message,
      })
      return null
    } finally {
      setSaving(false)
    }
  }

  async function handleDelete() {
    if (!device) return
    setDeleting(true)
    try {
      await api.deleteDevice(device.id)
      setConfirmDelete(false)
      onDeleted(device)
    } catch (err) {
      onNotify({ tone: 'error', title: 'Delete Failed', message: err.message })
    } finally {
      setDeleting(false)
    }
  }

  if (loading && !device) {
    return (
      <div className="page-stack">
        <div className="card empty-state">Loading device #{deviceId}...</div>
      </div>
    )
  }

  if (loadError && !device) {
    return (
      <div className="page-stack">
        <div className="banner banner-error">
          <span>{loadError}</span>
        </div>
        <div>
          <button type="button" className="btn btn-secondary" onClick={() => onNavigate('#/devices')}>
            ← Back to Devices
          </button>
        </div>
      </div>
    )
  }

  if (!device) return null

  return (
    <div className="page-stack">
      <div className="breadcrumb-row">
        <a
          href="#/devices"
          className="back-link"
          onClick={(e) => {
            e.preventDefault()
            onNavigate('#/devices')
          }}
        >
          ← All Devices
        </a>
      </div>

      <section className="card detail-hero">
        <div className="detail-hero-main">
          <div>
            <div className="hero-title-row">
              <h1>{device.device_id}</h1>
              <StatusBadge kind="health" value={device.health_status} />
              <StatusBadge kind="sync" value={device.sync_status} />
            </div>
            <p className="detail-meta">
              <span className="mono">{device.management_ip}:{device.grpc_port}</span>
              <span> · {device.model || 'Unknown model'}</span>
              <span> · Firmware {device.firmware_version || '—'}</span>
              <span> · Last seen: {formatTimestamp(device.last_seen)}</span>
            </p>
          </div>
          <div className="btn-row">
            <div className="version-box">
              <div>
                <span className="muted small">Desired</span>
                <strong className="mono">v{device.desired_config_version}</strong>
              </div>
              <div className="version-sep">/</div>
              <div>
                <span className="muted small">Applied</span>
                <strong className="mono">v{device.applied_config_version}</strong>
              </div>
            </div>
            <button
              type="button"
              className="btn btn-danger-outline btn-sm"
              onClick={() => setConfirmDelete(true)}
            >
              Delete Device
            </button>
          </div>
        </div>
      </section>

      <div className="detail-grid">
        <ConfigForm
          device={device}
          saving={saving}
          fieldErrors={fieldErrors}
          onSubmit={handleSaveConfig}
        />

        <section className="card">
          <div className="card-header">
            <div>
              <h2>Desired vs Live Device Copy</h2>
              <p className="card-subtitle">
                {configView?.device_reachable
                  ? `Live state read directly via gRPC (device v${configView.live?.version})`
                  : 'Device currently unreachable over gRPC — showing controller desired state only'}
              </p>
            </div>
            <StatusBadge
              kind="health"
              value={configView?.device_reachable ? 'ONLINE' : 'OFFLINE'}
            />
          </div>

          <div className="table-wrap">
            <table className="data-table compact">
              <thead>
                <tr>
                  <th>Field</th>
                  <th>Controller Desired (v{configView?.desired_version ?? device.desired_config_version})</th>
                  <th>
                    Device Live ({configView?.live ? `v${configView.live.version}` : 'offline'})
                  </th>
                </tr>
              </thead>
              <tbody>
                {CONFIG_FIELDS.map((field) => {
                  const desiredVal = configView?.desired?.[field] ?? device.configuration?.[field]
                  const liveVal = configView?.live?.[field]
                  const differs = configView?.live != null && desiredVal !== liveVal
                  return (
                    <tr key={field} className={differs ? 'row-diff' : ''}>
                      <td className="strong">{FIELD_LABELS[field]}</td>
                      <td className="mono">{desiredVal ?? '—'}</td>
                      <td className="mono">
                        {configView?.live ? (liveVal ?? '—') : <span className="muted">unreachable</span>}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </section>
      </div>

      <section className="card">
        <div className="card-header">
          <div>
            <h2>Status History</h2>
            <p className="card-subtitle">Recorded whenever device health transitions (newest first).</p>
          </div>
        </div>
        {history.length === 0 ? (
          <div className="empty-state">No status transitions recorded yet.</div>
        ) : (
          <div className="table-wrap">
            <table className="data-table compact">
              <thead>
                <tr>
                  <th>Timestamp</th>
                  <th>Previous</th>
                  <th>New Status</th>
                  <th>Details</th>
                </tr>
              </thead>
              <tbody>
                {history.map((row) => (
                  <tr key={row.id}>
                    <td className="mono">{formatTimestamp(row.timestamp)}</td>
                    <td>
                      {row.previous_status ? (
                        <StatusBadge kind="health" value={row.previous_status} />
                      ) : (
                        <span className="muted">—</span>
                      )}
                    </td>
                    <td>
                      <StatusBadge kind="health" value={row.current_status} />
                    </td>
                    <td>{row.details || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <ConfirmModal
        open={confirmDelete}
        title={`Remove ${device.device_id}?`}
        message={`This removes ${device.device_id} (${device.management_ip}) and its status history from the controller database.`}
        confirmLabel="Delete Device"
        busy={deleting}
        onCancel={() => setConfirmDelete(false)}
        onConfirm={handleDelete}
      />
    </div>
  )
}
