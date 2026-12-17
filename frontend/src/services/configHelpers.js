export const CONFIG_FIELDS = [
  'device_name',
  'mac_address',
  'ssid',
  'vlan_id',
  'location',
  'device_type',
]

export const DEVICE_DETAIL_FIELDS = ['device_name', 'location', 'device_type']

export const DEVICE_TYPES = ['access-point', 'switch', 'router', 'gateway']

export function configToFormValues(cfg) {
  return {
    device_name: cfg?.device_name ?? '',
    mac_address: cfg?.mac_address ?? '',
    ssid: cfg?.ssid ?? '',
    vlan_id: cfg?.vlan_id != null ? String(cfg.vlan_id) : '',
    location: cfg?.location ?? '',
    device_type: cfg?.device_type ?? '',
  }
}

export function buildConfigPatch(initialCfg, draftForm, fields = CONFIG_FIELDS) {
  const patch = {}
  for (const field of fields) {
    const initialVal = initialCfg?.[field] ?? null
    const raw = draftForm?.[field] ?? ''
    const trimmed = typeof raw === 'string' ? raw.trim() : raw

    let nextVal
    if (trimmed === '' || trimmed === null || trimmed === undefined) {
      nextVal = null
    } else if (field === 'vlan_id') {
      nextVal = /^-?\d+$/.test(String(trimmed)) ? Number(trimmed) : trimmed
    } else {
      nextVal = String(trimmed)
    }

    if (nextVal !== initialVal) {
      patch[field] = nextVal
    }
  }
  return patch
}

export function parseRoute(hash) {
  const clean = (hash || '#/').replace(/^#/, '') || '/'
  const detailMatch = clean.match(/^\/devices\/(\d+)$/)
  if (detailMatch) {
    return { name: 'detail', deviceId: Number(detailMatch[1]) }
  }
  if (clean.startsWith('/devices')) {
    return { name: 'devices' }
  }
  return { name: 'dashboard' }
}

export function formatTimestamp(value) {
  if (!value) return 'Never'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return date.toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
}
