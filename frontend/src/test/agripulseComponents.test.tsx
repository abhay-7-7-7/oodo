import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import '@/lib/i18n';
import * as apiClient from '@/lib/api/client';
import type { AgriPulsePlan, AgriPulsePlanPreview } from '@/lib/api/types';
import { AgriPulsePlanPage } from '@/features/agripulse/AgriPulsePlanPage';

const samplePlan: AgriPulsePlan = {
  id: 1,
  trigger_ids: [1],
  window_start: '2026-06-20',
  window_end: '2026-06-24',
  status: 'draft',
  created_by: 'user-owner',
  created_at: '2026-06-20T05:00:00Z',
  inputs: {
    data_source: 'simulated',
    adoption_rate: 0.6,
    daily_profile: [0.3, 0.3, 0.2, 0.12, 0.08],
    utilisation_factor: 0.7,
    shift_hours: 14,
  },
  demand: {
    total_expected_additional_acres: 60,
    per_trigger: [
      {
        service_id: 'svc-sd',
        daily: [
          { day: '2026-06-20', known_acres: 8, expected_additional_acres: 18, total_demand_acres: 26 },
          { day: '2026-06-21', known_acres: 4, expected_additional_acres: 18, total_demand_acres: 22 },
        ],
      },
    ],
  },
  capacity: {
    days: [
      {
        day: '2026-06-20',
        service_id: 'svc-sd',
        service_name: 'Seed Drill',
        units: 4,
        bottleneck_pool: 'operators',
        pool_sizes: { tractors: 6, seed_drill: 5, operators: 4 },
        effective_minutes: 588,
        avg_job_minutes: 90,
        travel_overhead_minutes: 15,
        efficiency: 0.78,
        capacity_acres_day: 24,
        committed_acres: 4,
        remaining_capacity_acres: 20,
      },
      {
        day: '2026-06-21',
        service_id: 'svc-sd',
        service_name: 'Seed Drill',
        units: 4,
        bottleneck_pool: 'operators',
        pool_sizes: { tractors: 6, seed_drill: 5, operators: 4 },
        effective_minutes: 588,
        avg_job_minutes: 90,
        travel_overhead_minutes: 15,
        efficiency: 0.78,
        capacity_acres_day: 24,
        committed_acres: 2,
        remaining_capacity_acres: 22,
      },
    ],
  },
  shortages: [
    {
      day: '2026-06-20',
      service_id: 'svc-sd',
      service_name: 'Seed Drill',
      demand_acres: 26,
      remaining_capacity_acres: 20,
      shortage_acres: 6,
      bottleneck_pool: 'operators',
    },
  ],
  bottlenecks: { operators: 2 },
  recommendations: [
    {
      id: 'rec-1',
      type: 'MOVE_MACHINE',
      title: 'Pre-position tractor T-03 to Depalpur',
      rationale: 'Depalpur crossed 100mm with unmet demand.',
      impact: 'Saves ~32 min incoming travel per morning',
      params: {
        machine_id: 'm-3',
        machine_code: 'T-03',
        from_village_id: 'v-rau',
        from_village_name: 'Rau',
        to_village_id: 'v-dep',
        to_village_name: 'Depalpur',
      },
      status: 'proposed',
    },
  ],
  proposed_allocations: [],
  applied_summary: null,
};

function renderPlanPage() {
  const qc = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
  return render(
    <MemoryRouter initialEntries={['/agripulse/plans/1']}>
      <QueryClientProvider client={qc}>
        <Routes>
          <Route path="/agripulse/plans/:id" element={<AgriPulsePlanPage />} />
        </Routes>
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

describe('AgriPulse Plan View interactions', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  function setupDefaultMocks() {
    vi.spyOn(apiClient, 'request').mockImplementation(async (path: string) => {
      if (path.startsWith('/agripulse/plans/1')) return samplePlan;
      if (path.startsWith('/agripulse/plans')) return { items: [samplePlan], total: 1 };
      if (path.startsWith('/agripulse/triggers')) {
        return { items: [{ id: 1, village_name: 'Depalpur', kind: 'crossed' }], total: 1 };
      }
      if (path.startsWith('/services')) return { items: [], total: 0 };
      if (path.startsWith('/geo/villages')) return { type: 'FeatureCollection', features: [] };
      return {};
    });
  }

  it('debounces What-If preview calls (400ms), renormalizes daily profile to 100%, and shows preview ribbon', async () => {
    setupDefaultMocks();
    const previewRes: AgriPulsePlanPreview = {
      trigger_ids: [1],
      window_start: samplePlan.window_start,
      window_end: samplePlan.window_end,
      data_source: 'simulated',
      inputs: { adoption_rate: 0.85 },
      demand: samplePlan.demand,
      capacity: samplePlan.capacity,
      shortages: samplePlan.shortages,
      bottlenecks: samplePlan.bottlenecks,
      recommendations: samplePlan.recommendations,
      proposed_allocations: [],
    };
    const mutateSpy = vi.spyOn(apiClient, 'mutate').mockResolvedValue(previewRes);

    renderPlanPage();
    await screen.findByText(/AgriPulse Plan #1/i);

    const adoptionSlider = screen.getByLabelText(/Adoption rate/i);
    fireEvent.change(adoptionSlider, { target: { value: '0.85' } });

    expect(await screen.findByText(/Preview \(not saved\)/i)).toBeInTheDocument();
    // Profile renormalization keeps sum at 100%
    const day1Slider = screen.getByLabelText(/Daily profile day 1/i);
    fireEvent.change(day1Slider, { target: { value: '0.50' } });
    expect(screen.getByText(/Sum: 100%/i)).toBeInTheDocument();

    await waitFor(
      () => {
        expect(mutateSpy).toHaveBeenCalledWith(
          '/agripulse/plans/preview',
          'POST',
          expect.objectContaining({
            overrides: expect.objectContaining({ adoption_rate: 0.85 }),
          }),
        );
      },
      { timeout: 1500 },
    );
  });

  it('shows exact consequence in Recommendation Apply confirmation modal and submits apply', async () => {
    setupDefaultMocks();
    const mutateSpy = vi.spyOn(apiClient, 'mutate').mockResolvedValue(samplePlan);

    renderPlanPage();
    await screen.findByText(/Pre-position tractor T-03 to Depalpur/i);

    fireEvent.click(screen.getByRole('button', { name: /^Apply$/i }));
    expect(await screen.findByText(/Moves T-03 from Rau to Depalpur/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Confirm Apply/i }));
    await waitFor(() => {
      expect(mutateSpy).toHaveBeenCalledWith(
        '/agripulse/plans/1/recommendations/rec-1/apply',
        'POST',
        {},
      );
    });
  });

  it('supports Farmer Outreach dry-run preview followed by real send', async () => {
    setupDefaultMocks();
    const mutateSpy = vi
      .spyOn(apiClient, 'mutate')
      .mockResolvedValueOnce({
        trigger_id: 1,
        dry_run: true,
        total_recipients: 4,
        skipped_cooldown: 0,
        by_village: { Depalpur: 4 },
        sample_messages: ['नमस्ते किसान भाई, आपके ग्राम Depalpur में बुवाई शुरू करें।'],
      })
      .mockResolvedValueOnce({
        trigger_id: 1,
        dry_run: false,
        total_recipients: 4,
        skipped_cooldown: 0,
        by_village: { Depalpur: 4 },
        sample_messages: [],
      });

    renderPlanPage();
    await screen.findByText(/Farmer Outreach/i);

    fireEvent.click(screen.getByRole('button', { name: /Preview messages/i }));
    expect(await screen.findByText(/4 eligible farmer\(s\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Depalpur: 4/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Send to 4 farmers/i }));
    expect(await screen.findByText(/Send Hindi alerts to 4 farmer\(s\)\?/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Confirm Send/i }));
    await waitFor(() => {
      expect(mutateSpy).toHaveBeenCalledWith('/agripulse/triggers/1/notify-farmers', 'POST', {
        dry_run: false,
      });
    });
  });
});
