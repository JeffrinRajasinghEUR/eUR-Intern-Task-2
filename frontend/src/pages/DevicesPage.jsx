import { useState } from 'react'
import { ConfirmModal } from '../components/ConfirmModal'
import { EditDeviceModal } from '../components/EditDeviceModal'
import { StatusBadge } from '../components/StatusBadge'

export function DevicesPage({
  devices,
  loading,
  filters,
  onFiltersChange,
  onNavigate,
  onOpenOnboard,
  onEditDevice,
  onDeleteDevice,
}) {
  const [editing, setEditing] = useState(null)
  const [editBusy, setEditBusy] = useState(false)
  const [confirming, setConfirming] = useState(null)
  const [deleteBusy, setDeleteBusy] = useState(false)

  const hasActiveFilters = Boolean(filters.search || filters.healthStatus || filters.syncStatus)

  async function handleEditSave(id, patch) {
    setEditBusy(true)
    try {
      await onEditDevice(id, patch)
      setEditing(null)
    } finally {
      setEditBusy(false)
    }
  }

  async function handleDeleteConfirm() {
    if (!confirming) return
    setDeleteBusy(true)
    try {
      await onDeleteDevice(confirming)
      setConfirming(null)
    } finally {
      setDeleteBusy(false)
    }
  }

  return (
    <div className="page-stack">
      <div className="page-header">
        <div>
          <h1>Managed Devices</h1>
          <p className="page-subtitle">
            Onboard devices by management IP, filter by health/sync status, or edit configuration.
          </p>
        </div>
        <button type="button" className="btn btn-primary" onClick={onOpenOnboard}>
          + Onboard Device
        </button>
      </div>

      <section className="card">
        <div className="toolbar">
          <input
            type="search"
            className="search-input"
            placeholder="Search by ID, IP, name, or location..."
            aria-label="Search devices"
            value={filters.search}
            onChange={(e) => onFiltersChange({ ...filters, search: e.target.value })}
          />
          <select
            aria-label="Filter by health status"
            value={filters.healthStatus}
            onChange={(e) => onFiltersChange({ ...filters, healthStatus: e.target.value })}
          >
            <option value="">All Health</option>
            <option value="ONLINE">Online</option>
            <option value="OFFLINE">Offline</option>
            <option value="UNKNOWN">Unknown</option>
          </select>
          <select
            aria-label="Filter by sync status"
            value={filters.syncStatus}
            onChange={(e) => onFiltersChange({ ...filters, syncStatus: e.target.value })}
          >
            <option value="">All Sync States</option>
            <option value="SYNCED">Synced</option>
            <option value="OUT_OF_SYNC">Out of Sync</option>
            <option value="DEVICE_UNREACHABLE">Unreachable</option>
          </select>
          {hasActiveFilters && (
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => onFiltersChange({ search: '', healthStatus: '', syncStatus: '' })}
            >
              Clear
            </button>
          )}
        </div>

        {loading && devices.length === 0 ? (
          <div className="empty-state">Loading devices...</div>
        ) : devices.length === 0 ? (
          <div className="empty-state">
            <p>{hasActiveFilters ? 'No devices match your filters.' : 'No devices registered yet.'}</p>
            {!hasActiveFilters && (
              <button type="button" className="btn btn-primary" onClick={onOpenOnboard}>
                Onboard by IP
              </button>
            )}
          </div>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Device ID</th>
                  <th>Name / Type</th>
                  <th>Management IP</th>
                  <th>SSID / VLAN</th>
                  <th>Location</th>
                  <th>Health</th>
                  <th>Sync</th>
                  <th>Version</th>
                  <th className="text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {devices.map((d) => (
                  <tr key={d.id}>
                    <td className="mono strong">
                      <a
                        href={`#/devices/${d.id}`}
                        className="table-link"
                        onClick={(e) => {
                          e.preventDefault()
                          onNavigate(`#/devices/${d.id}`)
                        }}
                      >
                        {d.device_id}
                      </a>
                    </td>
                    <td>
                      <div>{d.configuration?.device_name || '—'}</div>
                      <div className="muted small">{d.configuration?.device_type || 'unset'}</div>
                    </td>
                    <td className="mono">{d.management_ip}</td>
                    <td>
                      <div>{d.configuration?.ssid || '—'}</div>
                      <div className="muted small">
                        {d.configuration?.vlan_id != null ? `VLAN ${d.configuration.vlan_id}` : 'No VLAN'}
                      </div>
                    </td>
                    <td>{d.configuration?.location || '—'}</td>
                    <td>
                      <StatusBadge kind="health" value={d.health_status} />
                    </td>
                    <td>
                      <StatusBadge kind="sync" value={d.sync_status} />
                    </td>
                    <td className="mono">
                      v{d.desired_config_version} / v{d.applied_config_version}
                    </td>
                    <td className="text-right">
                      <div className="btn-row btn-row-end">
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => onNavigate(`#/devices/${d.id}`)}
                        >
                          Configure
                        </button>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => setEditing(d)}
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          className="btn btn-danger-outline btn-sm"
                          onClick={() => setConfirming(d)}
                        >
                          Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <EditDeviceModal
        device={editing}
        submitting={editBusy}
        onClose={() => setEditing(null)}
        onSubmit={handleEditSave}
      />

      <ConfirmModal
        open={Boolean(confirming)}
        title={`Remove ${confirming?.device_id || 'device'}?`}
        message={
          confirming
            ? `This removes ${confirming.device_id} (${confirming.management_ip}) and its status history from the controller database.`
            : ''
        }
        confirmLabel="Delete Device"
        busy={deleteBusy}
        onCancel={() => setConfirming(null)}
        onConfirm={handleDeleteConfirm}
      />
    </div>
  )
}
