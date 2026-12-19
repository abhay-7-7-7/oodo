import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { toast } from 'sonner';
import { TooltipProvider, Toaster } from '@/components/ui';
import { configureApiClient } from '@/lib/api/client';
import { useAuthStore } from '@/lib/stores/authStore';
import { ErrorBoundary } from '@/components/shared/ErrorBoundary';
import i18n from '@/lib/i18n';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 20_000,
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

let unauthorizedHandled = false;

configureApiClient({
  getToken: () => useAuthStore.getState().token,
  onUnauthorized: () => {
    if (unauthorizedHandled) return;
    const { isAuthenticated, clearSession } = useAuthStore.getState();
    if (!isAuthenticated) return;
    unauthorizedHandled = true;
    clearSession();
    toast.error(i18n.t('auth.sessionExpired'));
    window.setTimeout(() => {
      unauthorizedHandled = false;
    }, 1500);
    if (window.location.pathname !== '/login') {
      window.location.assign('/login');
    }
  },
});

export function AppProviders({ children }: { children: React.ReactNode }) {
  return (
    <ErrorBoundary>
      <QueryClientProvider client={queryClient}>
        <TooltipProvider delayDuration={250}>
          {children}
          <Toaster />
        </TooltipProvider>
      </QueryClientProvider>
    </ErrorBoundary>
  );
}
