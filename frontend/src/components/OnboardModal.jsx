import { useState } from 'react'

export function OnboardModal({ open, onClose, onSubmit, submitting }) {
  const [managementIp, setManagementIp] = useState('')
  const [grpcPort, setGrpcPort] = useState('')
  const [errorMessage, setErrorMessage] = useState('')
  const [fieldErrors, setFieldErrors] = useState({})

  if (!open) return null

  async function handleSubmit(e) {
    e.preventDefault()
    setErrorMessage('')
    setFieldErrors({})
    if (!managementIp.trim()) {
      setFieldErrors({ management_ip: 'Management IP is required' })
      return
    }
    try {
      await onSubmit({ managementIp, grpcPort })
      setManagementIp('')
      setGrpcPort('')
    } catch (err) {
      setErrorMessage(err.message || 'Onboarding failed')
      setFieldErrors(err.fieldErrors || {})
    }
  }

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="onboard-title">
      <div className="modal-card">
        <div className="modal-header">
          <h2 id="onboard-title">Onboard Network Device</h2>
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
        <p className="modal-desc">
          The controller connects over gRPC to read the device identity (<code>DEVICE_ID</code>) and
          current configuration.
        </p>

        {errorMessage && (
          <div className="banner banner-error" role="alert">
            <span>{errorMessage}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="form-stack">
          <div className="field">
            <label htmlFor="onboard-ip">Management IP *</label>
            <input
              id="onboard-ip"
              type="text"
              placeholder="e.g. 172.28.0.11"
              value={managementIp}
              onChange={(e) => setManagementIp(e.target.value)}
              disabled={submitting}
              autoFocus
            />
            {fieldErrors.management_ip && (
              <span className="field-error">{fieldErrors.management_ip}</span>
            )}
          </div>

          <div className="field">
            <label htmlFor="onboard-port">gRPC Port (optional)</label>
            <input
              id="onboard-port"
              type="text"
              inputMode="numeric"
              placeholder="Default: 50051"
              value={grpcPort}
              onChange={(e) => setGrpcPort(e.target.value)}
              disabled={submitting}
            />
            {fieldErrors.grpc_port && <span className="field-error">{fieldErrors.grpc_port}</span>}
          </div>

          <div className="modal-actions">
            <button type="button" className="btn btn-secondary" onClick={onClose} disabled={submitting}>
              Cancel
            </button>
            <button type="submit" className="btn btn-primary" disabled={submitting}>
              {submitting ? 'Connecting via gRPC...' : 'Onboard Device'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
