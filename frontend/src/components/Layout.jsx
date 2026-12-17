export function Layout({
  route,
  onNavigate,
  controllerOk,
  autoRefresh,
  onToggleAutoRefresh,
  onRefreshNow,
  refreshing,
  children,
}) {
  const isDevices = route.name === 'devices' || route.name === 'detail'
  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand-group">
            <a
              href="#/"
              className="brand"
              onClick={(e) => {
                e.preventDefault()
                onNavigate('#/')
              }}
            >
              <span className="brand-mark" aria-hidden="true">
                NC
              </span>
              <span>
                <span className="brand-name">NetCtl</span>
                <span className="brand-sub">WLAN Controller</span>
              </span>
            </a>
            <nav className="nav" aria-label="Main navigation">
              <a
                href="#/"
                className={`nav-link ${route.name === 'dashboard' ? 'is-active' : ''}`}
                onClick={(e) => {
                  e.preventDefault()
                  onNavigate('#/')
                }}
              >
                Dashboard
              </a>
              <a
                href="#/devices"
                className={`nav-link ${isDevices ? 'is-active' : ''}`}
                onClick={(e) => {
                  e.preventDefault()
                  onNavigate('#/devices')
                }}
              >
                Devices
              </a>
            </nav>
          </div>

          <div className="topbar-actions">
            <span
              className={`controller-pill ${controllerOk === true ? 'is-ok' : controllerOk === false ? 'is-down' : ''}`}
              title="Controller API /healthz status"
            >
              <span className="badge-dot" aria-hidden="true" />
              {controllerOk === true
                ? 'Controller Online'
                : controllerOk === false
                  ? 'Controller Offline'
                  : 'Checking API...'}
            </span>
            <label className="toggle-label">
              <input
                type="checkbox"
                checked={autoRefresh}
                onChange={(e) => onToggleAutoRefresh(e.target.checked)}
              />
              <span>Auto-refresh (5s)</span>
            </label>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={onRefreshNow}
              disabled={refreshing}
            >
              {refreshing ? 'Refreshing...' : 'Refresh'}
            </button>
          </div>
        </div>
      </header>
      <main className="main-container">{children}</main>
    </div>
  )
}
