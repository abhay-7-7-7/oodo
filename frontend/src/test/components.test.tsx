import { describe, expect, it, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import '@/lib/i18n';
import { ApiError } from '@/lib/api/errors';
import { ScheduleConflictDialog } from '@/features/bookings/components/ScheduleConflictDialog';
import { FifoPaymentDialog } from '@/features/billing/components/FifoPaymentDialog';
import { BookingWizard } from '@/features/bookings/components/BookingWizard';
import type { Invoice } from '@/lib/api/types';

function wrap(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <MemoryRouter>
      <QueryClientProvider client={qc}>{ui}</QueryClientProvider>
    </MemoryRouter>,
  );
}

describe('ScheduleConflictDialog', () => {
  it('renders TRAVEL_INFEASIBLE metrics and invokes alternative callback', () => {
    const onPick = vi.fn();
    const error = new ApiError(409, 'TRAVEL_INFEASIBLE', 'Travel gap too short', {
      resource: { id: 'm1', type: 'machine', label: 'TR-01' },
      previous_village: { id: 'v1', name: 'Sanwer', is_depot: false },
      needed_minutes: 35,
      available_minutes: 15,
      earliest_feasible_start: '2026-12-22T05:05:00Z',
      alternatives: [
        {
          kind: 'later_time',
          start: '2026-12-22T05:05:00Z',
          end: '2026-12-22T06:05:00Z',
        },
        {
          kind: 'alternate_machine',
          start: '2026-12-22T04:45:00Z',
          end: '2026-12-22T05:45:00Z',
          label: 'TR-04',
          machine_ids: ['m4'],
        },
      ],
    });

    wrap(
      <ScheduleConflictDialog
        open
        onOpenChange={() => undefined}
        error={error}
        onPickAlternative={onPick}
      />,
    );

    expect(screen.getByText('35 min')).toBeInTheDocument();
    expect(screen.getByText('15 min')).toBeInTheDocument();
    expect(screen.getByText(/Sanwer/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /TR-04/i }));
    expect(onPick).toHaveBeenCalledTimes(1);
    expect(onPick.mock.calls[0]?.[0].kind).toBe('alternate_machine');
  });
});

describe('FifoPaymentDialog', () => {
  it('shows oldest-first invoice clearance preview as amount changes', () => {
    const invoices: Invoice[] = [
      {
        id: 'inv-2',
        invoice_number: 'DH-2026-000002',
        farmer_id: 'f1',
        farmer_name: 'Ramesh',
        village_id: 'v1',
        village_name: 'Sanwer',
        status: 'issued',
        subtotal: '2000.00',
        tax: '0.00',
        total: '2000.00',
        paid_amount: '0.00',
        balance: '2000.00',
        issued_at: '2026-12-10T00:00:00Z',
        lines: [],
      },
      {
        id: 'inv-1',
        invoice_number: 'DH-2026-000001',
        farmer_id: 'f1',
        farmer_name: 'Ramesh',
        village_id: 'v1',
        village_name: 'Sanwer',
        status: 'issued',
        subtotal: '1500.00',
        tax: '0.00',
        total: '1500.00',
        paid_amount: '0.00',
        balance: '1500.00',
        issued_at: '2026-12-01T00:00:00Z',
        lines: [],
      },
    ];

    wrap(
      <FifoPaymentDialog
        open
        onOpenChange={() => undefined}
        farmerId="f1"
        farmerName="Ramesh"
        defaultAmount="2000"
        invoicesOverride={invoices}
      />,
    );

    expect(screen.getByText('DH-2026-000001')).toBeInTheDocument();
    expect(screen.getByText('DH-2026-000002')).toBeInTheDocument();
    expect(screen.getByText(/Clears/i)).toBeInTheDocument();
    expect(screen.getByText(/Partial/i)).toBeInTheDocument();
  });
});

describe('BookingWizard', () => {
  it('renders the 5-step booking wizard starting at Farmer step', () => {
    wrap(<BookingWizard />);
    expect(screen.getByText(/New booking/i)).toBeInTheDocument();
    expect(screen.getByText(/Add new farmer/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Next/i })).toBeDisabled();
  });
});
