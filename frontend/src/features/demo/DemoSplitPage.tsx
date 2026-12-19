import { Suspense, lazy, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import {
  Activity,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  CloudRain,
  Compass,
  FastForward,
  ListOrdered,
  Play,
  RotateCcw,
  Smartphone,
  Sparkles,
  UserCheck,
} from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  ConfirmDialog,
  ErrorState,
  Input,
  Skeleton,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from '@/components/ui';
import { mutate, request, type Paginated } from '@/lib/api/client';
import type {
  AgriPulseOverviewResponse,
  Booking,
  FastForwardJobResponse,
  HealthResponse,
  ResetShowcaseResponse,
  TokenResponse,
} from '@/lib/api/types';
import { getScopedStorageKey, withFrameParam } from '@/lib/storageNamespace';
import { useUiStore } from '@/lib/stores/uiStore';
import { PageHeader } from '@/components/shared/LayoutHelpers';
import { LiveActivityFeed } from '@/features/activity/LiveActivityFeed';
import { BookingQueuePage } from '@/features/bookings/pages/BookingQueuePage';
import { BookingImpactView } from '@/features/bookings/components/BookingImpactView';
import { DataSourceChip } from '@/features/agripulse/DataSourceBanner';

const LazyGeoMap = lazy(() =>
  import('@/features/map/components/GeoMap').then((m) => ({ default: m.GeoMap })),
);

interface PersonaDef {
  id: string;
  name: string;
  roleLabel: string;
  phone: string;
  defaultPath: string;
}

const PERSONAS: PersonaDef[] = [
  { id: 'ramesh', name: 'Ramesh Patel', roleLabel: 'Farmer · Depalpur', phone: '+919826100001', defaultPath: '/farmer/home' },
  { id: 'sunita', name: 'Sunita Bai', roleLabel: 'Farmer · Gautampura', phone: '+919826100003', defaultPath: '/farmer/home' },
  { id: 'kailash', name: 'Kailash Verma', roleLabel: 'Sarpanch · Sanwer', phone: '+919826100002', defaultPath: '/farmer/home' },
  { id: 'mohan', name: 'Mohan Singh', roleLabel: 'Operator', phone: '+919826000001', defaultPath: '/operator/today' },
];

const DEMO_FRAME_NAME = 'demo_phone';

function formatElapsed(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

export function DemoSplitPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const offlineDemoActive = useUiStore((s) => s.offlineDemoActive);

  const [rightTab, setRightTab] = useState<'activity' | 'queue' | 'map' | 'impact' | 'agripulse'>('activity');
  const [mapLayer, setMapLayer] = useState<'fleet' | 'rain'>('fleet');
  const [activePersona, setActivePersona] = useState<string>('ramesh');
  const [iframePath, setIframePath] = useState<string>('/farmer/home');
  const [iframeNonce, setIframeNonce] = useState(1);
  const [selectedBookingId, setSelectedBookingId] = useState<string>('');
  const [presenterOpen, setPresenterOpen] = useState(true);
  const [completedSteps, setCompletedSteps] = useState<Record<string, boolean>>({});
  const [elapsedSec, setElapsedSec] = useState(0);
  const [resetOpen, setResetOpen] = useState(false);
  const [resetText, setResetText] = useState('');

  useEffect(() => {
    const id = window.setInterval(() => setElapsedSec((s) => s + 1), 1000);
    return () => window.clearInterval(id);
  }, []);

  const healthQ = useQuery({
    queryKey: ['health'],
    queryFn: () => request<HealthResponse>('/health', { skipAuth: true }),
    staleTime: 30_000,
    retry: 0,
  });

  const bookingsQ = useQuery({
    queryKey: ['bookings-demo-list'],
    queryFn: () => request<Paginated<Booking>>('/bookings?limit=25'),
  });

  const agriQ = useQuery({
    queryKey: ['agripulse', 'overview'],
    queryFn: () => request<AgriPulseOverviewResponse>('/agripulse/overview'),
  });

  const effectiveBookingId =
    selectedBookingId ||
    bookingsQ.data?.items.find((b) => b.status === 'requested')?.id ||
    bookingsQ.data?.items[0]?.id ||
    '';

  const loginPersonaMut = useMutation({
    mutationFn: async (opts: { persona: PersonaDef; targetPath?: string }) => {
      const resp = await mutate<TokenResponse>('/auth/otp/verify', 'POST', {
        phone: opts.persona.phone,
        otp: '123456',
      });
      if (typeof window !== 'undefined') {
        window.sessionStorage.setItem(
          getScopedStorageKey('dharti_access_token', `?frame=${DEMO_FRAME_NAME}`),
          resp.access_token,
        );
        window.sessionStorage.setItem(
          getScopedStorageKey('dharti_user', `?frame=${DEMO_FRAME_NAME}`),
          JSON.stringify(resp.user),
        );
      }
      return { persona: opts.persona, path: opts.targetPath ?? opts.persona.defaultPath };
    },
    onSuccess: ({ persona, path }) => {
      setActivePersona(persona.id);
      setIframePath(path);
      setIframeNonce((n) => n + 1);
      toast.success(`Phone logged in as ${persona.name}`);
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Persona login failed'),
  });

  const advance1dMut = useMutation({
    mutationFn: () => mutate('/agripulse/simulation/advance', 'POST', { days: 1 }),
    onSuccess: () => {
      toast.success('AgriPulse simulation advanced 1 day');
      void qc.invalidateQueries({ queryKey: ['agripulse'] });
      void qc.invalidateQueries({ queryKey: ['activity-feed'] });
      setCompletedSteps((s) => ({ ...s, agripulse: true }));
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Simulation advance failed'),
  });

  const burstMut = useMutation({
    mutationFn: () => mutate<{ created: number }>('/dev/demo/booking-burst', 'POST', { n: 1 }),
    onSuccess: () => {
      toast.success('Created live demo booking');
      void qc.invalidateQueries({ queryKey: ['bookings'] });
      void qc.invalidateQueries({ queryKey: ['bookings-demo-list'] });
      void qc.invalidateQueries({ queryKey: ['bookings-queue'] });
      void qc.invalidateQueries({ queryKey: ['activity-feed'] });
      setCompletedSteps((s) => ({ ...s, booking: true }));
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Booking creation failed'),
  });

  const fastForwardMut = useMutation({
    mutationFn: () =>
      mutate<FastForwardJobResponse>('/dev/demo/fast-forward-job', 'POST', {
        booking_id: effectiveBookingId,
        outcome: 'clean',
      }),
    onSuccess: (res) => {
      toast.success(`Job fast-forwarded (${res.job_status}${res.invoice_number ? ` · ${res.invoice_number}` : ''})`);
      void qc.invalidateQueries({ queryKey: ['bookings'] });
      void qc.invalidateQueries({ queryKey: ['bookings-queue'] });
      void qc.invalidateQueries({ queryKey: ['activity-feed'] });
      setCompletedSteps((s) => ({ ...s, fieldproof: true }));
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Fast-forward failed'),
  });

  const resetMut = useMutation({
    mutationFn: () =>
      mutate<ResetShowcaseResponse>('/dev/demo/reset-showcase', 'POST', { confirm: resetText.trim() }),
    onSuccess: () => {
      toast.success('Showcase dataset reset cleanly');
      setResetOpen(false);
      setResetText('');
      setCompletedSteps({});
      setElapsedSec(0);
      void qc.invalidateQueries();
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : 'Reset failed'),
  });

  const demoAllowed = Boolean(healthQ.data?.demo_tools) || offlineDemoActive;

  if (!healthQ.isLoading && !demoAllowed) {
    return (
      <ErrorState
        title="Demo Split Screen disabled"
        message="Enable DEMO_TOOLS=true on the backend (or switch to offline demo snapshot) to use /demo."
      />
    );
  }

  const iframeUrl = withFrameParam(iframePath, DEMO_FRAME_NAME);

  const goldenSteps = [
    {
      id: 'geo',
      title: '1. Fleet & GeoRoute (7 Villages + Muddy Track Avoidance)',
      showMe: () => {
        setMapLayer('fleet');
        setRightTab('map');
        setCompletedSteps((s) => ({ ...s, geo: true }));
      },
    },
    {
      id: 'booking',
      title: '2. Ramesh 12-Bigha Booking (0.30 factor = 3.60 ac)',
      showMe: () => {
        loginPersonaMut.mutate({ persona: PERSONAS[0]!, targetPath: '/farmer/book' });
        setCompletedSteps((s) => ({ ...s, booking: true }));
      },
      doIt: () => burstMut.mutate(),
    },
    {
      id: 'impact',
      title: '3. Ripple Impact + FairQueue FLIP Reorder',
      showMe: () => {
        setRightTab('impact');
        setCompletedSteps((s) => ({ ...s, impact: true }));
      },
    },
    {
      id: 'queue',
      title: '4. FairQueue Dispatch & Travel-Aware Check',
      showMe: () => {
        setRightTab('queue');
        setCompletedSteps((s) => ({ ...s, queue: true }));
      },
    },
    {
      id: 'agripulse',
      title: '5. AgriPulse Day 4 → Day 5 Monsoon 100mm Crossing',
      showMe: () => {
        setRightTab('agripulse');
      },
      doIt: () => advance1dMut.mutate(),
    },
    {
      id: 'fieldproof',
      title: '6. FieldProof Fast-Forward & Zero-GST Invoice',
      showMe: () => {
        loginPersonaMut.mutate({ persona: PERSONAS[1]!, targetPath: '/farmer/home' });
      },
      doIt: effectiveBookingId ? () => fastForwardMut.mutate() : undefined,
    },
  ];

  const doneCount = Object.values(completedSteps).filter(Boolean).length;

  return (
    <div className="space-y-4">
      <PageHeader
        title={t('demo.title')}
        subtitle={t('demo.subtitle')}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="secondary" className="gap-1 tabular-nums">
              <Clock className="h-3.5 w-3.5" /> {formatElapsed(elapsedSec)}
            </Badge>
            <Button
              size="sm"
              variant="flat"
              className="gap-1"
              onClick={() => setPresenterOpen((o) => !o)}
            >
              {presenterOpen ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
              {t('demo.goldenPath')} ({doneCount}/{goldenSteps.length})
            </Button>
            <Button
              size="sm"
              variant="destructive"
              className="gap-1.5"
              onClick={() => setResetOpen(true)}
            >
              <RotateCcw className="h-3.5 w-3.5" /> {t('demo.resetDemo')}
            </Button>
          </div>
        }
      />

      {/* Collapsible Presenter Checklist */}
      {presenterOpen && (
        <Card variant="flat" className="rounded-[22px] border border-primary/30 bg-primary/5 p-4 space-y-2.5">
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-2">
            {goldenSteps.map((st) => {
              const checked = Boolean(completedSteps[st.id]);
              return (
                <div
                  key={st.id}
                  className="flex flex-col justify-between gap-2 rounded-xl border border-border/60 bg-card/85 p-3 text-xs"
                >
                  <div className="flex items-start gap-2">
                    <button
                      type="button"
                      aria-label={`Toggle ${st.title}`}
                      onClick={() => setCompletedSteps((s) => ({ ...s, [st.id]: !s[st.id] }))}
                      className="mt-0.5 shrink-0"
                    >
                      <CheckCircle2
                        className={`h-4 w-4 ${checked ? 'text-success' : 'text-muted-foreground/40'}`}
                      />
                    </button>
                    <span className={`font-semibold ${checked ? 'line-through text-muted-foreground' : 'text-foreground'}`}>
                      {st.title}
                    </span>
                  </div>
                  <div className="flex items-center gap-1.5 pl-6">
                    <Button size="sm" variant="flat" className="h-7 px-2 text-[11px]" onClick={st.showMe}>
                      {t('demo.showMe')}
                    </Button>
                    {st.doIt && (
                      <Button size="sm" variant="primary" className="h-7 px-2 text-[11px] gap-1" onClick={st.doIt}>
                        <Play className="h-3 w-3" /> {t('demo.doItForMe')}
                      </Button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </Card>
      )}

      {/* Split Layout: Left Phone Frame | Right Staff Ripple Tabs */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        {/* Left: Persona Switcher + 390x800 Phone Frame */}
        <Card variant="flat" className="lg:col-span-5 xl:col-span-4 rounded-[26px] border border-border/60 p-4 space-y-3">
          <div className="space-y-1.5">
            <p className="text-xs font-bold uppercase text-muted-foreground flex items-center gap-1.5">
              <UserCheck className="h-3.5 w-3.5 text-primary" /> {t('demo.personaLabel')}
            </p>
            <div className="grid grid-cols-2 gap-1.5">
              {PERSONAS.map((p) => (
                <Button
                  key={p.id}
                  size="sm"
                  variant={activePersona === p.id ? 'primary' : 'flat'}
                  className="h-auto py-1.5 px-2.5 flex-col items-start text-left"
                  disabled={loginPersonaMut.isPending}
                  onClick={() => loginPersonaMut.mutate({ persona: p })}
                >
                  <span className="text-xs font-bold truncate w-full">{p.name}</span>
                  <span className="text-[10px] opacity-80 truncate w-full">{p.roleLabel}</span>
                </Button>
              ))}
            </div>
          </div>

          <div className="flex flex-wrap gap-1">
            {[
              { label: 'Home', path: '/farmer/home' },
              { label: 'Book', path: '/farmer/book' },
              { label: 'Requests', path: '/farmer/bookings' },
              { label: 'Bills', path: '/farmer/bills' },
              { label: 'Operator', path: '/operator/today' },
            ].map((nav) => (
              <Button
                key={nav.path}
                size="sm"
                variant={iframePath === nav.path ? 'pressed' : 'ghost'}
                className="h-7 px-2 text-[11px]"
                onClick={() => {
                  setIframePath(nav.path);
                  setIframeNonce((n) => n + 1);
                }}
              >
                {nav.label}
              </Button>
            ))}
          </div>

          <div className="mx-auto w-full max-w-[390px] rounded-[32px] border-4 border-foreground/15 bg-background shadow-neu-raised-lg overflow-hidden">
            <div className="flex items-center justify-between bg-muted/70 px-4 py-1.5 text-[10px] font-semibold text-muted-foreground border-b border-border/50">
              <span className="flex items-center gap-1">
                <Smartphone className="h-3 w-3" /> 390×800 · ?frame={DEMO_FRAME_NAME}
              </span>
              <span className="font-mono">{iframePath}</span>
            </div>
            <iframe
              key={`${iframeUrl}-${iframeNonce}`}
              title="Dharti Mobile Persona Preview"
              src={iframeUrl}
              className="w-full h-[640px] sm:h-[740px] bg-background border-0"
            />
          </div>
        </Card>

        {/* Right: Staff Ripple View */}
        <div className="lg:col-span-7 xl:col-span-8 space-y-3 min-w-0">
          <Tabs
            value={rightTab}
            onValueChange={(v) => setRightTab(v as typeof rightTab)}
            className="space-y-3"
          >
            <TabsList className="flex-wrap">
              <TabsTrigger value="activity" className="gap-1.5">
                <Activity className="h-3.5 w-3.5" /> Live Activity
              </TabsTrigger>
              <TabsTrigger value="queue" className="gap-1.5">
                <ListOrdered className="h-3.5 w-3.5" /> FairQueue
              </TabsTrigger>
              <TabsTrigger value="map" className="gap-1.5">
                <Compass className="h-3.5 w-3.5" /> Map
              </TabsTrigger>
              <TabsTrigger value="impact" className="gap-1.5">
                <Sparkles className="h-3.5 w-3.5" /> Impact
              </TabsTrigger>
              <TabsTrigger value="agripulse" className="gap-1.5">
                <CloudRain className="h-3.5 w-3.5" /> AgriPulse
              </TabsTrigger>
            </TabsList>

            <TabsContent value="activity">
              <LiveActivityFeed
                limit={30}
                onSelectBookingImpact={(id) => {
                  setSelectedBookingId(id);
                  setRightTab('impact');
                }}
              />
            </TabsContent>

            <TabsContent value="queue">
              <BookingQueuePage />
            </TabsContent>

            <TabsContent value="map" className="space-y-3">
              <div className="flex items-center gap-2">
                <Button
                  size="sm"
                  variant={mapLayer === 'fleet' ? 'primary' : 'flat'}
                  onClick={() => setMapLayer('fleet')}
                >
                  Fleet Layer
                </Button>
                <Button
                  size="sm"
                  variant={mapLayer === 'rain' ? 'primary' : 'flat'}
                  onClick={() => setMapLayer('rain')}
                >
                  Rain Layer
                </Button>
              </div>
              <Card variant="flat" className="rounded-[24px] overflow-hidden border border-border/60">
                <Suspense fallback={<Skeleton className="h-[520px] w-full" />}>
                  <LazyGeoMap key={mapLayer} height={520} initialLayer={mapLayer} />
                </Suspense>
              </Card>
            </TabsContent>

            <TabsContent value="impact" className="space-y-3">
              <div className="flex flex-wrap items-center gap-2">
                <select
                  aria-label="Select booking for impact analysis"
                  value={effectiveBookingId}
                  onChange={(e) => setSelectedBookingId(e.target.value)}
                  className="h-10 flex-1 min-w-[240px] rounded-xl bg-input px-3 text-sm"
                >
                  {(bookingsQ.data?.items ?? []).map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.farmer_name} · {b.service_name} · {b.village_name} ({b.status})
                    </option>
                  ))}
                </select>
                {effectiveBookingId && (
                  <Button
                    size="sm"
                    variant="flat"
                    className="gap-1.5"
                    disabled={fastForwardMut.isPending}
                    onClick={() => fastForwardMut.mutate()}
                  >
                    <FastForward className="h-3.5 w-3.5" /> Fast-forward clean job
                  </Button>
                )}
              </div>
              {effectiveBookingId && <BookingImpactView bookingId={effectiveBookingId} />}
            </TabsContent>

            <TabsContent value="agripulse">
              <Card variant="flat" className="rounded-[24px] border border-border/60 p-4 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <CloudRain className="h-5 w-5 text-info" />
                    <h2 className="text-base font-extrabold">AgriPulse Mini Panel</h2>
                    {agriQ.data && <DataSourceChip source={agriQ.data.data_source} />}
                  </div>
                  <div className="flex items-center gap-2">
                    {agriQ.data?.simulation.active && (
                      <Badge variant="primary" className="tabular-nums">
                        Sim Day {agriQ.data.simulation.sim_today}
                      </Badge>
                    )}
                    <Button
                      size="sm"
                      variant="primary"
                      disabled={advance1dMut.isPending}
                      onClick={() => advance1dMut.mutate()}
                    >
                      Advance 1 Day
                    </Button>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  {(agriQ.data?.villages ?? []).map((v) => (
                    <div
                      key={v.village_id}
                      className="rounded-xl border border-border/60 bg-background/60 p-3 flex items-center justify-between text-xs"
                    >
                      <div>
                        <p className="font-bold">{v.name}</p>
                        <p className="text-muted-foreground tabular-nums">
                          {v.cumulative_mm} / {v.threshold_mm} mm ({v.pct}%)
                        </p>
                      </div>
                      <Badge
                        variant={
                          v.status === 'crossed'
                            ? 'destructive'
                            : v.status === 'warning'
                              ? 'warning'
                              : 'secondary'
                        }
                      >
                        {v.status}
                      </Badge>
                    </div>
                  ))}
                </div>
              </Card>
            </TabsContent>
          </Tabs>
        </div>
      </div>

      {/* Reset Showcase Confirmation Dialog */}
      <ConfirmDialog
        open={resetOpen}
        onOpenChange={setResetOpen}
        title={t('demo.resetDemo')}
        description={t('demo.resetConfirmPrompt')}
        destructive
        onConfirm={() => resetMut.mutate()}
      >
        <Input
          aria-label="Confirmation phrase"
          value={resetText}
          onChange={(e) => setResetText(e.target.value)}
          placeholder="RESET"
        />
      </ConfirmDialog>
    </div>
  );
}
