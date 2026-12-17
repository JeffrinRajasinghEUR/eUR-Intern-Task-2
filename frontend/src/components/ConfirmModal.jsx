export function ConfirmModal({ open, title, message, confirmLabel = 'Delete', busy, onCancel, onConfirm }) {
  if (!open) return null
  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="confirm-title">
      <div className="modal-card modal-card-sm">
        <div className="modal-header">
          <h2 id="confirm-title">{title}</h2>
          <button
            type="button"
            className="icon-btn"
            onClick={onCancel}
            disabled={busy}
            aria-label="Close"
          >
            ×
          </button>
        </div>
        <p className="modal-desc">{message}</p>
        <div className="modal-actions">
          <button type="button" className="btn btn-secondary" onClick={onCancel} disabled={busy}>
            Cancel
          </button>
          <button type="button" className="btn btn-danger" onClick={onConfirm} disabled={busy}>
            {busy ? 'Removing...' : confirmLabel}
          </button>
        </div>
      </div>
    </div>
  )
}
