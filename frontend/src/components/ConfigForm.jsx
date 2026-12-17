import { useState } from 'react'
import {
  CONFIG_FIELDS,
  DEVICE_TYPES,
  buildConfigPatch,
  configToFormValues,
} from '../services/configHelpers'

export function ConfigForm({ device, saving, fieldErrors = {}, onSubmit }) {
  const [edits, setEdits] = useState({})
  const [lastDeviceId, setLastDeviceId] = useState(device?.id)

  if (device?.id !== lastDeviceId) {
    setLastDeviceId(device?.id)
    setEdits({})
  }

  const base = configToFormValues(device?.configuration)
  const draft = { ...base, ...edits }
  const patch = buildConfigPatch(device?.configuration, draft, CONFIG_FIELDS)
  const isDirty = Object.keys(patch).length > 0

  function updateField(name, value) {
    setEdits((prev) => ({ ...prev, [name]: value }))
  }

  function handleReset() {
    setEdits({})
  }

  async function handleSubmit(e) {
    e.preventDefault()
    if (!isDirty) return
    const savedDesired = await onSubmit(patch)
    if (savedDesired) {
      setEdits({})
    }
  }

  return (
    <form onSubmit={handleSubmit} className="card">
      <div className="card-header">
        <div>
          <h2>Device Configuration</h2>
          <p className="card-subtitle">
            Only modified fields are sent. Clearing a field sends <code>null</code> to unset it.
          </p>
        </div>
        <span className="version-pill">Desired v{device.desired_config_version}</span>
      </div>

      <div className="form-grid">
        <div className="field">
          <label htmlFor="cfg-ip">Management IP (immutable)</label>
          <input id="cfg-ip" type="text" value={device.management_ip} readOnly disabled />
          <span className="field-hint">gRPC target set at onboarding</span>
        </div>

        <div className="field">
          <label htmlFor="cfg-device-id">Device ID (immutable)</label>
          <input id="cfg-device-id" type="text" value={device.device_id} readOnly disabled />
          <span className="field-hint">Hardware identity from DEVICE_ID</span>
        </div>

        <div className="field">
          <label htmlFor="cfg-name">Device Name</label>
          <input
            id="cfg-name"
            type="text"
            placeholder="e.g. Lobby AP"
            value={draft.device_name}
            onChange={(e) => updateField('device_name', e.target.value)}
            disabled={saving}
          />
          {fieldErrors.device_name && <span className="field-error">{fieldErrors.device_name}</span>}
        </div>

        <div className="field">
          <label htmlFor="cfg-mac">MAC Address</label>
          <input
            id="cfg-mac"
            type="text"
            placeholder="aa:bb:cc:dd:ee:ff"
            value={draft.mac_address}
            onChange={(e) => updateField('mac_address', e.target.value)}
            disabled={saving}
          />
          {fieldErrors.mac_address && <span className="field-error">{fieldErrors.mac_address}</span>}
        </div>

        <div className="field">
          <label htmlFor="cfg-ssid">SSID</label>
          <input
            id="cfg-ssid"
            type="text"
            placeholder="e.g. Corp-WiFi"
            value={draft.ssid}
            onChange={(e) => updateField('ssid', e.target.value)}
            disabled={saving}
          />
          {fieldErrors.ssid && <span className="field-error">{fieldErrors.ssid}</span>}
        </div>

        <div className="field">
          <label htmlFor="cfg-vlan">VLAN ID (1–4094)</label>
          <input
            id="cfg-vlan"
            type="text"
            inputMode="numeric"
            placeholder="1–4094 (empty clears)"
            value={draft.vlan_id}
            onChange={(e) => updateField('vlan_id', e.target.value)}
            disabled={saving}
          />
          {fieldErrors.vlan_id && <span className="field-error">{fieldErrors.vlan_id}</span>}
        </div>

        <div className="field">
          <label htmlFor="cfg-location">Location</label>
          <input
            id="cfg-location"
            type="text"
            placeholder="e.g. Floor 2 East (empty clears)"
            value={draft.location}
            onChange={(e) => updateField('location', e.target.value)}
            disabled={saving}
          />
          {fieldErrors.location && <span className="field-error">{fieldErrors.location}</span>}
        </div>

        <div className="field">
          <label htmlFor="cfg-type">Device Type</label>
          <select
            id="cfg-type"
            value={draft.device_type}
            onChange={(e) => updateField('device_type', e.target.value)}
            disabled={saving}
          >
            <option value="">(Unset)</option>
            {DEVICE_TYPES.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
          {fieldErrors.device_type && <span className="field-error">{fieldErrors.device_type}</span>}
        </div>
      </div>

      <div className="card-footer">
        <span className="field-hint">
          {isDirty
            ? `${Object.keys(patch).length} pending change(s): ${Object.keys(patch).join(', ')}`
            : 'All fields match controller desired state'}
        </span>
        <div className="btn-row">
          <button
            type="button"
            className="btn btn-secondary"
            onClick={handleReset}
            disabled={saving || !isDirty}
          >
            Reset
          </button>
          <button type="submit" className="btn btn-primary" disabled={saving || !isDirty}>
            {saving ? 'Saving & Pushing...' : 'Save & Push Config'}
          </button>
        </div>
      </div>
    </form>
  )
}
