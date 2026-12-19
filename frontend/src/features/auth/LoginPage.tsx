import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { zodResolver } from '@hookform/resolvers/zod';
import { toast } from 'sonner';
import { Languages, Moon, Phone, ShieldCheck, Sun, Tractor } from 'lucide-react';
import { ServerStatusBanner } from '@/components/shared/ServerStatusBanner';
import {
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  FormField,
  Input,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from '@/components/ui';
import { request } from '@/lib/api/client';
import type { TokenResponse } from '@/lib/api/types';
import { ApiError } from '@/lib/api/errors';
import { homeRouteForRole, useAuthStore } from '@/lib/stores/authStore';
import { useUiStore } from '@/lib/stores/uiStore';
import { normalizePhoneE164 } from '@/lib/format';

const staffSchema = z.object({
  email: z.string().email('Enter a valid email'),
  password: z.string().min(4, 'Password is required'),
});

type StaffForm = z.infer<typeof staffSchema>;

const DEV_OTP = import.meta.env.VITE_DEV_OTP || '123456';

export function LoginPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const setSession = useAuthStore((s) => s.setSession);
  const { theme, toggleTheme, language, toggleLanguage } = useUiStore();

  const [tab, setTab] = useState<'staff' | 'otp'>('staff');
  const [phone, setPhone] = useState('');
  const [otpSent, setOtpSent] = useState(false);
  const [otp, setOtp] = useState('');
  const [otpLoading, setOtpLoading] = useState(false);
  const [cooldown, setCooldown] = useState(0);
  const [staffLoading, setStaffLoading] = useState(false);

  const form = useForm<StaffForm>({
    resolver: zodResolver(staffSchema),
    defaultValues: { email: '', password: '' },
  });

  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = window.setInterval(() => setCooldown((c) => Math.max(0, c - 1)), 1000);
    return () => window.clearInterval(timer);
  }, [cooldown]);

  const handleStaffLogin = async (values: StaffForm) => {
    setStaffLoading(true);
    try {
      const res = await request<TokenResponse>('/auth/staff/login', {
        method: 'POST',
        body: values,
        skipAuth: true,
        skipUnauthorizedHandler: true,
      });
      setSession(res.access_token, res.user);
      toast.success(t('auth.loginSuccess', { name: res.user.name }));
      navigate(homeRouteForRole(res.user.role), { replace: true });
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : t('auth.invalidCredentials');
      toast.error(msg);
    } finally {
      setStaffLoading(false);
    }
  };

  const quickLogin = async (email: string) => {
    form.setValue('email', email);
    form.setValue('password', 'Passw0rd!');
    await handleStaffLogin({ email, password: 'Passw0rd!' });
  };

  const handleSendOtp = async () => {
    const normalized = normalizePhoneE164(phone);
    if (!normalized || normalized.length < 10) {
      toast.error('Please enter a valid 10-digit mobile number');
      return;
    }
    setOtpLoading(true);
    try {
      await request('/auth/otp/request', {
        method: 'POST',
        body: { phone: normalized },
        skipAuth: true,
        skipUnauthorizedHandler: true,
      });
      setOtpSent(true);
      setCooldown(30);
      toast.success(t('auth.otpSent', { phone: normalized }));
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : 'Failed to send OTP');
    } finally {
      setOtpLoading(false);
    }
  };

  const handleVerifyOtp = async (e?: React.FormEvent) => {
    e?.preventDefault();
    if (otp.trim().length !== 6) {
      toast.error('Enter the 6-digit OTP');
      return;
    }
    setOtpLoading(true);
    try {
      const normalized = normalizePhoneE164(phone);
      const res = await request<TokenResponse>('/auth/otp/verify', {
        method: 'POST',
        body: { phone: normalized, otp: otp.trim() },
        skipAuth: true,
        skipUnauthorizedHandler: true,
      });
      setSession(res.access_token, res.user);
      toast.success(t('auth.loginSuccess', { name: res.user.name }));
      navigate(homeRouteForRole(res.user.role), { replace: true });
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : t('auth.invalidOtp'));
    } finally {
      setOtpLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-background flex flex-col">
      <ServerStatusBanner />
      <div className="flex-1 flex flex-col justify-between p-4 sm:p-8">
      <header className="flex items-center justify-between max-w-5xl w-full mx-auto">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-primary text-primary-foreground shadow-neu-raised-sm">
            <Tractor className="h-6 w-6" />
          </div>
          <div>
            <p className="text-lg font-extrabold leading-tight text-foreground">{t('app.name')}</p>
            <p className="text-xs font-medium text-muted-foreground">{t('app.subtitle')}</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Button
            variant="flat"
            size="sm"
            onClick={toggleLanguage}
            aria-label={t('topbar.toggleLang')}
            className="gap-1.5"
          >
            <Languages className="h-4 w-4 text-primary" />
            <span className="font-semibold">{language === 'en' ? 'हिं' : 'EN'}</span>
          </Button>
          <Button
            variant="flat"
            size="icon"
            onClick={toggleTheme}
            aria-label={t('topbar.toggleTheme')}
          >
            {theme === 'dark' ? <Sun className="h-4 w-4 text-warning" /> : <Moon className="h-4 w-4 text-primary" />}
          </Button>
        </div>
      </header>

      <main className="flex-1 flex items-center justify-center py-6">
        <div className="w-full max-w-md space-y-4">
          <div className="text-center space-y-2">
            <div className="mx-auto w-full max-w-[260px] rounded-2xl border border-border/60 bg-card/60 p-2 shadow-neu-raised-sm">
              <svg
                viewBox="0 0 260 76"
                className="w-full h-auto"
                role="img"
                aria-label="Calm Indore farmland illustration"
              >
                <defs>
                  <linearGradient id="dhartiSky" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="hsl(var(--primary) / 0.14)" />
                    <stop offset="100%" stopColor="hsl(var(--background))" />
                  </linearGradient>
                </defs>
                <rect width="260" height="76" rx="12" fill="url(#dhartiSky)" />
                <circle cx="218" cy="20" r="10" fill="hsl(var(--warning) / 0.55)" />
                <path d="M0 54 Q65 36 135 50 T260 44 L260 76 L0 76 Z" fill="hsl(var(--primary) / 0.25)" />
                <path d="M0 60 Q90 48 180 60 T260 56 L260 76 L0 76 Z" fill="hsl(var(--primary) / 0.45)" />
                <path d="M35 66 Q130 56 235 68" stroke="hsl(var(--primary))" strokeWidth="1.5" strokeDasharray="4 4" fill="none" />
              </svg>
            </div>
            <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-foreground">
              {t('app.name')} · {t('app.subtitle')}
            </h1>
            <p className="text-sm font-semibold text-primary">{t('brand.tagline')}</p>
            <p className="text-xs text-muted-foreground">{t('app.tagline')}</p>
          </div>

          <Card variant="flat" className="rounded-[24px] border border-border/70 p-1">
            <CardHeader className="pb-3">
              <CardTitle className="text-lg">{t('auth.signIn')}</CardTitle>
              <CardDescription>
                {import.meta.env.VITE_USE_MOCKS === 'true'
                  ? 'Running in mock mode (MSW)'
                  : `API: ${import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1'}`}
              </CardDescription>
            </CardHeader>
            <CardContent>
              <Tabs value={tab} onValueChange={(v) => setTab(v as 'staff' | 'otp')}>
                <TabsList className="w-full grid grid-cols-2">
                  <TabsTrigger value="staff">{t('auth.staffTab')}</TabsTrigger>
                  <TabsTrigger value="otp">{t('auth.otpTab')}</TabsTrigger>
                </TabsList>

                <TabsContent value="staff">
                  <form onSubmit={form.handleSubmit(handleStaffLogin)} className="space-y-4">
                    <FormField
                      label={t('auth.email')}
                      htmlFor="staff-email"
                      required
                      error={form.formState.errors.email?.message}
                    >
                      <Input
                        id="staff-email"
                        type="email"
                        autoComplete="email"
                        placeholder="owner@dharti.test"
                        {...form.register('email')}
                      />
                    </FormField>
                    <FormField
                      label={t('auth.password')}
                      htmlFor="staff-password"
                      required
                      error={form.formState.errors.password?.message}
                    >
                      <Input
                        id="staff-password"
                        type="password"
                        autoComplete="current-password"
                        placeholder="••••••••"
                        {...form.register('password')}
                      />
                    </FormField>
                    <Button type="submit" variant="primary" className="w-full h-11" disabled={staffLoading}>
                      {staffLoading ? t('common.loading') : t('auth.signIn')}
                    </Button>
                  </form>

                  <div className="mt-5 pt-4 border-t border-border/70 space-y-2">
                    <p className="text-xs font-semibold text-muted-foreground">{t('auth.devQuickLogin')}</p>
                    <div className="grid grid-cols-3 gap-2">
                      <Button type="button" variant="flat" size="sm" onClick={() => void quickLogin('owner@dharti.test')}>
                        Owner
                      </Button>
                      <Button type="button" variant="flat" size="sm" onClick={() => void quickLogin('manager@dharti.test')}>
                        Manager
                      </Button>
                      <Button type="button" variant="flat" size="sm" onClick={() => void quickLogin('mechanic@dharti.test')}>
                        Mechanic
                      </Button>
                    </div>
                  </div>
                </TabsContent>

                <TabsContent value="otp" className="space-y-4">
                  <div className="flex items-center gap-2 rounded-xl border border-info/30 bg-info/10 px-3 py-2 text-xs font-semibold text-info">
                    <ShieldCheck className="h-4 w-4 shrink-0" />
                    <span>{t('auth.devOtpBanner', { otp: DEV_OTP })}</span>
                  </div>

                  {!otpSent ? (
                    <div className="space-y-4">
                      <FormField label={t('auth.phoneLabel')} htmlFor="otp-phone" required>
                        <div className="relative">
                          <Phone className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-muted-foreground" />
                          <Input
                            id="otp-phone"
                            type="tel"
                            inputMode="tel"
                            className="pl-9 h-11 tabular-nums"
                            placeholder={t('auth.phonePlaceholder')}
                            value={phone}
                            onChange={(e) => setPhone(e.target.value)}
                          />
                        </div>
                      </FormField>
                      <Button
                        type="button"
                        variant="primary"
                        className="w-full h-11"
                        disabled={otpLoading}
                        onClick={() => void handleSendOtp()}
                      >
                        {otpLoading ? t('common.loading') : t('auth.sendOtp')}
                      </Button>
                      <div className="grid grid-cols-2 gap-2 pt-2">
                        <Button
                          type="button"
                          variant="flat"
                          size="sm"
                          onClick={() => setPhone('+919826000001')}
                        >
                          Operator Demo
                        </Button>
                        <Button
                          type="button"
                          variant="flat"
                          size="sm"
                          onClick={() => setPhone('+919826100001')}
                        >
                          Farmer Demo
                        </Button>
                      </div>
                    </div>
                  ) : (
                    <form onSubmit={(e) => void handleVerifyOtp(e)} className="space-y-4">
                      <p className="text-xs text-muted-foreground">
                        {t('auth.otpSent', { phone: normalizePhoneE164(phone) })}
                      </p>
                      <FormField label={t('auth.otpLabel')} htmlFor="otp-code" required>
                        <Input
                          id="otp-code"
                          type="text"
                          inputMode="numeric"
                          maxLength={6}
                          autoFocus
                          className="h-12 text-center text-xl font-bold tracking-[0.4em] tabular-nums"
                          placeholder="123456"
                          value={otp}
                          onChange={(e) => setOtp(e.target.value.replace(/\D/g, '').slice(0, 6))}
                        />
                      </FormField>
                      <Button type="submit" variant="primary" className="w-full h-11" disabled={otpLoading}>
                        {otpLoading ? t('common.loading') : t('auth.verifyOtp')}
                      </Button>
                      <div className="flex items-center justify-between text-xs">
                        <button
                          type="button"
                          className="font-semibold text-muted-foreground hover:text-foreground underline-offset-4 hover:underline"
                          onClick={() => {
                            setOtpSent(false);
                            setOtp('');
                          }}
                        >
                          {t('auth.changePhone')}
                        </button>
                        <button
                          type="button"
                          disabled={cooldown > 0 || otpLoading}
                          onClick={() => void handleSendOtp()}
                          className="font-semibold text-primary disabled:text-muted-foreground"
                        >
                          {cooldown > 0 ? t('auth.resendIn', { seconds: cooldown }) : t('auth.resendOtp')}
                        </button>
                      </div>
                    </form>
                  )}
                </TabsContent>
              </Tabs>
            </CardContent>
          </Card>
        </div>
      </main>

      <footer className="text-center text-xs text-muted-foreground">
        Dharti Agri Rentals · Indore, Madhya Pradesh
      </footer>
      </div>
    </div>
  );
}
