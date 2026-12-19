import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import {
  CheckCircle2,
  ExternalLink,
  ShieldAlert,
  ShieldCheck,
  Sliders,
  TreePine,
} from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  FormField,
  Input,
  Progress,
} from '@/components/ui';
import { mutate, request } from '@/lib/api/client';
import type { FieldProofAnchor, FieldProofStats } from '@/lib/api/types';
import { shortHash } from '@/lib/fieldproof';
import { todayIST } from '@/lib/dates';
import { useAuthStore } from '@/lib/stores/authStore';

export function EvidenceIntegrityWidget() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const statsQ = useQuery({
    queryKey: ['fieldproof-stats'],
    queryFn: () => request<FieldProofStats>('/fieldproof/stats'),
  });
  const anchorQ = useQuery({
    queryKey: ['fieldproof-anchor'],
    queryFn: () => request<FieldProofAnchor>('/fieldproof/anchors'),
  });

  const [anchorVerifyResult, setAnchorVerifyResult] = useState<{
    valid: boolean;
    date: string;
    stored_root: string;
  } | null>(null);

  const computeMut = useMutation({
    mutationFn: () => mutate<FieldProofAnchor>(`/fieldproof/anchors/${todayIST()}/compute`, 'POST', {}),
    onSuccess: (anc) => {
      toast.success(`Anchor computed (${anc.leaf_count} leaves, root ${shortHash(anc.merkle_root)})`);
      void qc.invalidateQueries({ queryKey: ['fieldproof-anchor'] });
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Anchor compute failed'),
  });

  const verifyAnchorMut = useMutation({
    mutationFn: (date: string) =>
      request<{ date: string; stored_root: string; recomputed_root: string; valid: boolean }>(
        `/fieldproof/verify-anchor?date=${date}`,
      ),
    onSuccess: (res) => {
      setAnchorVerifyResult(res);
      if (res.valid) {
        toast.success(`Anchor ${res.date} verified: Merkle root matches!`);
      } else {
        toast.error(`Anchor ${res.date} MISMATCH detected!`);
      }
    },
  });

  const st = statsQ.data;
  const anc = anchorQ.data;
  const pct =
    st && st.chains_checked > 0 ? Math.round((st.chains_valid / st.chains_checked) * 100) : 100;
  const flaggedEntries = Object.entries(st?.flagged_by_code ?? {});
  const maxFlagCount = Math.max(1, ...flaggedEntries.map(([, c]) => c));

  return (
    <Card variant="flat" className="rounded-[24px] border border-border/60">
      <CardHeader className="pb-3 flex flex-row flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          {st && st.chains_valid < st.chains_checked ? (
            <ShieldAlert className="h-5 w-5 text-destructive" />
          ) : (
            <ShieldCheck className="h-5 w-5 text-success" />
          )}
          <CardTitle className="text-lg">Evidence Integrity (FieldProof)</CardTitle>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            size="sm"
            variant="flat"
            className="gap-1.5"
            onClick={() => navigate('/evidence/review')}
          >
            Review queue ({st?.review_queue_size ?? 0})
            <ExternalLink className="h-3.5 w-3.5" />
          </Button>
          <Button
            size="sm"
            variant="primary"
            className="gap-1.5"
            disabled={computeMut.isPending}
            onClick={() => computeMut.mutate()}
          >
            <TreePine className="h-3.5 w-3.5" />
            {t('fieldproof.computeAnchor')}
          </Button>
        </div>
      </CardHeader>
      <CardContent className="grid grid-cols-1 lg:grid-cols-3 gap-4 text-xs">
        {/* Chains verified % */}
        <div className="rounded-2xl bg-muted/40 p-3.5 space-y-2">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-muted-foreground">Chains Verified</span>
            <Badge variant={pct === 100 ? 'success' : 'destructive'}>{pct}%</Badge>
          </div>
          <p className="text-2xl font-extrabold tabular-nums">
            {st?.chains_valid ?? 0} / {st?.chains_checked ?? 0}
          </p>
          <Progress
            value={pct}
            aria-label="Evidence chains verified percentage"
            indicatorVariant={pct === 100 ? 'success' : 'warning'}
            className="h-2"
          />
          <p className="text-[11px] text-muted-foreground">
            Verified last 7d: <strong>{st?.jobs_verified_7d ?? 0}</strong> jobs
          </p>
        </div>

        {/* Flagged jobs by code */}
        <div className="rounded-2xl bg-muted/40 p-3.5 space-y-2">
          <span className="font-semibold text-muted-foreground block">Flags by Code</span>
          {flaggedEntries.length === 0 ? (
            <p className="text-muted-foreground">No flagged records this week.</p>
          ) : (
            <div className="space-y-1.5 max-h-28 overflow-y-auto">
              {flaggedEntries.map(([code, count]) => (
                <div key={code} className="space-y-0.5">
                  <div className="flex justify-between text-[11px] font-mono">
                    <span className="truncate">{code}</span>
                    <span className="font-bold">{count}</span>
                  </div>
                  <div className="h-1.5 w-full rounded-full bg-border overflow-hidden">
                    <div
                      className="h-full bg-warning rounded-full"
                      style={{ width: `${Math.round((count / maxFlagCount) * 100)}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Latest Anchor */}
        <div className="rounded-2xl bg-muted/40 p-3.5 space-y-2">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-muted-foreground">Latest Merkle Anchor</span>
            {anchorVerifyResult && (
              <Badge variant={anchorVerifyResult.valid ? 'success' : 'destructive'}>
                {anchorVerifyResult.valid ? 'Valid' : 'Broken'}
              </Badge>
            )}
          </div>
          {anc ? (
            <>
              <p className="font-bold text-sm">{anc.date}</p>
              <p className="font-mono text-[11px] text-muted-foreground">
                Root: {shortHash(anc.merkle_root)} ({anc.leaf_count} leaves)
              </p>
              <Button
                size="sm"
                variant="outline"
                className="w-full gap-1.5 mt-1"
                disabled={verifyAnchorMut.isPending}
                onClick={() => verifyAnchorMut.mutate(anc.date)}
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                {t('fieldproof.verifyAnchor')}
              </Button>
            </>
          ) : (
            <p className="text-muted-foreground">No daily anchor stored yet.</p>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

const SETTING_HELP: Record<string, { label: string; help: string; min: number; max: number }> = {
  area_vs_field_tolerance_pct: {
    label: 'Area vs Field Tolerance (%)',
    help: 'Flags AREA_VS_FIELD when reported acres differ from registered field acres beyond this %.',
    min: 1,
    max: 100,
  },
  area_vs_gps_tolerance_pct: {
    label: 'Area vs GPS Boundary Tolerance (%)',
    help: 'Warns above this % and escalates to critical at 30%.',
    min: 1,
    max: 100,
  },
  throughput_tolerance_pct: {
    label: 'Throughput Outlier Tolerance (%)',
    help: 'Flags THROUGHPUT_OUTLIER when acres/hour deviates from service norm.',
    min: 5,
    max: 200,
  },
  meter_gap_tolerance_hours: {
    label: 'Meter Gap Tolerance (h)',
    help: 'Flags METER_GAP if start_meter jumps from last verified end_meter.',
    min: 0,
    max: 50,
  },
  gps_radius_km: {
    label: 'GPS Field Radius (km)',
    help: 'Warns if work GPS exceeds this distance from field/village center (critical at 2×).',
    min: 0.2,
    max: 50,
  },
  gps_min_accuracy_m: {
    label: 'GPS Min Accuracy (m)',
    help: 'Flags GPS_LOW_ACCURACY when reported accuracy exceeds this threshold.',
    min: 5,
    max: 500,
  },
  clock_skew_minutes: {
    label: 'Clock Skew Tolerance (min)',
    help: 'Flags CLOCK_SKEW if client timestamp diverges from server clock.',
    min: 1,
    max: 240,
  },
  amend_window_minutes: {
    label: 'Operator Amend Window (min)',
    help: 'Minutes after completion during which the operator can amend without a manager.',
    min: 5,
    max: 1440,
  },
};

export function FieldProofSettingsSection() {
  const user = useAuthStore((s) => s.user);
  const qc = useQueryClient();

  const settingsQ = useQuery({
    queryKey: ['fieldproof-settings'],
    queryFn: () => request<Record<string, unknown>>('/fieldproof/settings'),
  });

  const [draft, setDraft] = useState<Record<string, string>>({});
  const [auditNote, setAuditNote] = useState('');

  useEffect(() => {
    if (settingsQ.data) {
      const next: Record<string, string> = {};
      for (const key of Object.keys(SETTING_HELP)) {
        if (settingsQ.data[key] != null) next[key] = String(settingsQ.data[key]);
      }
      setDraft(next);
    }
  }, [settingsQ.data]);

  const saveMut = useMutation({
    mutationFn: () => {
      const values: Record<string, number> = {};
      for (const [k, meta] of Object.entries(SETTING_HELP)) {
        const val = Number(draft[k]);
        if (!Number.isFinite(val) || val < meta.min || val > meta.max) {
          throw new Error(`${meta.label} must be between ${meta.min} and ${meta.max}`);
        }
        values[k] = val;
      }
      return mutate('/fieldproof/settings', 'PUT', { values, note: auditNote.trim() || undefined });
    },
    onSuccess: () => {
      toast.success('FieldProof thresholds saved & audited');
      setAuditNote('');
      void qc.invalidateQueries({ queryKey: ['fieldproof-settings'] });
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Save failed'),
  });

  const isOwner = user?.role === 'owner';

  return (
    <Card variant="flat" className="rounded-[24px] p-6 border border-border/60 space-y-4 text-sm">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Sliders className="h-4 w-4 text-primary" />
          <h2 className="text-base font-bold">FieldProof Verification Thresholds</h2>
        </div>
        {!isOwner && <Badge variant="outline">Owner read/write only</Badge>}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {Object.entries(SETTING_HELP).map(([key, meta]) => (
          <FormField key={key} label={meta.label}>
            <Input
              type="number"
              step="0.1"
              disabled={!isOwner}
              value={draft[key] ?? ''}
              onChange={(e) => setDraft((s) => ({ ...s, [key]: e.target.value }))}
            />
            <p className="text-[11px] text-muted-foreground mt-1">{meta.help}</p>
          </FormField>
        ))}
      </div>

      {isOwner && (
        <div className="flex flex-col sm:flex-row gap-2 pt-2">
          <Input
            value={auditNote}
            onChange={(e) => setAuditNote(e.target.value)}
            placeholder="Audit log note (optional, e.g. Monsoon GPS tolerance relaxed)"
            className="flex-1"
          />
          <Button
            variant="primary"
            disabled={saveMut.isPending}
            onClick={() => saveMut.mutate()}
          >
            {saveMut.isPending ? 'Saving...' : 'Save FieldProof Settings'}
          </Button>
        </div>
      )}
    </Card>
  );
}
