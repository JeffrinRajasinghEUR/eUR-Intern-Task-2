import { useState } from 'react'
import {
  DEVICE_DETAIL_FIELDS,
  DEVICE_TYPES,
  buildConfigPatch,
  configToFormValues,
} from '../services/configHelpers'

function EditDeviceForm({ device, onClose, onSubmit, submitting }) {
  const [draft, setDraft] = useState(() => {
    const vals = configToFormValues(device.configuration)
    return {
      device_name: vals.device_name,
      location: vals.location,
      device_type: vals.device_type,
    }
  })
  const [errorMessage, setErrorMessage] = useState('')
  const [fieldErrors, setFieldErrors] = useState({})

  const patch = buildConfigPatch(device.configuration, draft, DEVICE_DETAIL_FIELDS)
  const hasChanges = Object.keys(patch).length > 0

  async function handleSubmit(e) {
    e.preventDefault()
    if (!hasChanges) {
      onClose()
      return
    }
    setErrorMessage('')
    setFieldErrors({})
    try {
      await onSubmit(device.id, patch)
    } catch (err) {
      setErrorMessage(err.message || 'Failed to update device')
      setFieldErrors(err.fieldErrors || {})
    }
  }

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="edit-dev-title">
      <div className="modal-card">
        <div className="modal-header">
          <h2 id="edit-dev-title">Edit {device.device_id}</h2>
          <button
            type="button"
            className="icon-btn"
            onClick={onClose}
            disabled={submitting}
            aria-label="Close"
          >
            ×
          </button>
        </div>

        {errorMessage && (
          <div className="banner banner-error" role="alert">
            <span>{errorMessage}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="form-stack">
          <div className="field">
            <label htmlFor="edit-ip">Management IP (immutable)</label>
            <input id="edit-ip" type="text" value={device.management_ip} readOnly disabled />
          </div>

          <div className="field">
            <label htmlFor="edit-name">Device Name</label>
            <input
              id="edit-name"
              type="text"
              placeholder="e.g. Lobby-AP-01"
              value={draft.device_name}
              onChange={(e) => setDraft({ ...draft, device_name: e.target.value })}
              disabled={submitting}
            />
            {fieldErrors.device_name && <span className="field-error">{fieldErrors.device_name}</span>}
          </div>

          <div className="field">
            <label htmlFor="edit-location">Location</label>
            <input
              id="edit-location"
              type="text"
              placeholder="e.g. Building A - Floor 2 (leave empty to clear)"
              value={draft.location}
              onChange={(e) => setDraft({ ...draft, location: e.target.value })}
              disabled={submitting}
            />
            {fieldErrors.location && <span className="field-error">{fieldErrors.location}</span>}
          </div>

          <div className="field">
            <label htmlFor="edit-type">Device Type</label>
            <select
              id="edit-type"
              value={draft.device_type}
              onChange={(e) => setDraft({ ...draft, device_type: e.target.value })}
              disabled={submitting}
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

          <div className="modal-actions">
            <button type="button" className="btn btn-secondary" onClick={onClose} disabled={submitting}>
              Cancel
            </button>
            <button type="submit" className="btn btn-primary" disabled={submitting || !hasChanges}>
              {submitting ? 'Saving & Pushing...' : 'Save Changes'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

export function EditDeviceModal({ device, onClose, onSubmit, submitting }) {
  if (!device) return null
  return (
    <EditDeviceForm
      key={device.id}
      device={device}
      onClose={onClose}
      onSubmit={onSubmit}
      submitting={submitting}
    />
  )
}
