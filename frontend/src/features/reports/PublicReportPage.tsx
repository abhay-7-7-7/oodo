import { useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useQuery } from '@tanstack/react-query';
import { Printer, Tractor } from 'lucide-react';
import {
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  ErrorState,
  StatTile,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui';
import { request } from '@/lib/api/client';
import type { PublicReportData } from '@/lib/api/types';
import { formatINR } from '@/lib/money';
import { formatDateTimeIST } from '@/lib/dates';
import { TableSkeleton } from '@/components/shared/LayoutHelpers';

export function PublicReportPage() {
  const { token = '' } = useParams();
  const { t } = useTranslation();

  const reportQ = useQuery({
    queryKey: ['public-report', token],
    queryFn: () => request<PublicReportData>(`/public/reports/${token}`, { skipAuth: true }),
    retry: false,
  });

  if (reportQ.isLoading) {
    return (
      <div className="max-w-4xl mx-auto p-6">
        <TableSkeleton rows={8} />
      </div>
    );
  }

  if (reportQ.isError || !reportQ.data) {
    return (
      <div className="min-h-screen flex items-center justify-center p-6 bg-background">
        <ErrorState title={t('publicReport.title')} message={t('publicReport.expired')} />
      </div>
    );
  }

  const r = reportQ.data;

  return (
    <div className="min-h-screen bg-background p-4 sm:p-8">
      <div className="max-w-5xl mx-auto space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-primary text-primary-foreground shadow-neu-raised-sm">
              <Tractor className="h-6 w-6" />
            </div>
            <div>
              <h1 className="text-2xl font-extrabold">{t('publicReport.title')}</h1>
              <p className="text-xs text-muted-foreground">
                {t('publicReport.readOnly')} · {t('publicReport.expiresAt', { date: formatDateTimeIST(r.expires_at) })}
              </p>
            </div>
          </div>
          <Button variant="flat" size="sm" className="gap-1.5 no-print" onClick={() => window.print()}>
            <Printer className="h-4 w-4" /> {t('common.print')}
          </Button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <StatTile label="Season Income" value={formatINR(r.summary.income)} tone="success" />
          <StatTile label="Outstanding Dues" value={formatINR(r.summary.outstanding_dues)} tone="warning" />
          <StatTile label="Fleet Utilisation" value={`${r.summary.utilisation_pct}%`} tone="primary" />
        </div>

        <Card variant="flat" className="rounded-[24px] border border-border/60 overflow-hidden print-flat">
          <CardHeader><CardTitle className="text-lg">Dues by Village</CardTitle></CardHeader>
          <CardContent className="p-0 overflow-x-auto">
            <Table variant="minimal">
              <TableHeader>
                <TableRow>
                  <TableHead>Village</TableHead>
                  <TableHead className="text-right">Open Invoices</TableHead>
                  <TableHead className="text-right">Total Dues</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {r.dues_by_village.map((v) => (
                  <TableRow key={v.village_id}>
                    <TableCell className="font-bold">{v.village_name}</TableCell>
                    <TableCell className="text-right tabular-nums">{v.invoice_count}</TableCell>
                    <TableCell className="text-right tabular-nums font-bold">{formatINR(v.dues_total)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
