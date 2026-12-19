import * as React from 'react';
import {
  AlertTriangle,
  Check,
  ChevronLeft,
  ChevronRight,
  Inbox,
  RefreshCw,
} from 'lucide-react';
import { Badge, Button, Card } from 'gisketch-neumorphism';
import { cn } from '@/lib/utils';

// Stat Tile
export interface StatTileProps {
  label: string;
  value: string | number;
  subtext?: string;
  icon?: React.ReactNode;
  tone?: 'default' | 'primary' | 'success' | 'warning' | 'destructive' | 'info';
  className?: string;
  onClick?: () => void;
}

export function StatTile({
  label,
  value,
  subtext,
  icon,
  tone = 'default',
  className,
  onClick,
}: StatTileProps) {
  const toneClasses: Record<NonNullable<StatTileProps['tone']>, string> = {
    default: 'bg-secondary text-foreground',
    primary: 'bg-primary/12 text-primary',
    success: 'bg-success/12 text-success',
    warning: 'bg-warning/15 text-warning-dark dark:text-warning-light',
    destructive: 'bg-destructive/12 text-destructive',
    info: 'bg-info/12 text-info',
  };

  return (
    <Card
      variant={onClick ? 'interactive' : 'flat'}
      onClick={onClick}
      className={cn(
        'rounded-[22px] border border-border/60 p-4 sm:p-5 transition-all',
        onClick && 'cursor-pointer',
        className,
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 space-y-1">
          <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground truncate">
            {label}
          </p>
          <p className="text-2xl font-bold tracking-tight text-foreground tabular-nums truncate">
            {value}
          </p>
          {subtext && <p className="text-xs text-muted-foreground truncate">{subtext}</p>}
        </div>
        {icon && (
          <div
            className={cn(
              'flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl border border-border/60',
              toneClasses[tone],
            )}
          >
            {icon}
          </div>
        )}
      </div>
    </Card>
  );
}

// Empty State
export interface EmptyStateProps {
  title: string;
  description?: string;
  icon?: React.ReactNode;
  action?: React.ReactNode;
  className?: string;
}

export function EmptyState({ title, description, icon, action, className }: EmptyStateProps) {
  return (
    <div
      className={cn(
        'flex flex-col items-center justify-center rounded-[22px] border border-dashed border-border bg-muted/30 px-6 py-12 text-center',
        className,
      )}
    >
      <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-card text-muted-foreground shadow-neu-raised-sm border border-border/60">
        {icon ?? <Inbox className="h-6 w-6" />}
      </div>
      <h3 className="text-base font-bold text-foreground">{title}</h3>
      {description && <p className="mt-1 max-w-sm text-sm text-muted-foreground">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

// Error State
export interface ErrorStateProps {
  title?: string;
  message?: string;
  onRetry?: () => void;
  retryLabel?: string;
  className?: string;
}

export function ErrorState({
  title = 'Something went wrong',
  message = 'Unable to load data. Please try again.',
  onRetry,
  retryLabel = 'Retry',
  className,
}: ErrorStateProps) {
  return (
    <div
      role="alert"
      className={cn(
        'flex flex-col items-center justify-center rounded-[22px] border border-destructive/35 bg-destructive/5 px-6 py-10 text-center',
        className,
      )}
    >
      <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-destructive/15 text-destructive">
        <AlertTriangle className="h-6 w-6" />
      </div>
      <h3 className="text-base font-bold text-foreground">{title}</h3>
      <p className="mt-1 max-w-md text-sm text-muted-foreground">{message}</p>
      {onRetry && (
        <Button variant="flat" size="sm" className="mt-4 gap-2" onClick={onRetry}>
          <RefreshCw className="h-4 w-4" />
          {retryLabel}
        </Button>
      )}
    </div>
  );
}

// Pagination
export interface PaginationProps {
  total: number;
  limit: number;
  offset: number;
  onPageChange: (nextOffset: number) => void;
  className?: string;
}

export function Pagination({ total, limit, offset, onPageChange, className }: PaginationProps) {
  const from = total === 0 ? 0 : offset + 1;
  const to = Math.min(total, offset + limit);
  const canPrev = offset > 0;
  const canNext = offset + limit < total;

  return (
    <div className={cn('flex flex-wrap items-center justify-between gap-3 pt-2', className)}>
      <span className="text-xs font-medium text-muted-foreground tabular-nums">
        Showing {from}–{to} of {total}
      </span>
      <div className="flex items-center gap-2">
        <Button
          variant="flat"
          size="sm"
          disabled={!canPrev}
          onClick={() => onPageChange(Math.max(0, offset - limit))}
          className="gap-1"
        >
          <ChevronLeft className="h-4 w-4" />
          Prev
        </Button>
        <Button
          variant="flat"
          size="sm"
          disabled={!canNext}
          onClick={() => onPageChange(offset + limit)}
          className="gap-1"
        >
          Next
          <ChevronRight className="h-4 w-4" />
        </Button>
      </div>
    </div>
  );
}

// Segmented Control
export interface SegmentedOption<T extends string> {
  value: T;
  label: string;
  icon?: React.ReactNode;
}

export interface SegmentedControlProps<T extends string> {
  options: Array<SegmentedOption<T>>;
  value: T;
  onChange: (value: T) => void;
  className?: string;
  ariaLabel?: string;
}

export function SegmentedControl<T extends string>({
  options,
  value,
  onChange,
  className,
  ariaLabel,
}: SegmentedControlProps<T>) {
  return (
    <div
      role="tablist"
      aria-label={ariaLabel}
      className={cn(
        'inline-flex flex-wrap items-center gap-1 rounded-[16px] border border-border bg-muted/60 p-1 shadow-neu-pressed-sm',
        className,
      )}
    >
      {options.map((opt) => {
        const active = opt.value === value;
        return (
          <button
            key={opt.value}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onChange(opt.value)}
            className={cn(
              'inline-flex items-center gap-1.5 rounded-[12px] px-3 py-1.5 text-xs sm:text-sm font-semibold transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
              active
                ? 'border border-border/80 bg-card text-primary shadow-neu-raised-sm'
                : 'text-muted-foreground hover:text-foreground',
            )}
          >
            {opt.icon}
            <span>{opt.label}</span>
          </button>
        );
      })}
    </div>
  );
}

// Stepper
export interface StepItem {
  label: string;
  description?: string;
}

export function Stepper({
  steps,
  current,
  className,
}: {
  steps: StepItem[];
  current: number;
  className?: string;
}) {
  return (
    <ol className={cn('flex w-full items-center gap-2 overflow-x-auto pb-1', className)}>
      {steps.map((step, idx) => {
        const done = idx < current;
        const active = idx === current;
        return (
          <li key={step.label} className="flex flex-1 min-w-[78px] items-center gap-2">
            <div className="flex items-center gap-2 shrink-0">
              <span
                className={cn(
                  'flex h-7 w-7 items-center justify-center rounded-full text-xs font-bold border transition-colors',
                  done && 'border-primary bg-primary text-primary-foreground',
                  active && 'border-primary bg-card text-primary shadow-neu-raised-sm ring-2 ring-primary/25',
                  !done && !active && 'border-border bg-muted text-muted-foreground',
                )}
              >
                {done ? <Check className="h-3.5 w-3.5" /> : idx + 1}
              </span>
              <span
                className={cn(
                  'text-xs font-semibold whitespace-nowrap hidden sm:inline',
                  active ? 'text-primary' : done ? 'text-foreground' : 'text-muted-foreground',
                )}
              >
                {step.label}
              </span>
            </div>
            {idx < steps.length - 1 && (
              <div className={cn('h-[2px] flex-1 min-w-[12px] rounded-full', done ? 'bg-primary' : 'bg-border')} />
            )}
          </li>
        );
      })}
    </ol>
  );
}

// Timeline
export interface TimelineEvent {
  id: string;
  label: string;
  timestamp?: string;
  detail?: string;
  state: 'done' | 'current' | 'pending' | 'error';
}

export function Timeline({ events, className }: { events: TimelineEvent[]; className?: string }) {
  return (
    <ol className={cn('relative space-y-4 border-l-2 border-border pl-5 ml-2', className)}>
      {events.map((ev) => (
        <li key={ev.id} className="relative">
          <span
            className={cn(
              'absolute -left-[27px] top-1 flex h-3.5 w-3.5 items-center justify-center rounded-full border-2 border-background',
              ev.state === 'done' && 'bg-success',
              ev.state === 'current' && 'bg-primary ring-2 ring-primary/35',
              ev.state === 'pending' && 'bg-muted-foreground/40',
              ev.state === 'error' && 'bg-destructive',
            )}
          />
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <p className="text-sm font-semibold text-foreground">{ev.label}</p>
            {ev.timestamp && (
              <span className="text-xs text-muted-foreground tabular-nums">{ev.timestamp}</span>
            )}
          </div>
          {ev.detail && <p className="mt-0.5 text-xs text-muted-foreground">{ev.detail}</p>}
        </li>
      ))}
    </ol>
  );
}

// Accessible Status Badge with explicit text + semantic color
export function StatusBadge({
  status,
  label,
  className,
}: {
  status: string;
  label?: string;
  className?: string;
}) {
  const s = status.toLowerCase();
  let variant: 'default' | 'primary' | 'secondary' | 'destructive' | 'success' | 'warning' | 'outline' =
    'secondary';
  if (['verified', 'paid', 'available', 'resolved', 'received', 'confirmed', 'in_store', 'converted', 'sent'].includes(s)) {
    variant = 'success';
  } else if (['scheduled', 'in_progress', 'started', 'approved', 'out', 'rented', 'on_job'].includes(s)) {
    variant = 'primary';
  } else if (['requested', 'completed', 'partially_paid', 'in_service', 'filed', 'open', 'new', 'queued'].includes(s)) {
    variant = 'warning';
  } else if (['cancelled', 'broken', 'overdue', 'disputed', 'void', 'repair', 'failed', 'dismissed'].includes(s)) {
    variant = 'destructive';
  }

  return (
    <Badge
      variant={variant}
      className={cn('gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-semibold border border-current/15', className)}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current" aria-hidden="true" />
      <span>{label ?? status.replace(/_/g, ' ')}</span>
    </Badge>
  );
}
