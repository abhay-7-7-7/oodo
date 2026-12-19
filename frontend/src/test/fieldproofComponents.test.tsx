import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import '@/lib/i18n';
import * as apiClient from '@/lib/api/client';
import { ApiError } from '@/lib/api/errors';
import type { FieldProofJobDetail, FieldProofReviewItem, Job } from '@/lib/api/types';
import { OperatorCompleteStepper } from '@/features/fieldproof/OperatorJobFlowSection';
import { FarmerConfirmCard } from '@/features/fieldproof/FarmerConfirmCard';
import { ReviewPanelDialog } from '@/features/fieldproof/EvidenceReviewPage';

function wrap(ui: React.ReactNode) {
  const qc = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });
  return render(
    <MemoryRouter>
      <QueryClientProvider client={qc}>{ui}</QueryClientProvider>
    </MemoryRouter>,
  );
}

const sampleJob: Job = {
  id: 'fp-test-job-1',
  booking_id: 'bk-1',
  farmer_id: 'f-1',
  farmer_name: 'Ramesh Verma',
  village_id: 'v-1',
  village_name: 'Sanwer',
  village_lat: 22.9763,
  village_lng: 75.8276,
  field_name: 'North Plot',
  area_acres: '4.0000',
  service_id: 'svc-rot',
  service_code: 'tractor_rotavator',
  service_name: 'Tractor + Rotavator',
  rate: '1000.00',
  billing_basis: 'hour',
  operator_id: 'op-1',
  operator_name: 'Raju Yadav',
  machine_ids: ['m-1'],
  machine_codes: ['TR-01'],
  status: 'started',
  start_meter: '1250.0',
  downtimes: [
    {
      id: 'dt-1',
      job_id: 'fp-test-job-1',
      minutes: 30,
      reason: 'stuck',
      note: 'Wet mud',
      billable: false,
      created_at: '2026-12-19T10:00:00Z',
    },
  ],
  photos: [
    {
      id: 'ph-1',
      url: 'data:image/png;base64,iVBORw0KGgo=',
      caption: 'field_after',
      uploaded_at: '2026-12-19T11:00:00Z',
    },
  ],
};

afterEach(() => {
  vi.restoreAllMocks();
});

describe('OperatorCompleteStepper', () => {
  it('validates end meter >= start meter and computes indicative ₹3,900.00 bill with downtime subtracted', () => {
    wrap(
      <OperatorCompleteStepper
        job={sampleJob}
        onCompleted={() => undefined}
        onOpenDowntime={() => undefined}
      />,
    );

    const endInput = screen.getByLabelText(/End Meter/i);
    fireEvent.change(endInput, { target: { value: '1240.0' } });
    fireEvent.click(screen.getByRole('button', { name: /Next/i }));
    // Should still stay on step 0 because 1240 < 1250
    expect(screen.getByLabelText(/End Meter/i)).toBeInTheDocument();

    // Valid meter: 1254.4 - 1250.0 = 4.4h - 0.5h unbillable = 3.9h * 1000 = ₹3,900.00
    fireEvent.change(endInput, { target: { value: '1254.4' } });
    fireEvent.click(screen.getByRole('button', { name: /Next/i }));

    // Step 1: Area & Boundary
    expect(screen.getByRole('button', { name: /Trace field boundary/i })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Next/i }));

    // Step 2: Field Evidence (existing photo satisfies requirement)
    expect(screen.getByRole('button', { name: /Required: Field after photo/i })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /^Review$/i }));

    // Step 3: Review & Bill
    expect(screen.getByText(/You cannot edit this later without a recorded reason/i)).toBeInTheDocument();
    expect(screen.getByText(/3900\.00/)).toBeInTheDocument();
  });
});

describe('FarmerConfirmCard', () => {
  it('shows hash-bound confirm message and handles 409 STALE_RECORD by displaying stale banner', async () => {
    const fpDetail: FieldProofJobDetail = {
      job: {},
      current_record: {
        id: 'rec-2',
        job_id: 'fp-test-job-1',
        version: 2,
        kind: 'amendment',
        recorded_by: 'op-1',
        recorded_by_role: 'operator',
        recorded_at: '2026-12-19T11:30:00Z',
        start_meter: '1250.0',
        end_meter: '1254.4',
        area_acres: '4.00',
        evidence_ids: [1],
        reason: 'Corrected dial reading',
        flags: [],
        derived: { hours_meter: 4.4 },
        content_hash: 'aaaa1111bbbb2222',
        prev_hash: '0000',
        hash: '9f3a888877776666c1',
      },
      versions: [
        { id: 'rec-1', version: 1, kind: 'completion', recorded_by_role: 'operator', recorded_at: '2026-12-19T11:00:00Z', hash: '1111', flag_count: 0, has_critical_flag: false },
        { id: 'rec-2', version: 2, kind: 'amendment', recorded_by_role: 'operator', recorded_at: '2026-12-19T11:30:00Z', hash: '9f3a888877776666c1', flag_count: 0, has_critical_flag: false },
      ],
      verification: { status: 'awaiting_farmer', basis: 'hour' },
      confirmation: { state: 'none' },
      chain: { valid: true, length: 3, head_hash: '9f3a888877776666c1', checked_at: '2026-12-19T11:30:00Z' },
      calc: {
        lines: [
          {
            description: 'Tractor + Rotavator',
            formula: '3.90 h × ₹1,000.00/h',
            inputs: { billable_hours: '3.90' },
            amount: '3900.00',
          },
        ],
        total: '3900.00',
        is_preview: true,
      },
      evidence_files: [],
    };

    vi.spyOn(apiClient, 'request').mockImplementation(async (path: string) => {
      if (path.includes('/diff')) {
        return {
          job_id: 'fp-test-job-1',
          from_version: 1,
          to_version: 2,
          changes: { end_meter: { old: '1254.0', new: '1254.4' } },
        };
      }
      return fpDetail;
    });

    vi.spyOn(apiClient, 'mutate').mockRejectedValue(
      new ApiError(409, 'STALE_RECORD', 'Record updated; review again'),
    );

    wrap(<FarmerConfirmCard job={{ ...sampleJob, status: 'completed' }} />);

    await waitFor(() => {
      expect(screen.getByText(/You are confirming record v2, code 9f3a/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Confirm Work/i }));

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/The operator updated this record\. Please review again\./i);
    });
  });
});

describe('ReviewPanelDialog', () => {
  it('enforces minimum 10-char reason before allowing billing consequence confirm', async () => {
    const item: FieldProofReviewItem = {
      job_id: 'fp-job-07',
      booking_id: 'bk-7',
      status: 'needs_review',
      record_id: 'rec-7',
      record_version: 1,
      farmer_name: 'Kishan Lal',
      service_name: 'Seed Drill',
      village_name: 'Depalpur',
      flags: [
        {
          code: 'PHOTO_DUPLICATE',
          severity: 'critical',
          message: 'Duplicate photo hash detected',
        },
      ],
      updated_at: '2026-12-19T12:00:00Z',
      amount_at_stake: '4500.00',
    };

    wrap(<ReviewPanelDialog item={item} onClose={() => undefined} />);

    const proceedBtn = screen.getByRole('button', { name: /Review & Confirm/i });
    expect(proceedBtn).toBeDisabled();

    const reasonInput = screen.getByPlaceholderText(/Explain your review decision/i);
    fireEvent.change(reasonInput, { target: { value: 'Too short' } });
    expect(screen.getByText(/Reason must be at least 10 characters/i)).toBeInTheDocument();
    expect(proceedBtn).toBeDisabled();

    fireEvent.change(reasonInput, {
      target: { value: 'Verified physical field area with sarpanch on site.' },
    });
    expect(proceedBtn).toBeEnabled();

    fireEvent.click(proceedBtn);
    await waitFor(() => {
      expect(screen.getByText(/Confirm Billing Consequence/i)).toBeInTheDocument();
    });
  });
});
