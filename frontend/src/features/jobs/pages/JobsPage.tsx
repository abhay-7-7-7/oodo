import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  Card,
  EmptyState,
  StatusBadge,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui';
import { request, type Paginated } from '@/lib/api/client';
import type { Job, JobStatus } from '@/lib/api/types';
import { formatAcres } from '@/lib/money';
import { PageHeader, TableSkeleton } from '@/components/shared/LayoutHelpers';

const STATUSES: Array<'' | JobStatus> = ['', 'assigned', 'started', 'completed', 'confirmed', 'disputed', 'verified'];

export function JobsPage() {
  const navigate = useNavigate();
  const [status, setStatus] = useState<'' | JobStatus>('');

  const jobsQ = useQuery({
    queryKey: ['jobs', status],
    queryFn: () =>
      request<Paginated<Job>>('/jobs', { query: { status: status || undefined, limit: 50 } }),
  });

  return (
    <div className="space-y-5">
      <PageHeader title="Jobs" subtitle="Track active field execution, photos, downtimes, and farmer confirmations" />

      <Card variant="flat" className="rounded-[24px] p-4 border border-border/60 space-y-4 overflow-x-auto">
        <div className="flex flex-wrap gap-1.5">
          {STATUSES.map((st) => (
            <button
              key={st || 'all'}
              type="button"
              onClick={() => setStatus(st)}
              className={`rounded-full px-3 py-1 text-xs font-semibold border capitalize transition-all ${
                status === st
                  ? 'border-primary bg-primary text-primary-foreground shadow-neu-raised-sm'
                  : 'border-border bg-background text-muted-foreground hover:text-foreground'
              }`}
            >
              {st || 'All'}
            </button>
          ))}
        </div>

        {jobsQ.isLoading ? (
          <TableSkeleton rows={6} />
        ) : (jobsQ.data?.items.length ?? 0) === 0 ? (
          <EmptyState title="No jobs in this status" />
        ) : (
          <Table variant="minimal">
            <TableHeader>
              <TableRow>
                <TableHead>Service</TableHead>
                <TableHead>Farmer</TableHead>
                <TableHead>Village</TableHead>
                <TableHead>Machines</TableHead>
                <TableHead>Operator</TableHead>
                <TableHead className="text-right">Area</TableHead>
                <TableHead>Status</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {jobsQ.data!.items.map((j) => (
                <TableRow key={j.id} variant="clickable" onClick={() => navigate(`/jobs/${j.id}`)}>
                  <TableCell className="font-bold">{j.service_name}</TableCell>
                  <TableCell>{j.farmer_name}</TableCell>
                  <TableCell>{j.village_name}</TableCell>
                  <TableCell className="font-mono text-xs">{j.machine_codes.join(', ')}</TableCell>
                  <TableCell>{j.operator_name ?? '—'}</TableCell>
                  <TableCell className="text-right tabular-nums">{formatAcres(j.area_done_acres ?? j.area_acres)}</TableCell>
                  <TableCell><StatusBadge status={j.status} /></TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Card>
    </div>
  );
}
