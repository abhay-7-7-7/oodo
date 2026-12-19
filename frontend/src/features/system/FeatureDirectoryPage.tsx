import { useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  BarChart3,
  Bell,
  Building2,
  CalendarClock,
  CalendarDays,
  ClipboardList,
  CloudRain,
  Cog,
  ExternalLink,
  FileText,
  Fuel,
  Globe2,
  History,
  Inbox,
  LayoutDashboard,
  Map as MapIcon,
  Package,
  ReceiptIndianRupee,
  Settings,
  ShieldAlert,
  SlidersHorizontal,
  Sparkles,
  Tractor,
  UserCog,
  Users,
  UsersRound,
  Wallet,
  Wrench,
} from 'lucide-react';
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from '@/components/ui';
import { PageHeader } from '@/components/shared/LayoutHelpers';
import { useUiStore } from '@/lib/stores/uiStore';

interface FeatureEntry {
  title: string;
  desc: string;
  to: string;
  icon: React.ReactNode;
  tag: string;
  external?: boolean;
}

const SECTIONS: Array<{ title: string; subtitle: string; items: FeatureEntry[] }> = [
  {
    title: 'AgriPulse (Weather & Capacity Intelligence)',
    subtitle: 'Rainfall simulation/Open-Meteo monitoring, trigger feed, capacity plans, and maintenance outlook',
    items: [
      {
        title: 'AgriPulse Command Center',
        desc: '7-village circular rain gauges, monsoon scenario controls, GeoMap rain layer & trigger feed',
        to: '/agripulse',
        icon: <CloudRain className="h-5 w-5 text-primary" />,
        tag: 'AgriPulse',
      },
      {
        title: 'Demand vs Capacity Plans',
        desc: 'Stacked demand vs capacity chart, What-If assumptions simulator, recommendations & outreach',
        to: '/agripulse/plans',
        icon: <Sparkles className="h-5 w-5 text-primary" />,
        tag: 'AgriPulse',
      },
      {
        title: 'Maintenance Outlook',
        desc: 'Rule-based service due tracking, 90d breakdowns, MTBF & insufficient-data honesty checks',
        to: '/agripulse/maintenance',
        icon: <Wrench className="h-5 w-5 text-warning" />,
        tag: 'AgriPulse',
      },
      {
        title: 'Rainfall & Forecasts',
        desc: 'Per-village observed + forecast charts, manual gauge logging & Open-Meteo sync',
        to: '/agripulse/rainfall',
        icon: <CloudRain className="h-5 w-5 text-info" />,
        tag: 'AgriPulse',
      },
      {
        title: 'Trigger Rules',
        desc: 'Rainfall cumulative/rolling thresholds & seasonal calendar rules',
        to: '/agripulse/rules',
        icon: <ClipboardList className="h-5 w-5 text-primary" />,
        tag: 'AgriPulse',
      },
      {
        title: 'AgriPulse Settings',
        desc: 'Provider selection, assumption defaults & Open-Meteo connectivity test',
        to: '/agripulse/settings',
        icon: <SlidersHorizontal className="h-5 w-5 text-primary" />,
        tag: 'AgriPulse',
      },
    ],
  },
  {
    title: 'GeoRoute (Travel-Aware Map & Scheduling)',
    subtitle: '7 static Indore villages + 1 depot, Dijkstra shortest paths, road factors & offline fallback',
    items: [
      {
        title: 'GeoRoute Live Map',
        desc: 'Layers for Demand, Dues, Fleet positions, Roads & Reachability + Day Replay + no-tiles fallback',
        to: '/map',
        icon: <MapIcon className="h-5 w-5 text-primary" />,
        tag: 'GeoRoute',
      },
      {
        title: 'GeoRoute Settings',
        desc: 'Roads admin (kachha condition factor), speed profiles, rain multiplier & matrix rebuild',
        to: '/geo-settings',
        icon: <Globe2 className="h-5 w-5 text-primary" />,
        tag: 'GeoRoute',
      },
      {
        title: 'Travel-Aware Scheduler',
        desc: 'Calendar board with nearest-machine ranking, feasibility dry-run & TRAVEL_INFEASIBLE alternatives',
        to: '/schedule',
        icon: <CalendarClock className="h-5 w-5 text-primary" />,
        tag: 'GeoRoute',
      },
    ],
  },
  {
    title: 'FairQueue (Explainable Priority Queue)',
    subtitle: 'IndexedMaxHeap ranking with U/W/F/G/D factor scores, starvation guard & owner overrides',
    items: [
      {
        title: 'FairQueue Dispatch Queue',
        desc: 'Ranked bookings, expandable "Why this order?" factor bars & Allocate Next dry-run preview',
        to: '/bookings/queue',
        icon: <ClipboardList className="h-5 w-5 text-info" />,
        tag: 'FairQueue',
      },
      {
        title: 'FairQueue Config & Overrides',
        desc: 'Edit scoring weights (must sum to 1.0), version history & manual pin_top/demote overrides',
        to: '/fairqueue/config',
        icon: <SlidersHorizontal className="h-5 w-5 text-info" />,
        tag: 'FairQueue',
      },
      {
        title: 'Public Queue Board (No Auth)',
        desc: 'Anonymised public dispatch board — zero farmer names, phone numbers, or amounts',
        to: '/queue',
        icon: <ExternalLink className="h-5 w-5 text-info" />,
        tag: 'Public',
      },
    ],
  },
  {
    title: 'Core Operations & Intake',
    subtitle: 'End-to-end request intake → booking → job execution → farmer verification',
    items: [
      {
        title: 'Dashboard',
        desc: 'KPI tiles, hero 7-village map, "Fleet at a glance" ring filter, dues chart & alerts',
        to: '/',
        icon: <LayoutDashboard className="h-5 w-5 text-success" />,
        tag: 'Overview',
      },
      {
        title: 'Inbox (Missed Calls / WhatsApp)',
        desc: 'Capture every inbound request and convert directly into bookings',
        to: '/inbox',
        icon: <Inbox className="h-5 w-5 text-success" />,
        tag: 'Intake',
      },
      {
        title: 'Bookings & Wizard',
        desc: 'All bookings with filters, status transitions, bulk group bookings & new booking wizard',
        to: '/bookings',
        icon: <CalendarDays className="h-5 w-5 text-success" />,
        tag: 'Operations',
      },
      {
        title: 'Jobs',
        desc: 'Meter readings, downtime tracking, photo proofs, farmer confirmation & dispute resolution',
        to: '/jobs',
        icon: <Wrench className="h-5 w-5 text-success" />,
        tag: 'Operations',
      },
      {
        title: 'FieldProof Evidence Review',
        desc: 'Audit critical FieldProof flags, disputed jobs, approve/adjust/reject billing & Merkle anchors',
        to: '/evidence/review',
        icon: <ShieldAlert className="h-5 w-5 text-destructive" />,
        tag: 'FieldProof',
      },
    ],
  },
  {
    title: 'Fleet, Tools & Maintenance',
    subtitle: '25 machines across yard & villages, 10 operators, 40 small tools & spare parts',
    items: [
      {
        title: 'Machines & Locations',
        desc: 'Fleet list, engine hours, service due status & machine location updates',
        to: '/fleet/machines',
        icon: <Tractor className="h-5 w-5 text-warning" />,
        tag: 'Fleet',
      },
      {
        title: 'Breakdowns',
        desc: 'Report breakdowns, auto-release affected bookings & notify farmers/mechanics',
        to: '/fleet/breakdowns',
        icon: <AlertTriangle className="h-5 w-5 text-destructive" />,
        tag: 'Fleet',
      },
      {
        title: 'Spare Parts',
        desc: 'Stock levels, reorder alerts & inventory adjustments',
        to: '/fleet/spare-parts',
        icon: <Package className="h-5 w-5 text-warning" />,
        tag: 'Fleet',
      },
      {
        title: 'Fuel Logs',
        desc: 'Diesel refills tied to machines and meter readings',
        to: '/fleet/fuel',
        icon: <Fuel className="h-5 w-5 text-warning" />,
        tag: 'Fleet',
      },
      {
        title: 'Small Tools (Sprayers & Pumps)',
        desc: 'Checkout with ₹1,000 refundable deposit, returns, late fees & damage deductions',
        to: '/tools',
        icon: <Cog className="h-5 w-5 text-warning" />,
        tag: 'Tools',
      },
    ],
  },
  {
    title: 'People, Billing & Finance',
    subtitle: 'Farmers, groups, bigha conversions, GST-free invoices & reports',
    items: [
      {
        title: 'Farmers',
        desc: 'Farmer directory, fields, area conversion (bigha/acre), history & ledger',
        to: '/farmers',
        icon: <Users className="h-5 w-5 text-primary" />,
        tag: 'Master',
      },
      {
        title: 'Farmer Groups',
        desc: 'Sarpanch groups with agreed per-service override rates',
        to: '/groups',
        icon: <UsersRound className="h-5 w-5 text-primary" />,
        tag: 'Master',
      },
      {
        title: 'Villages',
        desc: '7 Indore villages with bigha-to-acre factors and coordinates',
        to: '/villages',
        icon: <Building2 className="h-5 w-5 text-primary" />,
        tag: 'Master',
      },
      {
        title: 'Operators',
        desc: 'Skills, shifts, leaves, home village & completed-job payroll',
        to: '/operators',
        icon: <UserCog className="h-5 w-5 text-primary" />,
        tag: 'Master',
      },
      {
        title: 'Invoices & Billing',
        desc: 'Sequential DH-2026 invoices (0% GST), partial payments & promises',
        to: '/billing',
        icon: <FileText className="h-5 w-5 text-success" />,
        tag: 'Money',
      },
      {
        title: 'Dues & Collections',
        desc: 'Outstanding dues by farmer or village + FIFO payment allocation',
        to: '/dues',
        icon: <ReceiptIndianRupee className="h-5 w-5 text-success" />,
        tag: 'Money',
      },
      {
        title: 'Expenses, Loans & Subsidies',
        desc: 'Diesel/maintenance/payroll expenses, EMIs & subsidy claims',
        to: '/finance',
        icon: <Wallet className="h-5 w-5 text-success" />,
        tag: 'Money',
      },
      {
        title: 'Reports & CSV Exports',
        desc: 'Machine metrics, dues breakdown, shareable read-only report links & CSV downloads',
        to: '/reports',
        icon: <BarChart3 className="h-5 w-5 text-success" />,
        tag: 'Reports',
      },
    ],
  },
  {
    title: 'System & Developer Tools',
    subtitle: 'Logs, notifications, API contract docs & UI component gallery',
    items: [
      {
        title: 'Notifications',
        desc: 'Hindi farmer & mechanic alerts generated by mock sender & daily tasks',
        to: '/notifications',
        icon: <Bell className="h-5 w-5 text-muted-foreground" />,
        tag: 'System',
      },
      {
        title: 'Audit Log',
        desc: 'Append-only state change trail with actor, before/after JSON & reason',
        to: '/audit-log',
        icon: <History className="h-5 w-5 text-muted-foreground" />,
        tag: 'System',
      },
      {
        title: 'Services & Rates',
        desc: 'Configure hourly/acre/day rates and required machines',
        to: '/services',
        icon: <Settings className="h-5 w-5 text-muted-foreground" />,
        tag: 'System',
      },
      {
        title: 'Settings',
        desc: 'Account preferences, language toggle & role info',
        to: '/settings',
        icon: <ShieldAlert className="h-5 w-5 text-muted-foreground" />,
        tag: 'System',
      },
      {
        title: 'FastAPI Swagger Docs',
        desc: 'Interactive OpenAPI 3.1 explorer for all 119 backend endpoints (:8000/docs)',
        to: 'http://127.0.0.1:8000/docs',
        icon: <ExternalLink className="h-5 w-5 text-primary" />,
        tag: 'Backend',
        external: true,
      },
    ],
  },
];

export function FeatureDirectoryPage() {
  const navigate = useNavigate();
  const setDevDrawerOpen = useUiStore((s) => s.setDevDrawerOpen);

  return (
    <div className="space-y-6">
      <PageHeader
        title="All Features & Working Modules"
        subtitle="Quick directory to inspect GeoRoute, FairQueue, fleet operations, billing, and API docs"
        actions={
          <Button
            variant="primary"
            size="sm"
            className="gap-1.5"
            onClick={() => setDevDrawerOpen(true)}
          >
            <Sparkles className="h-4 w-4" />
            Open Demo Controls
          </Button>
        }
      />

      {SECTIONS.map((section) => (
        <section key={section.title} className="space-y-3">
          <div>
            <h2 className="text-lg font-extrabold text-foreground">{section.title}</h2>
            <p className="text-xs text-muted-foreground">{section.subtitle}</p>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {section.items.map((item) => (
              <Card
                key={item.to}
                variant="flat"
                className="rounded-[20px] border border-border/60 flex flex-col justify-between"
              >
                <CardHeader className="pb-2">
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-muted/70">
                      {item.icon}
                    </div>
                    <Badge variant="secondary">{item.tag}</Badge>
                  </div>
                  <CardTitle className="text-base pt-2">{item.title}</CardTitle>
                </CardHeader>
                <CardContent className="space-y-3 flex-1 flex flex-col justify-between">
                  <p className="text-xs text-muted-foreground">{item.desc}</p>
                  {item.external ? (
                    <a
                      href={item.to}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1.5 text-xs font-bold text-primary hover:underline"
                    >
                      Open in new tab <ArrowRight className="h-3.5 w-3.5" />
                    </a>
                  ) : (
                    <Button
                      variant="flat"
                      size="sm"
                      className="w-full justify-between"
                      onClick={() => navigate(item.to)}
                    >
                      <span>Open</span>
                      <ArrowRight className="h-3.5 w-3.5" />
                    </Button>
                  )}
                </CardContent>
              </Card>
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}
