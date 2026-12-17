export function ToastBanner({ notice, onDismiss }) {
  if (!notice) return null
  const { tone = 'info', title, message } = notice
  return (
    <div className={`banner banner-${tone}`} role="status" aria-live="polite">
      <div className="banner-content">
        {title && <strong className="banner-title">{title}: </strong>}
        <span>{message}</span>
      </div>
      {onDismiss && (
        <button
          type="button"
          className="banner-close"
          onClick={onDismiss}
          aria-label="Dismiss notification"
        >
          ×
        </button>
      )}
    </div>
  )
}
