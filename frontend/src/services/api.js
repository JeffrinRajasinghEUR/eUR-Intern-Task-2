import axios from 'axios'

export const http = axios.create({
  baseURL: '',
  timeout: 15000,
  headers: { 'Content-Type': 'application/json' },
})

export function mapFieldErrors(details) {
  const out = {}
  if (!Array.isArray(details)) return out
  for (const item of details) {
    if (!item?.field) continue
    const key = String(item.field).replace(/^body\./, '')
    out[key] = out[key] ? `${out[key]}; ${item.message}` : String(item.message)
  }
  return out
}

export class ApiError extends Error {
  constructor(message, { status = 0, code = 'network_error', details = [] } = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
    this.fieldErrors = mapFieldErrors(details)
  }
}

export function normalizeApiError(error) {
  if (error instanceof ApiError) return error
  const res = error?.response
  if (!res) {
    return new ApiError('Cannot reach the controller API. Check that the controller is running.', {
      status: 0,
      code: 'network_error',
    })
  }
  const data = res.data
  if (data && typeof data === 'object' && data.message) {
    return new ApiError(String(data.message), {
      status: res.status,
      code: String(data.error || 'http_error'),
      details: Array.isArray(data.details) ? data.details : [],
    })
  }
  return new ApiError(`Request failed with status ${res.status}`, {
    status: res.status,
    code: 'http_error',
  })
}

async function request(promise) {
  try {
    const res = await promise
    return res.data
  } catch (err) {
    throw normalizeApiError(err)
  }
}

export const api = {
  healthz() {
    return request(http.get('/healthz'))
  },

  getSummary() {
    return request(http.get('/api/summary'))
  },

  listDevices({ healthStatus = '', syncStatus = '', search = '' } = {}) {
    const params = {}
    if (healthStatus) params.health_status = healthStatus
    if (syncStatus) params.sync_status = syncStatus
    if (search && search.trim()) params.search = search.trim()
    return request(http.get('/api/devices', { params }))
  },

  onboardDevice({ managementIp, grpcPort }) {
    const payload = { management_ip: managementIp.trim() }
    if (grpcPort !== '' && grpcPort !== null && grpcPort !== undefined) {
      payload.grpc_port = /^\d+$/.test(String(grpcPort).trim())
        ? Number(String(grpcPort).trim())
        : grpcPort
    }
    return request(http.post('/api/devices', payload))
  },

  getDevice(id) {
    return request(http.get(`/api/devices/${id}`))
  },

  updateDevice(id, changes) {
    return request(http.put(`/api/devices/${id}`, changes))
  },

  deleteDevice(id) {
    return request(http.delete(`/api/devices/${id}`))
  },

  getDeviceConfig(id) {
    return request(http.get(`/api/devices/${id}/config`))
  },

  updateDeviceConfig(id, changes) {
    return request(http.put(`/api/devices/${id}/config`, changes))
  },

  getDeviceHistory(id, { limit = 50, offset = 0 } = {}) {
    return request(http.get(`/api/devices/${id}/history`, { params: { limit, offset } }))
  },
}
