import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { AlertTriangle, CloudRain, FlaskConical, Info, Pencil } from 'lucide-react';
import { Badge, Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui';
import { dataSourceBadgeMeta } from '@/lib/agripulse';

export function DataSourceChip({
  source,
  showAttribution = true,
}: {
  source: string;
  showAttribution?: boolean;
}) {
  const meta = dataSourceBadgeMeta(source);
  const Icon =
    meta.isSimulated ? FlaskConical : source === 'manual' ? Pencil : CloudRain;

  return (
    <div className="inline-flex flex-wrap items-center gap-2">
      <Badge variant={meta.variant} className="gap-1 text-[11px] font-bold">
        <Icon className="h-3 w-3" />
        {meta.label}
      </Badge>
      {showAttribution && meta.attribution && (
        <span className="text-[11px] text-muted-foreground">{meta.attribution}</span>
      )}
    </div>
  );
}

export function SimulatedBanner({ source }: { source: string }) {
  const { t } = useTranslation();
  const meta = dataSourceBadgeMeta(source);
  if (!meta.isSimulated) return null;

  return (
    <div
      role="status"
      className="rounded-2xl border border-warning/60 bg-warning/15 px-4 py-2.5 text-xs font-semibold text-warning-dark dark:text-warning-light flex items-center gap-2.5"
    >
      <AlertTriangle className="h-4 w-4 shrink-0" />
      <span>{t('agripulse.simulatedBanner')}</span>
    </div>
  );
}

export function EstimateAssumptionsBadge({
  assumptions,
}: {
  assumptions?: Record<string, unknown>;
}) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="inline-flex items-center gap-1 rounded-full border border-info/40 bg-info/10 px-2.5 py-0.5 text-[11px] font-semibold text-info hover:bg-info/20"
      >
        <Info className="h-3 w-3" />
        {t('agripulse.estimateBadge')}
      </button>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t('agripulse.estimateBadge')}</DialogTitle>
          </DialogHeader>
          <div className="space-y-3 text-xs">
            <p className="text-muted-foreground">
              AgriPulse demand and capacity figures come from transparent deterministic formulas using configurable assumptions — never black-box yield or failure predictions.
            </p>
            <div className="space-y-2 rounded-xl border border-border bg-muted/40 p-3">
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold">Adoption rate</span>
                <Badge variant="warning">{t('agripulse.assumptionBadge')}</Badge>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold">Daily demand spread (5-day profile)</span>
                <Badge variant="warning">{t('agripulse.assumptionBadge')}</Badge>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold">Fleet utilisation factor (0.7)</span>
                <Badge variant="warning">{t('agripulse.assumptionBadge')}</Badge>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold">Effective shift hours</span>
                <Badge variant="secondary">Operational config</Badge>
              </div>
              {assumptions && Object.keys(assumptions).length > 0 && (
                <pre className="mt-2 rounded bg-background/80 p-2 text-[10px] font-mono overflow-x-auto">
                  {JSON.stringify(assumptions, null, 2)}
                </pre>
              )}
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
