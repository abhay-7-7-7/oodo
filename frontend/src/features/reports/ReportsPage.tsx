import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { toast } from 'sonner';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Download } from 'lucide-react';
import { Button, Card, CardContent, CardHeader, CardTitle, SegmentedControl } from '@/components/ui';
import { request } from '@/lib/api/client';
import type { DashboardSummary, VillageDuesRow } from '@/lib/api/types';
import { formatINR } from '@/lib/money';
import { downloadBlob } from '@/lib/format';
import { PageHeader, TableSkeleton } from '@/components/shared/LayoutHelpers';

export function ReportsPage() {
  const [period, setPeriod] = useState<'today' | 'week' | 'season'>('season');

  const summaryQ = useQuery({
    queryKey: ['dashboard-summary', period],
    queryFn: () => request<DashboardSummary>(`/dashboard/summary?period=${period}`),
  });
  const duesQ = useQuery({
    queryKey: ['dashboard-dues-village'],
    queryFn: () => request<VillageDuesRow[]>('/dashboard/dues-by-village'),
  });

  const exportCsv = async (ds: string) => {
    try {
      const blob = await request<Blob>(`/exports/${ds}.csv`, { responseType: 'blob' });
      downloadBlob(blob, `dharti-${ds}.csv`);
      toast.success(`Downloaded ${ds}.csv`);
    } catch {
      toast.error('Export failed');
    }
  };

  if (summaryQ.isLoading) return <TableSkeleton rows={6} />;
  const s = summaryQ.data;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Reports & Exports"
        subtitle="Revenue breakdowns, village dues analytics, and CSV downloads"
        actions={
          <SegmentedControl
            value={period}
            onChange={setPeriod}
            options={[
              { value: 'today', label: 'Today' },
              { value: 'week', label: 'Week' },
              { value: 'season', label: 'Season' },
            ]}
          />
        }
      />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card variant="flat" className="rounded-[24px] border border-border/60">
          <CardHeader><CardTitle className="text-lg">Daily Income Trend</CardTitle></CardHeader>
          <CardContent className="h-[280px]">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={s?.daily_income ?? []}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.25} />
                <XAxis dataKey="date" fontSize={11} />
                <YAxis fontSize={11} tickFormatter={(v) => `₹${Math.round(v / 1000)}k`} />
                <Tooltip formatter={(v: number) => formatINR(v)} />
                <Line type="monotone" dataKey="income" stroke="#2d5e3a" strokeWidth={3} dot={{ r: 4 }} />
              </LineChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card variant="flat" className="rounded-[24px] border border-border/60">
          <CardHeader><CardTitle className="text-lg">Income by Service</CardTitle></CardHeader>
          <CardContent className="h-[280px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={s?.income_by_service ?? []}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.25} />
                <XAxis dataKey="service_name" fontSize={11} />
                <YAxis fontSize={11} tickFormatter={(v) => `₹${Math.round(v / 1000)}k`} />
                <Tooltip formatter={(v: number) => formatINR(v)} />
                <Bar dataKey="income" fill="#317873" radius={[8, 8, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>

      <Card variant="flat" className="rounded-[24px] border border-border/60 p-5 space-y-3">
        <h2 className="text-lg font-bold">CSV Exports</h2>
        <div className="flex flex-wrap gap-2">
          {['villages', 'farmers', 'fields', 'bookings', 'invoices', 'payments', 'expenses', 'machines'].map((ds) => (
            <Button key={ds} variant="flat" size="sm" className="gap-1.5 capitalize" onClick={() => void exportCsv(ds)}>
              <Download className="h-3.5 w-3.5 text-primary" /> {ds}.csv
            </Button>
          ))}
        </div>
        {(duesQ.data?.length ?? 0) > 0 && (
          <p className="text-xs text-muted-foreground pt-2">
            Active villages with dues: {duesQ.data!.length}
          </p>
        )}
      </Card>
    </div>
  );
}
