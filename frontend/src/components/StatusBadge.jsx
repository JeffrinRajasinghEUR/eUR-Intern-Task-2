const HEALTH_META = {
  ONLINE: { label: 'Online', tone: 'success' },
  OFFLINE: { label: 'Offline', tone: 'danger' },
  UNKNOWN: { label: 'Unknown', tone: 'neutral' },
}

const SYNC_META = {
  SYNCED: { label: 'Synced', tone: 'success' },
  OUT_OF_SYNC: { label: 'Out of Sync', tone: 'warning' },
  DEVICE_UNREACHABLE: { label: 'Unreachable', tone: 'danger' },
}

export function StatusBadge({ kind = 'health', value }) {
  const map = kind === 'sync' ? SYNC_META : HEALTH_META
  const meta = map[value] || { label: value || 'Unknown', tone: 'neutral' }
  return (
    <span className={`badge badge-${meta.tone}`}>
      <span className="badge-dot" aria-hidden="true" />
      {meta.label}
    </span>
  )
}
