import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, api, http, mapFieldErrors, normalizeApiError } from '../services/api'

describe('api service', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('calls expected endpoints and query params', async () => {
    const getSpy = vi.spyOn(http, 'get').mockResolvedValue({ data: [] })
    const postSpy = vi.spyOn(http, 'post').mockResolvedValue({ data: { id: 1 } })
    const putSpy = vi.spyOn(http, 'put').mockResolvedValue({ data: { delivered: true } })
    const delSpy = vi.spyOn(http, 'delete').mockResolvedValue({ data: undefined })

    await api.healthz()
    expect(getSpy).toHaveBeenCalledWith('/healthz')

    await api.getSummary()
    expect(getSpy).toHaveBeenCalledWith('/api/summary')

    await api.listDevices({ healthStatus: 'ONLINE', syncStatus: 'OUT_OF_SYNC', search: ' ap-1 ' })
    expect(getSpy).toHaveBeenCalledWith('/api/devices', {
      params: { health_status: 'ONLINE', sync_status: 'OUT_OF_SYNC', search: 'ap-1' },
    })

    await api.onboardDevice({ managementIp: ' 172.28.0.11 ', grpcPort: '50051' })
    expect(postSpy).toHaveBeenCalledWith('/api/devices', {
      management_ip: '172.28.0.11',
      grpc_port: 50051,
    })

    await api.onboardDevice({ managementIp: '172.28.0.12', grpcPort: '' })
    expect(postSpy).toHaveBeenCalledWith('/api/devices', { management_ip: '172.28.0.12' })

    await api.updateDevice(1, { device_name: 'Lobby' })
    expect(putSpy).toHaveBeenCalledWith('/api/devices/1', { device_name: 'Lobby' })

    await api.getDeviceConfig(1)
    expect(getSpy).toHaveBeenCalledWith('/api/devices/1/config')

    await api.updateDeviceConfig(1, { ssid: 'Corp', location: null })
    expect(putSpy).toHaveBeenCalledWith('/api/devices/1/config', { ssid: 'Corp', location: null })

    await api.getDeviceHistory(1, { limit: 25, offset: 0 })
    expect(getSpy).toHaveBeenCalledWith('/api/devices/1/history', { params: { limit: 25, offset: 0 } })

    await api.deleteDevice(1)
    expect(delSpy).toHaveBeenCalledWith('/api/devices/1')
  })

  it('normalizes backend {error, message, details} errors and maps field errors', async () => {
    vi.spyOn(http, 'put').mockRejectedValue({
      response: {
        status: 422,
        data: {
          error: 'validation_error',
          message: 'Request validation failed',
          details: [
            { field: 'body.vlan_id', message: 'Input should be less than or equal to 4094' },
            { field: 'ssid', message: 'String should have at least 1 character' },
          ],
        },
      },
    })

    await expect(api.updateDeviceConfig(1, { vlan_id: 9999 })).rejects.toMatchObject({
      name: 'ApiError',
      status: 422,
      code: 'validation_error',
      message: 'Request validation failed',
      fieldErrors: {
        vlan_id: 'Input should be less than or equal to 4094',
        ssid: 'String should have at least 1 character',
      },
    })
  })

  it('handles network errors with no HTTP response', () => {
    const err = normalizeApiError(new Error('Network Error'))
    expect(err).toBeInstanceOf(ApiError)
    expect(err.status).toBe(0)
    expect(err.code).toBe('network_error')
    expect(mapFieldErrors(null)).toEqual({})
  })
})
