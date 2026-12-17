import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { ConfigForm } from '../components/ConfigForm'
import { ConfirmModal } from '../components/ConfirmModal'
import { OnboardModal } from '../components/OnboardModal'
import { StatusBadge } from '../components/StatusBadge'
import { ToastBanner } from '../components/ToastBanner'
import { DashboardPage } from '../pages/DashboardPage'
import { DevicesPage } from '../pages/DevicesPage'

const SAMPLE_DEVICE = {
  id: 1,
  device_id: 'AP-001',
  management_ip: '172.28.0.11',
  grpc_port: 50051,
  model: 'SimAP-100',
  firmware_version: '1.0.0',
  health_status: 'ONLINE',
  sync_status: 'OUT_OF_SYNC',
  desired_config_version: 2,
  applied_config_version: 1,
  last_seen: '2026-12-17T05:00:00Z',
  configuration: {
    device_name: 'Lobby-AP',
    mac_address: '02:00:00:00:00:01',
    ssid: 'Corp-WiFi',
    vlan_id: 20,
    location: 'Floor 1',
    device_type: 'access-point',
  },
}

describe('UI components', () => {
  it('renders DashboardPage summary metrics and fleet rows', () => {
    const html = renderToStaticMarkup(
      <DashboardPage
        summary={{
          total: 5,
          online: 4,
          offline: 1,
          unknown: 0,
          synced: 3,
          out_of_sync: 1,
          device_unreachable: 1,
        }}
        devices={[SAMPLE_DEVICE]}
        loading={false}
        onNavigate={() => {}}
        onOpenOnboard={() => {}}
      />,
    )

    expect(html).toContain('Controller Dashboard')
    expect(html).toContain('AP-001')
    expect(html).toContain('172.28.0.11')
    expect(html).toContain('v2 / v1')
    expect(html).toContain('Online')
    expect(html).toContain('Out of Sync')
  })

  it('renders DevicesPage table and empty filter state', () => {
    const withRows = renderToStaticMarkup(
      <DevicesPage
        devices={[SAMPLE_DEVICE]}
        loading={false}
        filters={{ search: '', healthStatus: '', syncStatus: '' }}
        onFiltersChange={() => {}}
        onNavigate={() => {}}
        onOpenOnboard={() => {}}
        onEditDevice={() => {}}
        onDeleteDevice={() => {}}
      />,
    )
    expect(withRows).toContain('Lobby-AP')
    expect(withRows).toContain('Configure')
    expect(withRows).toContain('Delete')

    const emptyFiltered = renderToStaticMarkup(
      <DevicesPage
        devices={[]}
        loading={false}
        filters={{ search: 'missing', healthStatus: '', syncStatus: '' }}
        onFiltersChange={() => {}}
        onNavigate={() => {}}
        onOpenOnboard={() => {}}
        onEditDevice={() => {}}
        onDeleteDevice={() => {}}
      />,
    )
    expect(emptyFiltered).toContain('No devices match your filters.')
  })

  it('renders ConfigForm with immutable management IP and mapped field errors', () => {
    const html = renderToStaticMarkup(
      <ConfigForm
        device={SAMPLE_DEVICE}
        saving={false}
        fieldErrors={{ vlan_id: 'Input should be less than or equal to 4094' }}
        onSubmit={async () => null}
      />,
    )

    expect(html).toContain('172.28.0.11')
    expect(html).toMatch(/id="cfg-ip"[^>]*disabled/)
    expect(html).toContain('Corp-WiFi')
    expect(html).toContain('Input should be less than or equal to 4094')
  })

  it('renders StatusBadge, ToastBanner warning, and modals', () => {
    const bannerHtml = renderToStaticMarkup(
      <ToastBanner
        notice={{
          tone: 'warning',
          title: 'Saved on Controller (Not Delivered)',
          message: 'Saved as version 2, but the device is unreachable.',
        }}
      />,
    )
    expect(bannerHtml).toContain('banner-warning')
    expect(bannerHtml).toContain('Saved on Controller (Not Delivered)')

    const badgeHtml = renderToStaticMarkup(<StatusBadge kind="sync" value="DEVICE_UNREACHABLE" />)
    expect(badgeHtml).toContain('Unreachable')

    expect(renderToStaticMarkup(<OnboardModal open={false} />)).toBe('')
    expect(renderToStaticMarkup(<OnboardModal open />)).toContain('Onboard Network Device')

    expect(renderToStaticMarkup(<ConfirmModal open={false} />)).toBe('')
    expect(
      renderToStaticMarkup(<ConfirmModal open title="Remove AP-001?" message="Confirm removal." />),
    ).toContain('Remove AP-001?')
  })
})
