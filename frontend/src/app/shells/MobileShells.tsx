import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import {
  ArrowLeft,
  CalendarPlus,
  ClipboardList,
  Cog,
  FileText,
  Fuel,
  Home,
  Languages,
  Moon,
  MoreHorizontal,
  Sun,
  Tractor,
  User,
  Wallet,
  Wifi,
  Wrench,
} from 'lucide-react';
import { Button } from '@/components/ui';
import { ServerStatusBanner } from '@/components/shared/ServerStatusBanner';
import { useUiStore } from '@/lib/stores/uiStore';
import { cn } from '@/lib/utils';

function MobileTopBar({ title, showOfflineSlot }: { title: string; showOfflineSlot?: boolean }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { theme, toggleTheme, language, toggleLanguage } = useUiStore();

  return (
    <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-2 border-b border-border/70 bg-background/95 px-4 backdrop-blur-sm">
      <div className="flex items-center gap-2 min-w-0">
        <Button
          variant="flat"
          size="icon-sm"
          aria-label="Go back"
          onClick={() => navigate(-1)}
          className="shrink-0"
        >
          <ArrowLeft className="h-4 w-4 text-primary" />
        </Button>
        <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-primary text-primary-foreground shrink-0">
          <Tractor className="h-4 w-4" />
        </div>
        <span className="font-bold text-base truncate">{title}</span>
      </div>
      <div className="flex items-center gap-1.5 shrink-0">
        {/* Seam slot for future offline sync indicator */}
        {showOfflineSlot && (
          <span
            className="hidden sm:inline-flex items-center gap-1 rounded-full border border-success/30 bg-success/10 px-2 py-0.5 text-[10px] font-semibold text-success"
            title={t('common.offlineSlot')}
          >
            <Wifi className="h-3 w-3" />
            {t('common.offlineSlot')}
          </span>
        )}
        <Button variant="flat" size="sm" onClick={toggleLanguage} className="h-9 px-2.5 text-xs font-bold">
          <Languages className="h-3.5 w-3.5 mr-1 text-primary" />
          {language === 'en' ? 'हिं' : 'EN'}
        </Button>
        <Button variant="flat" size="icon-sm" onClick={toggleTheme} aria-label={t('topbar.toggleTheme')}>
          {theme === 'dark' ? <Sun className="h-4 w-4 text-warning" /> : <Moon className="h-4 w-4 text-primary" />}
        </Button>
      </div>
    </header>
  );
}

export function OperatorShell() {
  const { t } = useTranslation();
  const tabs = [
    { to: '/operator/today', label: t('nav.opToday'), icon: <ClipboardList className="h-5 w-5" /> },
    { to: '/operator/jobs', label: t('nav.opJobs'), icon: <Wrench className="h-5 w-5" /> },
    { to: '/operator/fuel', label: t('nav.opFuel'), icon: <Fuel className="h-5 w-5" /> },
    { to: '/operator/earnings', label: t('nav.opEarnings'), icon: <Wallet className="h-5 w-5" /> },
    { to: '/operator/profile', label: t('nav.opProfile'), icon: <User className="h-5 w-5" /> },
  ];

  return (
    <div className="min-h-screen bg-background flex flex-col">
      <MobileTopBar title={`${t('app.name')} · ${t('roles.operator')}`} showOfflineSlot />
      <ServerStatusBanner />
      <main className="flex-1 px-4 py-4 pb-24 max-w-2xl w-full mx-auto">
        <Outlet />
      </main>
      <nav
        aria-label="Operator navigation"
        className="fixed bottom-0 inset-x-0 z-30 border-t border-border bg-card/95 backdrop-blur-sm shadow-neu-raised"
      >
        <div className="mx-auto grid max-w-2xl grid-cols-5 h-16">
          {tabs.map((tab) => (
            <NavLink
              key={tab.to}
              to={tab.to}
              className={({ isActive }) =>
                cn(
                  'flex flex-col items-center justify-center gap-0.5 text-[11px] font-semibold min-h-[44px] transition-colors',
                  isActive ? 'text-primary' : 'text-muted-foreground hover:text-foreground',
                )
              }
            >
              {tab.icon}
              <span className="truncate">{tab.label}</span>
            </NavLink>
          ))}
        </div>
      </nav>
    </div>
  );
}

export function FarmerShell() {
  const { t } = useTranslation();
  const tabs = [
    { to: '/farmer/home', label: t('nav.farmerHome'), icon: <Home className="h-5 w-5" /> },
    { to: '/farmer/book', label: t('nav.farmerBook'), icon: <CalendarPlus className="h-5 w-5" /> },
    { to: '/farmer/bookings', label: t('nav.farmerBookings'), icon: <ClipboardList className="h-5 w-5" /> },
    { to: '/farmer/bills', label: t('nav.farmerBills'), icon: <FileText className="h-5 w-5" /> },
    { to: '/farmer/tools', label: t('nav.farmerTools'), icon: <Cog className="h-5 w-5" /> },
    { to: '/farmer/more', label: t('nav.farmerMore'), icon: <MoreHorizontal className="h-5 w-5" /> },
  ];

  return (
    <div className="min-h-screen bg-background flex flex-col">
      <MobileTopBar title={`${t('app.name')} · ${t('roles.farmer')}`} />
      <ServerStatusBanner />
      <main className="flex-1 px-4 py-4 pb-24 max-w-2xl w-full mx-auto">
        <Outlet />
      </main>
      <nav
        aria-label="Farmer navigation"
        className="fixed bottom-0 inset-x-0 z-30 border-t border-border bg-card/95 backdrop-blur-sm shadow-neu-raised"
      >
        <div className="mx-auto grid max-w-2xl grid-cols-6 h-16">
          {tabs.map((tab) => (
            <NavLink
              key={tab.to}
              to={tab.to}
              className={({ isActive }) =>
                cn(
                  'flex flex-col items-center justify-center gap-0.5 text-[10px] font-semibold min-h-[44px] transition-colors',
                  isActive ? 'text-primary' : 'text-muted-foreground hover:text-foreground',
                )
              }
            >
              {tab.icon}
              <span className="truncate">{tab.label}</span>
            </NavLink>
          ))}
        </div>
      </nav>
    </div>
  );
}
