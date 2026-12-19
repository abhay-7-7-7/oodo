import { Suspense, lazy } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { Skeleton } from '@/components/ui';
import { ForbiddenPage, NotFoundPage, RequireRole } from '@/app/RouteGuards';
import { StaffShell } from '@/app/shells/StaffShell';
import { FarmerShell, OperatorShell } from '@/app/shells/MobileShells';
import { LoginPage } from '@/features/auth/LoginPage';
import { UiKitPage } from '@/features/kit/UiKitPage';
import { DashboardPage } from '@/features/dashboard/DashboardPage';
import { ActivityPage } from '@/features/activity/ActivityPage';
import { RouteFeedback } from '@/components/shared/RouteFeedback';
import { InboxPage } from '@/features/inbox/InboxPage';
import { BookingsPage } from '@/features/bookings/pages/BookingsPage';
import { BookingWizard } from '@/features/bookings/components/BookingWizard';
import { BookingQueuePage } from '@/features/bookings/pages/BookingQueuePage';

const DemoSplitPage = lazy(() =>
  import('@/features/demo/DemoSplitPage').then((m) => ({ default: m.DemoSplitPage })),
);
const MapPage = lazy(() =>
  import('@/features/map/pages/MapPage').then((m) => ({ default: m.MapPage })),
);
const BookingDetailPage = lazy(() =>
  import('@/features/bookings/pages/BookingDetailPage').then((m) => ({ default: m.BookingDetailPage })),
);
const SchedulerPage = lazy(() =>
  import('@/features/bookings/pages/SchedulerPage').then((m) => ({ default: m.SchedulerPage })),
);
const ReportsPage = lazy(() =>
  import('@/features/reports/ReportsPage').then((m) => ({ default: m.ReportsPage })),
);
const AgriPulseCommandPage = lazy(() =>
  import('@/features/agripulse/AgriPulseCommandPage').then((m) => ({ default: m.AgriPulseCommandPage })),
);
const AgriPulsePlanPage = lazy(() =>
  import('@/features/agripulse/AgriPulsePlanPage').then((m) => ({ default: m.AgriPulsePlanPage })),
);
const AgriPulseMaintenancePage = lazy(() =>
  import('@/features/agripulse/AgriPulseMaintenancePage').then((m) => ({
    default: m.AgriPulseMaintenancePage,
  })),
);
import { JobsPage } from '@/features/jobs/pages/JobsPage';
import { JobDetailPage } from '@/features/jobs/pages/JobDetailPage';
import { EvidenceReviewPage } from '@/features/fieldproof/EvidenceReviewPage';
import { FarmersPage } from '@/features/master/pages/FarmersPage';
import { FarmerDetailPage } from '@/features/master/pages/FarmerDetailPage';
import { GroupsPage } from '@/features/master/pages/GroupsPage';
import { VillagesPage } from '@/features/master/pages/VillagesPage';
import { OperatorsPage } from '@/features/master/pages/OperatorsPage';
import { MachinesPage } from '@/features/fleet/pages/MachinesPage';
import { MachineDetailPage } from '@/features/fleet/pages/MachineDetailPage';
import { BreakdownsPage } from '@/features/fleet/pages/BreakdownsPage';
import { SparePartsPage } from '@/features/fleet/pages/SparePartsPage';
import { FuelPage } from '@/features/fleet/pages/FuelPage';
import { ToolsPage } from '@/features/tools/ToolsPage';
import { DuesPage, InvoiceDetailPage, InvoicesPage } from '@/features/billing/pages/BillingPages';
import { FinancePage } from '@/features/finance/FinancePage';
import { PublicReportPage } from '@/features/reports/PublicReportPage';
import { PublicQueuePage } from '@/features/fairqueue/PublicQueuePage';
import { FairQueueConfigPage } from '@/features/fairqueue/FairQueueConfigPage';
import { FeatureDirectoryPage } from '@/features/system/FeatureDirectoryPage';
import {
  AgriPulseRainfallPage,
  AgriPulseRulesPage,
  AgriPulseSettingsPage,
} from '@/features/agripulse/AgriPulseDataPages';
import {
  AuditLogPage,
  GeoSettingsPage,
  NotificationsPage,
  ServicesPage,
  SettingsPage,
} from '@/features/system/SystemPages';
import {
  OperatorEarningsPage,
  OperatorFuelPage,
  OperatorJobFlowPage,
  OperatorProfilePage,
  OperatorTodayPage,
} from '@/features/operator/OperatorPages';
import {
  FarmerBillsPage,
  FarmerBookingsPage,
  FarmerBookPage,
  FarmerHomePage,
  FarmerMorePage,
  FarmerToolsPage,
} from '@/features/farmer/FarmerPages';

function LazyRoute({ children }: { children: React.ReactNode }) {
  return <Suspense fallback={<Skeleton className="h-96 w-full rounded-3xl" />}>{children}</Suspense>;
}

export function AppRoutes() {
  return (
    <>
      <RouteFeedback />
      <Routes>
      {/* Public Routes */}
      <Route path="/login" element={<LoginPage />} />
      <Route path="/r/:token" element={<PublicReportPage />} />
      <Route path="/queue" element={<PublicQueuePage />} />
      <Route path="/__kit" element={<UiKitPage />} />
      <Route path="/403" element={<ForbiddenPage />} />

      {/* Staff Shell (Owner / Manager / Mechanic) */}
      <Route element={<RequireRole allowed={['owner', 'manager', 'mechanic']} />}>
        <Route element={<StaffShell />}>
          {/* Admin-only pages */}
          <Route element={<RequireRole allowed={['owner', 'manager']} />}>
            <Route path="/" element={<DashboardPage />} />
            <Route path="/activity" element={<ActivityPage />} />
            <Route
              path="/demo"
              element={
                <Suspense fallback={<Skeleton className="h-96 w-full rounded-3xl" />}>
                  <DemoSplitPage />
                </Suspense>
              }
            />
            <Route path="/features" element={<FeatureDirectoryPage />} />
            <Route path="/agripulse" element={<LazyRoute><AgriPulseCommandPage /></LazyRoute>} />
            <Route path="/agripulse/plans" element={<LazyRoute><AgriPulsePlanPage /></LazyRoute>} />
            <Route path="/agripulse/plans/:id" element={<LazyRoute><AgriPulsePlanPage /></LazyRoute>} />
            <Route path="/agripulse/maintenance" element={<LazyRoute><AgriPulseMaintenancePage /></LazyRoute>} />
            <Route path="/agripulse/rainfall" element={<AgriPulseRainfallPage />} />
            <Route path="/agripulse/rules" element={<AgriPulseRulesPage />} />
            <Route path="/agripulse/settings" element={<AgriPulseSettingsPage />} />
            <Route path="/map" element={<LazyRoute><MapPage /></LazyRoute>} />
            <Route path="/inbox" element={<InboxPage />} />
            <Route path="/bookings" element={<BookingsPage />} />
            <Route path="/bookings/new" element={<BookingWizard />} />
            <Route path="/bookings/queue" element={<BookingQueuePage />} />
            <Route path="/fairqueue/config" element={<FairQueueConfigPage />} />
            <Route path="/bookings/:id" element={<LazyRoute><BookingDetailPage /></LazyRoute>} />
            <Route path="/schedule" element={<LazyRoute><SchedulerPage /></LazyRoute>} />
            <Route path="/jobs" element={<JobsPage />} />
            <Route path="/jobs/:id" element={<JobDetailPage />} />
            <Route path="/evidence/review" element={<EvidenceReviewPage />} />
            <Route path="/farmers" element={<FarmersPage />} />
            <Route path="/farmers/:id" element={<FarmerDetailPage />} />
            <Route path="/groups" element={<GroupsPage />} />
            <Route path="/villages" element={<VillagesPage />} />
            <Route path="/operators" element={<OperatorsPage />} />
            <Route path="/tools" element={<ToolsPage />} />
            <Route path="/billing" element={<InvoicesPage />} />
            <Route path="/billing/invoices/:id" element={<InvoiceDetailPage />} />
            <Route path="/dues" element={<DuesPage />} />
            <Route path="/finance" element={<FinancePage />} />
            <Route path="/reports" element={<LazyRoute><ReportsPage /></LazyRoute>} />
            <Route path="/notifications" element={<NotificationsPage />} />
            <Route path="/audit-log" element={<AuditLogPage />} />
            <Route path="/geo-settings" element={<GeoSettingsPage />} />
            <Route path="/services" element={<ServicesPage />} />
            <Route path="/settings" element={<SettingsPage />} />
          </Route>

          {/* Fleet routes accessible to Owner, Manager AND Mechanic */}
          <Route path="/fleet/machines" element={<MachinesPage />} />
          <Route path="/fleet/machines/:id" element={<MachineDetailPage />} />
          <Route path="/fleet/breakdowns" element={<BreakdownsPage />} />
          <Route path="/fleet/spare-parts" element={<SparePartsPage />} />
          <Route path="/fleet/fuel" element={<FuelPage />} />
        </Route>
      </Route>

      {/* Operator Mobile Shell */}
      <Route element={<RequireRole allowed={['operator']} />}>
        <Route path="/operator" element={<OperatorShell />}>
          <Route index element={<Navigate to="/operator/today" replace />} />
          <Route path="today" element={<OperatorTodayPage />} />
          <Route path="jobs" element={<OperatorTodayPage />} />
          <Route path="jobs/:id" element={<OperatorJobFlowPage />} />
          <Route path="fuel" element={<OperatorFuelPage />} />
          <Route path="earnings" element={<OperatorEarningsPage />} />
          <Route path="profile" element={<OperatorProfilePage />} />
        </Route>
      </Route>

      {/* Farmer Mobile Shell */}
      <Route element={<RequireRole allowed={['farmer']} />}>
        <Route path="/farmer" element={<FarmerShell />}>
          <Route index element={<Navigate to="/farmer/home" replace />} />
          <Route path="home" element={<FarmerHomePage />} />
          <Route path="book" element={<FarmerBookPage />} />
          <Route path="bookings" element={<FarmerBookingsPage />} />
          <Route path="bills" element={<FarmerBillsPage />} />
          <Route path="tools" element={<FarmerToolsPage />} />
          <Route path="more" element={<FarmerMorePage />} />
        </Route>
      </Route>

      <Route path="*" element={<NotFoundPage />} />
    </Routes>
    </>
  );
}
