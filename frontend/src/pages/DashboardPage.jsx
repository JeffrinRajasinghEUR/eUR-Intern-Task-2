import { StatusBadge } from '../components/StatusBadge'
import { formatTimestamp } from '../services/configHelpers'

function StatCard({ label, value, tone = 'neutral', sub }) {
  return (
    <div className={`stat-card stat-${tone}`}>
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
      {sub && <div className="stat-sub">{sub}</div>}
    </div>
  )
}

export function DashboardPage({ summary, devices, loading, onNavigate, onOpenOnboard }) {
  const s = summary || {
    total: 0,
    online: 0,
    offline: 0,
    unknown: 0,
    synced: 0,
    out_of_sync: 0,
    device_unreachable: 0,
  }

  return (
    <div className="page-stack">
      <div className="page-header">
        <div>
          <h1>Controller Dashboard</h1>
          <p className="page-subtitle">
            Fleet health, gRPC reachability, and desired-vs-applied configuration sync.
          </p>
        </div>
        <div className="btn-row">
          <button type="button" className="btn btn-secondary" onClick={() => onNavigate('#/devices')}>
            Manage Fleet
          </button>
          <button type="button" className="btn btn-primary" onClick={onOpenOnboard}>
            + Onboard Device
          </button>
        </div>
      </div>

      <section className="stats-grid" aria-label="Fleet summary">
        <StatCard label="Total Devices" value={s.total} />
        <StatCard
          label="Online"
          value={s.online}
          tone="success"
          sub={s.unknown > 0 ? `${s.unknown} unknown` : 'Answering gRPC Echo'}
        />
        <StatCard
          label="Offline"
          value={s.offline}
          tone={s.offline > 0 ? 'danger' : 'neutral'}
          sub="2+ missed Echo checks"
        />
        <StatCard label="Synced" value={s.synced} tone="success" sub="Desired == Applied" />
        <StatCard
          label="Out of Sync"
          value={s.out_of_sync}
          tone={s.out_of_sync > 0 ? 'warning' : 'neutral'}
          sub="Pending reconciliation"
        />
        <StatCard
          label="Push Unreachable"
          value={s.device_unreachable}
          tone={s.device_unreachable > 0 ? 'danger' : 'neutral'}
          sub="Auto-pushes on next Echo"
        />
      </section>

      <section className="card">
        <div className="card-header">
          <div>
            <h2>Fleet Health Overview</h2>
            <p className="card-subtitle">Click a device to inspect live gRPC state, edit config, or view history.</p>
          </div>
        </div>

        {loading && devices.length === 0 ? (
          <div className="empty-state">Loading fleet status...</div>
        ) : devices.length === 0 ? (
          <div className="empty-state">
            <p>No devices onboarded yet.</p>
            <button type="button" className="btn btn-primary" onClick={onOpenOnboard}>
              Onboard First Access Point
            </button>
          </div>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Device ID</th>
                  <th>Name</th>
                  <th>Management IP</th>
                  <th>SSID / VLAN</th>
                  <th>Health</th>
                  <th>Sync</th>
                  <th>Version (Desired / Applied)</th>
                  <th>Last Seen</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {devices.map((d) => (
                  <tr key={d.id}>
                    <td className="mono strong">{d.device_id}</td>
                    <td>{d.configuration?.device_name || '—'}</td>
                    <td className="mono">{d.management_ip}</td>
                    <td>
                      <span>{d.configuration?.ssid || '—'}</span>
                      <span className="muted">
                        {' '}
                        {d.configuration?.vlan_id != null ? `(VLAN ${d.configuration.vlan_id})` : ''}
                      </span>
                    </td>
                    <td>
                      <StatusBadge kind="health" value={d.health_status} />
                    </td>
                    <td>
                      <StatusBadge kind="sync" value={d.sync_status} />
                    </td>
                    <td className="mono">
                      v{d.desired_config_version} / v{d.applied_config_version}
                    </td>
                    <td className="muted">{formatTimestamp(d.last_seen)}</td>
                    <td className="text-right">
                      <a
                        href={`#/devices/${d.id}`}
                        className="btn btn-secondary btn-sm"
                        onClick={(e) => {
                          e.preventDefault()
                          onNavigate(`#/devices/${d.id}`)
                        }}
                      >
                        Inspect
                      </a>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  )
}
