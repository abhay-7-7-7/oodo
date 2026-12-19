import { useState } from 'react';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useQuery } from '@tanstack/react-query';
import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  BarChart3,
  Bell,
  Building2,
  CalendarClock,
  CalendarDays,
  ChevronRight,
  ClipboardList,
  CloudRain,
  Cog,
  Compass,
  ExternalLink,
  FileText,
  Fuel,
  Globe2,
  History,
  Inbox,
  Languages,
  LayoutDashboard,
  LogOut,
  Map as MapIcon,
  Menu,
  Moon,
  Package,
  ReceiptIndianRupee,
  Search,
  Settings,
  ShieldAlert,
  SlidersHorizontal,
  Smartphone,
  Sparkles,
  Sun,
  Tractor,
  UserCog,
  Users,
  UsersRound,
  Wallet,
  Wrench,
} from 'lucide-react';
import {
  Avatar,
  AvatarFallback,
  Button,
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
  Sheet,
  SheetContent,
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupLabel,
  SidebarHeader,
} from '@/components/ui';
import { useAuthStore } from '@/lib/stores/authStore';
import { useUiStore } from '@/lib/stores/uiStore';
import { request, type Paginated } from '@/lib/api/client';
import type { AgriPulseOverviewResponse, HealthResponse, NotificationItem } from '@/lib/api/types';
import { initials } from '@/lib/format';
import { CommandPalette } from '@/components/shared/CommandPalette';
import { DevDemoDrawer } from '@/components/shared/DevDemoDrawer';
import { ServerStatusBanner } from '@/components/shared/ServerStatusBanner';
import { BookingImpactDrawer } from '@/features/bookings/components/BookingImpactDrawer';
import { cn } from '@/lib/utils';

interface NavItemDef {
  to: string;
  labelKey?: string;
  label?: string;
  icon: React.ReactNode;
  mechanicAllowed?: boolean;
  demoOnly?: boolean;
  end?: boolean;
  badgeKey?: 'agripulse_triggers';
}

interface NavGroupDef {
  labelKey?: string;
  label?: string;
  items: NavItemDef[];
}

const NAV_GROUPS: NavGroupDef[] = [
  {
    labelKey: 'nav.groups.overview',
    items: [
      { to: '/', labelKey: 'nav.dashboard', icon: <LayoutDashboard className="h-4 w-4" />, end: true },
      { to: '/activity', label: 'Live Activity', icon: <Activity className="h-4 w-4" /> },
      { to: '/demo', label: 'Demo Split Screen', icon: <Smartphone className="h-4 w-4" />, demoOnly: true },
      { to: '/features', label: 'All Features', icon: <Compass className="h-4 w-4" /> },
      { to: '/map', label: 'GeoRoute Map', icon: <MapIcon className="h-4 w-4" /> },
    ],
  },
  {
    label: 'AgriPulse',
    items: [
      {
        to: '/agripulse',
        label: 'Command center',
        icon: <CloudRain className="h-4 w-4" />,
        end: true,
        badgeKey: 'agripulse_triggers',
      },
      { to: '/agripulse/plans', label: 'Plans', icon: <Sparkles className="h-4 w-4" /> },
      { to: '/agripulse/maintenance', label: 'Maintenance', icon: <Wrench className="h-4 w-4" /> },
      { to: '/agripulse/rainfall', label: 'Rainfall', icon: <CloudRain className="h-4 w-4" /> },
      { to: '/agripulse/rules', label: 'Rules', icon: <ClipboardList className="h-4 w-4" /> },
      { to: '/agripulse/settings', label: 'Settings', icon: <SlidersHorizontal className="h-4 w-4" /> },
    ],
  },
  {
    label: 'GeoRoute & FairQueue',
    items: [
      { to: '/bookings/queue', label: 'FairQueue', icon: <ClipboardList className="h-4 w-4" /> },
      { to: '/fairqueue/config', label: 'FairQueue Config', icon: <SlidersHorizontal className="h-4 w-4" /> },
      { to: '/queue', label: 'Public Queue', icon: <ExternalLink className="h-4 w-4" /> },
      { to: '/geo-settings', label: 'GeoRoute Settings', icon: <Globe2 className="h-4 w-4" /> },
    ],
  },
  {
    labelKey: 'nav.groups.operations',
    items: [
      { to: '/inbox', labelKey: 'nav.inbox', icon: <Inbox className="h-4 w-4" /> },
      { to: '/bookings', labelKey: 'nav.bookings', icon: <CalendarDays className="h-4 w-4" />, end: true },
      { to: '/schedule', labelKey: 'nav.scheduler', icon: <CalendarClock className="h-4 w-4" /> },
      { to: '/jobs', labelKey: 'nav.jobs', icon: <Wrench className="h-4 w-4" /> },
      { to: '/evidence/review', label: 'Evidence Review', icon: <ShieldAlert className="h-4 w-4" /> },
    ],
  },
  {
    labelKey: 'nav.groups.people',
    items: [
      { to: '/farmers', labelKey: 'nav.farmers', icon: <Users className="h-4 w-4" /> },
      { to: '/groups', labelKey: 'nav.farmerGroups', icon: <UsersRound className="h-4 w-4" /> },
      { to: '/villages', labelKey: 'nav.villages', icon: <Building2 className="h-4 w-4" /> },
      { to: '/operators', labelKey: 'nav.operators', icon: <UserCog className="h-4 w-4" /> },
    ],
  },
  {
    labelKey: 'nav.groups.fleet',
    items: [
      { to: '/fleet/machines', labelKey: 'nav.machines', icon: <Tractor className="h-4 w-4" />, mechanicAllowed: true },
      { to: '/fleet/breakdowns', labelKey: 'nav.breakdowns', icon: <AlertTriangle className="h-4 w-4" />, mechanicAllowed: true },
      { to: '/fleet/spare-parts', labelKey: 'nav.spareParts', icon: <Package className="h-4 w-4" />, mechanicAllowed: true },
      { to: '/fleet/fuel', labelKey: 'nav.fuel', icon: <Fuel className="h-4 w-4" />, mechanicAllowed: true },
    ],
  },
  {
    labelKey: 'nav.groups.tools',
    items: [{ to: '/tools', labelKey: 'nav.tools', icon: <Cog className="h-4 w-4" /> }],
  },
  {
    labelKey: 'nav.groups.money',
    items: [
      { to: '/billing', labelKey: 'nav.billing', icon: <FileText className="h-4 w-4" /> },
      { to: '/dues', labelKey: 'nav.dues', icon: <ReceiptIndianRupee className="h-4 w-4" /> },
      { to: '/finance', labelKey: 'nav.finance', icon: <Wallet className="h-4 w-4" /> },
      { to: '/reports', labelKey: 'nav.reports', icon: <BarChart3 className="h-4 w-4" /> },
    ],
  },
  {
    labelKey: 'nav.groups.system',
    items: [
      { to: '/notifications', labelKey: 'nav.notifications', icon: <Bell className="h-4 w-4" /> },
      { to: '/audit-log', labelKey: 'nav.auditLog', icon: <History className="h-4 w-4" /> },
      { to: '/services', labelKey: 'nav.services', icon: <Settings className="h-4 w-4" /> },
      { to: '/settings', labelKey: 'nav.settings', icon: <ShieldAlert className="h-4 w-4" /> },
    ],
  },
];

function SidebarNavContent({ onNavigate }: { onNavigate?: () => void }) {
  const { t } = useTranslation();
  const user = useAuthStore((s) => s.user);
  const offlineDemoActive = useUiStore((s) => s.offlineDemoActive);
  const isMechanic = user?.role === 'mechanic';

  const healthQ = useQuery({
    queryKey: ['health'],
    queryFn: () => request<HealthResponse>('/health', { skipAuth: true }),
    staleTime: 60_000,
    retry: 0,
  });
  const showDemo = Boolean(healthQ.data?.demo_tools) || offlineDemoActive;

  const agriOverviewQ = useQuery({
    queryKey: ['agripulse', 'overview'],
    queryFn: () => request<AgriPulseOverviewResponse>('/agripulse/overview'),
    enabled: !isMechanic,
    refetchInterval: 60_000,
  });
  const openTriggersCount = agriOverviewQ.data?.open_triggers ?? 0;

  const groups = NAV_GROUPS.map((g) => ({
    ...g,
    items: g.items.filter(
      (i) => (!isMechanic || i.mechanicAllowed) && (!i.demoOnly || showDemo),
    ),
  })).filter((g) => g.items.length > 0);

  return (
    <SidebarContent className="space-y-4 py-3 px-2 overflow-y-auto">
      {groups.map((group) => {
        const groupLabel = group.label ?? (group.labelKey ? t(group.labelKey) : '');
        return (
          <SidebarGroup key={groupLabel} className="space-y-1 p-0">
            <SidebarGroupLabel className="px-3 text-[11px] font-bold uppercase tracking-wider text-muted-foreground">
              {groupLabel}
            </SidebarGroupLabel>
            <nav className="space-y-0.5" aria-label={groupLabel}>
              {group.items.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  onClick={onNavigate}
                  className={({ isActive }) =>
                    cn(
                      'flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm font-medium transition-all focus-visible:ring-2 focus-visible:ring-ring',
                      isActive
                        ? 'bg-card text-primary font-semibold shadow-neu-pressed-sm border border-border/80'
                        : 'text-foreground/85 hover:bg-muted/70 hover:text-foreground',
                    )
                  }
                >
                  <span className="shrink-0">{item.icon}</span>
                  <span className="truncate flex-1">{item.label ?? (item.labelKey ? t(item.labelKey) : '')}</span>
                  {item.badgeKey === 'agripulse_triggers' && openTriggersCount > 0 && (
                    <span className="rounded-full bg-warning px-1.5 py-0.5 text-[10px] font-bold text-warning-foreground tabular-nums">
                      {openTriggersCount}
                    </span>
                  )}
                </NavLink>
              ))}
            </nav>
          </SidebarGroup>
        );
      })}
    </SidebarContent>
  );
}

export function StaffShell() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const location = useLocation();
  const user = useAuthStore((s) => s.user);
  const clearSession = useAuthStore((s) => s.clearSession);
  const { theme, toggleTheme, language, toggleLanguage, setCommandOpen, setDevDrawerOpen } =
    useUiStore();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const isHome = location.pathname === '/';

  const handleBack = () => {
    if (window.history.length > 1) {
      navigate(-1);
    } else {
      navigate('/');
    }
  };

  const notifQ = useQuery({
    queryKey: ['notifications-badge'],
    queryFn: () => request<Paginated<NotificationItem>>('/notifications?limit=10'),
    staleTime: 60_000,
    enabled: user?.role !== 'mechanic',
  });

  const unreadCount = notifQ.data?.total ?? 0;

  const handleLogout = () => {
    clearSession();
    navigate('/login', { replace: true });
  };

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      {/* Desktop Sidebar */}
      <Sidebar variant="flat" className="hidden lg:flex w-64 shrink-0 border-r border-border/70 sticky top-0 h-screen">
        <SidebarHeader className="px-4 py-4 border-b border-border/60">
          <button
            type="button"
            onClick={() => navigate(user?.role === 'mechanic' ? '/fleet/machines' : '/')}
            className="flex items-center gap-3 text-left"
          >
            <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-primary text-primary-foreground shadow-neu-raised-sm shrink-0">
              <Tractor className="h-5 w-5" />
            </div>
            <div className="min-w-0">
              <p className="text-base font-extrabold leading-tight truncate">{t('app.name')}</p>
              <p className="text-[11px] font-medium text-muted-foreground truncate">
                {t('app.subtitle')}
              </p>
            </div>
          </button>
        </SidebarHeader>

        <SidebarNavContent />

        <SidebarFooter className="border-t border-border/60 p-3">
          {import.meta.env.DEV && (
            <Button
              variant="flat"
              size="sm"
              className="w-full justify-between text-xs text-muted-foreground"
              onClick={() => setDevDrawerOpen(true)}
            >
              <span>{t('common.devControls')}</span>
              <ChevronRight className="h-3.5 w-3.5" />
            </Button>
          )}
        </SidebarFooter>
      </Sidebar>

      {/* Mobile Drawer Navigation */}
      <Sheet open={mobileMenuOpen} onOpenChange={setMobileMenuOpen}>
        <SheetContent side="left" className="p-0 flex flex-col">
          <div className="px-5 py-4 border-b border-border flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-primary text-primary-foreground">
              <Tractor className="h-5 w-5" />
            </div>
            <span className="font-extrabold text-base">{t('app.name')}</span>
          </div>
          <div className="flex-1 overflow-y-auto px-2">
            <SidebarNavContent onNavigate={() => setMobileMenuOpen(false)} />
          </div>
        </SheetContent>
      </Sheet>

      {/* Main Content */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-3 border-b border-border/70 bg-background/95 px-4 sm:px-6 backdrop-blur-sm no-print">
          <div className="flex items-center gap-2 min-w-0 flex-1">
            <Button
              variant="flat"
              size="icon"
              className="lg:hidden shrink-0"
              aria-label="Open menu"
              onClick={() => setMobileMenuOpen(true)}
            >
              <Menu className="h-5 w-5" />
            </Button>

            {!isHome && (
              <Button
                variant="flat"
                size="sm"
                className="shrink-0 gap-1.5 px-2.5"
                aria-label="Go back"
                onClick={handleBack}
              >
                <ArrowLeft className="h-4 w-4 text-primary" />
                <span className="hidden sm:inline text-xs font-semibold">Back</span>
              </Button>
            )}

            {user?.role !== 'mechanic' && (
              <button
                type="button"
                onClick={() => setCommandOpen(true)}
                className="flex h-10 w-full max-w-md items-center justify-between gap-2 rounded-xl border border-border bg-input px-3.5 text-sm text-muted-foreground shadow-neu-pressed-sm hover:text-foreground transition-colors"
              >
                <span className="flex items-center gap-2 truncate">
                  <Search className="h-4 w-4 text-primary shrink-0" />
                  <span className="truncate">{t('topbar.searchHint')}</span>
                </span>
                <kbd className="hidden sm:inline-flex items-center rounded-md border border-border bg-card px-1.5 py-0.5 text-[10px] font-semibold">
                  ⌘K
                </kbd>
              </button>
            )}
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {import.meta.env.DEV && user?.role !== 'mechanic' && (
              <Button
                variant="flat"
                size="sm"
                className="hidden md:inline-flex gap-1.5 px-2.5 text-xs"
                onClick={() => setDevDrawerOpen(true)}
              >
                <Sparkles className="h-3.5 w-3.5 text-primary" />
                <span>Demo</span>
              </Button>
            )}
            {user?.role !== 'mechanic' && (
              <Button
                variant="flat"
                size="icon"
                aria-label={t('topbar.notifications')}
                onClick={() => navigate('/notifications')}
                className="relative"
              >
                <Bell className="h-4 w-4" />
                {unreadCount > 0 && (
                  <span className="absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-destructive px-1 text-[10px] font-bold text-destructive-foreground">
                    {unreadCount > 9 ? '9+' : unreadCount}
                  </span>
                )}
              </Button>
            )}

            <Button
              variant="flat"
              size="sm"
              onClick={toggleLanguage}
              aria-label={t('topbar.toggleLang')}
              className="gap-1.5 px-2.5"
            >
              <Languages className="h-4 w-4 text-primary" />
              <span className="font-bold text-xs">{language === 'en' ? 'हिं' : 'EN'}</span>
            </Button>

            <Button
              variant="flat"
              size="icon"
              onClick={toggleTheme}
              aria-label={t('topbar.toggleTheme')}
            >
              {theme === 'dark' ? (
                <Sun className="h-4 w-4 text-warning" />
              ) : (
                <Moon className="h-4 w-4 text-primary" />
              )}
            </Button>

            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <button
                  type="button"
                  aria-label={t('topbar.userMenu')}
                  className="flex items-center gap-2 rounded-full border border-border bg-card p-1 pr-3 shadow-neu-raised-sm hover:bg-muted/60 transition-colors"
                >
                  <Avatar size="sm">
                    <AvatarFallback className="text-xs font-bold bg-primary/15 text-primary">
                      {initials(user?.name)}
                    </AvatarFallback>
                  </Avatar>
                  <span className="hidden sm:inline max-w-[120px] truncate text-xs font-semibold">
                    {user?.name}
                  </span>
                </button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <DropdownMenuLabel>
                  <p className="font-bold text-foreground truncate">{user?.name}</p>
                  <p className="text-xs capitalize text-muted-foreground">
                    {user?.role ? t(`roles.${user.role}`) : ''}
                  </p>
                </DropdownMenuLabel>
                <DropdownMenuSeparator />
                <DropdownMenuItem onClick={() => navigate('/settings')}>
                  <Settings className="h-4 w-4" />
                  {t('nav.settings')}
                </DropdownMenuItem>
                <DropdownMenuItem onClick={() => navigate('/__kit')}>
                  <Cog className="h-4 w-4" />
                  {t('nav.uiKit')}
                </DropdownMenuItem>
                <DropdownMenuSeparator />
                <DropdownMenuItem onClick={handleLogout} className="text-destructive focus:text-destructive">
                  <LogOut className="h-4 w-4" />
                  {t('auth.signOut')}
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </header>

        <ServerStatusBanner />

        <main className="flex-1 p-4 sm:p-6 max-w-[1440px] w-full mx-auto">
          <Outlet />
        </main>
      </div>

      <CommandPalette />
      <DevDemoDrawer />
      <BookingImpactDrawer />
    </div>
  );
}
