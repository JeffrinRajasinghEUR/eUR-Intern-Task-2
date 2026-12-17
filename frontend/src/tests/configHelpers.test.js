import { describe, expect, it } from 'vitest'
import { buildConfigPatch, configToFormValues, parseRoute } from '../services/configHelpers'

describe('configHelpers', () => {
  it('sends only changed fields and converts cleared values to null', () => {
    const initial = {
      device_name: 'AP-001',
      mac_address: '02:00:00:00:00:01',
      ssid: 'Default-SSID',
      vlan_id: 1,
      location: 'Lobby',
      device_type: 'access-point',
    }

    const unchanged = configToFormValues(initial)
    expect(buildConfigPatch(initial, unchanged)).toEqual({})

    const edited = {
      ...unchanged,
      ssid: '  Corp-WiFi  ',
      vlan_id: '20',
      location: '',
    }
    expect(buildConfigPatch(initial, edited)).toEqual({
      ssid: 'Corp-WiFi',
      vlan_id: 20,
      location: null,
    })
  })

  it('does not send already-null fields when left empty', () => {
    const initial = {
      device_name: 'AP-001',
      mac_address: null,
      ssid: 'Corp',
      vlan_id: null,
      location: null,
      device_type: 'access-point',
    }
    const form = configToFormValues(initial)
    expect(buildConfigPatch(initial, form)).toEqual({})
  })

  it('keeps non-numeric vlan_id strings so backend validation returns a field error', () => {
    const initial = { vlan_id: 1 }
    expect(buildConfigPatch(initial, { vlan_id: 'abc' }, ['vlan_id'])).toEqual({ vlan_id: 'abc' })
  })

  it('parses hash routes cleanly', () => {
    expect(parseRoute('')).toEqual({ name: 'dashboard' })
    expect(parseRoute('#/')).toEqual({ name: 'dashboard' })
    expect(parseRoute('#/devices')).toEqual({ name: 'devices' })
    expect(parseRoute('#/devices/42')).toEqual({ name: 'detail', deviceId: 42 })
  })
})
