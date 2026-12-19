import { Navigate, Outlet, useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Compass, ShieldX } from 'lucide-react';
import { Button, Card } from '@/components/ui';
import { homeRouteForRole, useAuthStore, type UserRole } from '@/lib/stores/authStore';

export function RequireRole({ allowed, children }: { allowed: UserRole[]; children?: React.ReactNode }) {
  const { isAuthenticated, user } = useAuthStore();

  if (!isAuthenticated || !user) {
    return <Navigate to="/login" replace />;
  }

  if (!allowed.includes(user.role)) {
    return <Navigate to="/403" replace />;
  }

  return children ? <>{children}</> : <Outlet />;
}

export function ForbiddenPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const user = useAuthStore((s) => s.user);

  return (
    <div className="min-h-screen flex items-center justify-center bg-background p-6">
      <Card variant="flat" className="max-w-md w-full rounded-[24px] p-8 text-center space-y-4">
        <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-destructive/15 text-destructive">
          <ShieldX className="h-7 w-7" />
        </div>
        <h1 className="text-2xl font-bold">{t('brand.forbiddenTitle')}</h1>
        <p className="text-sm text-muted-foreground">{t('brand.forbiddenDesc')}</p>
        <Button
          variant="primary"
          onClick={() => navigate(user ? homeRouteForRole(user.role) : '/login', { replace: true })}
        >
          {t('brand.goDashboard')}
        </Button>
      </Card>
    </div>
  );
}

export function NotFoundPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const user = useAuthStore((s) => s.user);

  return (
    <div className="min-h-screen flex items-center justify-center bg-background p-6">
      <Card variant="flat" className="max-w-md w-full rounded-[24px] p-8 text-center space-y-4">
        <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-primary/15 text-primary">
          <Compass className="h-7 w-7" />
        </div>
        <h1 className="text-2xl font-bold">404 · {t('brand.notFoundTitle')}</h1>
        <p className="text-sm text-muted-foreground">{t('brand.notFoundDesc')}</p>
        <Button
          variant="primary"
          onClick={() => navigate(user ? homeRouteForRole(user.role) : '/login', { replace: true })}
        >
          {t('brand.goDashboard')}
        </Button>
      </Card>
    </div>
  );
}
