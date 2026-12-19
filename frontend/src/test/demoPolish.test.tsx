import { describe, expect, it, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { NumberTicker, FlipList } from '@/components/shared/MotionHelpers';
import { getScopedStorageKey, withFrameParam } from '@/lib/storageNamespace';
import { LiveActivityFeed } from '@/features/activity/LiveActivityFeed';
import { BookingImpactView } from '@/features/bookings/components/BookingImpactView';
import { DemoSplitPage } from '@/features/demo/DemoSplitPage';
import { ServerStatusBanner } from '@/components/shared/ServerStatusBanner';
import { useUiStore } from '@/lib/stores/uiStore';
import { useAuthStore } from '@/lib/stores/authStore';

function wrapWithProviders(ui: React.ReactElement) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        {ui}
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('Demo polish unit & component suite', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
    window.sessionStorage.clear();
    useUiStore.setState({ offlineDemoActive: false, serverUnreachable: false });
  });

  it('namespaces storage keys cleanly by ?frame= without overwriting parent session', () => {
    expect(getScopedStorageKey('dharti_access_token', '')).toBe('dharti_access_token');
    expect(getScopedStorageKey('dharti_access_token', '?frame=demo_phone')).toBe(
      'dharti_access_token__demo_phone',
    );
    expect(withFrameParam('/farmer/home', 'demo_phone')).toBe('/farmer/home?frame=demo_phone');
  });

  it('renders NumberTicker immediately under prefers-reduced-motion and updates FlipList order', () => {
    render(<NumberTicker value={42} format={(n) => `${Math.round(n)} ac`} />);
    expect(screen.getByText('42 ac')).toBeInTheDocument();

    const items1 = [
      { id: 'a', label: 'First' },
      { id: 'b', label: 'Second' },
    ];
    const items2 = [
      { id: 'b', label: 'Second' },
      { id: 'a', label: 'First' },
    ];
    const { container, rerender } = render(
      <FlipList items={items1} getKey={(x) => x.id} renderItem={(x) => <span>{x.label}</span>} />,
    );
    expect(container.textContent).toContain('FirstSecond');
    rerender(
      <FlipList items={items2} getKey={(x) => x.id} renderItem={(x) => <span>{x.label}</span>} />,
    );
    expect(container.textContent).toContain('SecondFirst');
  });

  it('polls LiveActivityFeed and toggles Pause/Resume', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes('/health')) {
        return new Response(JSON.stringify({ status: 'ok', database: 'ok', demo_tools: true }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      if (url.includes('/activity')) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: 201,
                at: new Date().toISOString(),
                module: 'bookings',
                actor_name: 'Anita',
                title_en: 'Ramesh booking received',
                title_hi: 'रमेश की बुकिंग दर्ज हुई',
                detail_en: 'Seed Drill at Depalpur',
                detail_hi: 'देपालपुर में सीड ड्रिल',
                entity_type: 'booking',
                entity_id: 'bk-1',
                severity: 'info',
              },
            ],
            total: 1,
            next_since_id: 201,
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }
      return new Response('{}', { status: 404 });
    });

    wrapWithProviders(<LiveActivityFeed />);
    await waitFor(() => expect(screen.getByText('Ramesh booking received')).toBeInTheDocument());
    expect(fetchMock).toHaveBeenCalled();

    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: /Pause/i }));
    expect(screen.getByText(/Paused/i)).toBeInTheDocument();
  });

  it('renders BookingImpactView module cards from API data', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async () => {
      return new Response(
        JSON.stringify({
          booking: {
            id: 'bk-1',
            status: 'requested',
            service_id: 'svc-1',
            service_code: 'seed_drill',
            service_name: 'Seed Drill',
            farmer_id: 'f-1',
            farmer_name: 'Ramesh Patel',
            village_id: 'v-1',
            village_name: 'Depalpur',
            area_acres: '3.60',
            entered_value: '12',
            entered_unit: 'bigha',
            requested_date: '2026-12-20',
            est_duration_minutes: 108,
            est_amount: '3240.00',
            is_estimate: true,
          },
          fairqueue: {
            in_queue: true,
            rank: 3,
            queue_size: 19,
            score: 0.812,
            factors: { U: { normalised: 0.8, contribution: 0.24 } },
            urgency_source: 'crop_window',
            flags: {},
            displaced_count: 1,
            displaced_top_5: [
              { booking_id: 'bk-2', farmer_name: 'Sunita Bai', village_name: 'Gautampura', old_rank: 3, new_rank: 4 },
            ],
          },
          georoute: {
            nearest_machines: [
              {
                machine_id: 'm-1',
                code: 'TR-02',
                type: 'tractor',
                current_village_name: 'Depalpur',
                travel_minutes: 0,
                feasible: true,
                earliest_feasible_start: '2026-12-20T09:00:00+05:30',
              },
            ],
            depot_travel_minutes: 55.2,
            route: null,
          },
          agripulse: {
            data_source: 'simulated',
            village_status: 'warning',
            cumulative_mm: 98.1,
            threshold_mm: 100,
            before: { known_acres: 12, expected_additional_acres: 38, shortage_days: 1 },
            after: { known_acres: 15.6, expected_additional_acres: 34.4, shortage_days: 2 },
          },
          fieldproof: {
            billing_basis: 'acre',
            required_photo_categories: ['field_after'],
            required_evidence: ['field_after photo (SHA-256)'],
          },
          billing: {
            lines: [
              {
                description: 'Seed Drill',
                formula: '3.60 ac × ₹900',
                qty: '3.60',
                unit: 'ac',
                rate: '900.00',
                amount: '3240.00',
              },
            ],
            total: '3240.00',
            tax: '0.00',
            group_rate_applied: false,
            effective_rate: '900.00',
            is_estimate: true,
          },
          notifications: [{ body: 'बुकिंग दर्ज हुई', channel: 'whatsapp' }],
          timeline: [],
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } },
      );
    });

    wrapWithProviders(<BookingImpactView bookingId="bk-1" />);
    await waitFor(() => expect(screen.getByText('Ramesh Patel')).toBeInTheDocument());
    expect(screen.getByText(/TR-02/)).toBeInTheDocument();
    expect(screen.getByText(/Sunita Bai/)).toBeInTheDocument();
    expect(screen.getByText(/1 booking\(s\) shifted down/i)).toBeInTheDocument();
  });

  it('switches phone persona in DemoSplitPage without overwriting staff session', async () => {
    useAuthStore.setState({
      token: 'staff-jwt-token',
      user: { id: 'u-1', role: 'owner', name: 'Vikram Joshi', is_active: true },
      isAuthenticated: true,
    });

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes('/health')) {
        return new Response(JSON.stringify({ status: 'ok', database: 'ok', demo_tools: true }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      if (url.includes('/auth/otp/verify')) {
        return new Response(
          JSON.stringify({
            access_token: 'farmer-ramesh-token',
            token_type: 'bearer',
            user: { id: 'f-1', role: 'farmer', name: 'Ramesh Patel', farmer_id: 'f-1', is_active: true },
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }
      if (url.includes('/bookings')) {
        return new Response(JSON.stringify({ items: [], total: 0 }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      if (url.includes('/agripulse/overview')) {
        return new Response(
          JSON.stringify({ data_source: 'simulated', provider: 'simulated', simulation: { active: true, sim_today: 4 }, villages: [], open_triggers: 0 }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }
      return new Response(JSON.stringify({ items: [], total: 0 }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    });

    wrapWithProviders(<DemoSplitPage />);
    await waitFor(() => expect(screen.getByText('Ramesh Patel')).toBeInTheDocument());

    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: /Sunita Bai/i }));

    await waitFor(() =>
      expect(window.sessionStorage.getItem('dharti_access_token__demo_phone')).toBe(
        'farmer-ramesh-token',
      ),
    );
    // Parent staff auth state untouched
    expect(useAuthStore.getState().token).toBe('staff-jwt-token');
    expect(useAuthStore.getState().user?.role).toBe('owner');
  });

  it('shows offline fallback banner when /health is unreachable and enables offline mode', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new Error('Network down'));

    wrapWithProviders(<ServerStatusBanner />);
    await waitFor(() => expect(screen.getByText(/Server unreachable/i)).toBeInTheDocument());

    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: /Use offline demo data/i }));

    await waitFor(() => expect(window.localStorage.getItem('dharti_offline_demo')).toBe('true'));
    expect(screen.getByText(/Demo data \(offline snapshot active\)/i)).toBeInTheDocument();
  });
});
