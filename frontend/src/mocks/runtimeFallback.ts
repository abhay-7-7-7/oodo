const OFFLINE_DEMO_KEY = 'dharti_offline_demo';

let workerStarted = false;

export function isOfflineDemoFlagEnabled(): boolean {
  if (typeof window === 'undefined') return false;
  try {
    return window.localStorage.getItem(OFFLINE_DEMO_KEY) === 'true';
  } catch {
    return false;
  }
}

export function shouldUseMocks(): boolean {
  return import.meta.env.VITE_USE_MOCKS === 'true' || isOfflineDemoFlagEnabled();
}

export async function startMswWorkerIfNeeded(): Promise<void> {
  if (workerStarted || typeof window === 'undefined') return;
  if (typeof navigator === 'undefined' || !('serviceWorker' in navigator)) return;
  const { worker } = await import('./browser');
  await worker.start({
    onUnhandledRequest: 'bypass',
    serviceWorker: { url: '/mockServiceWorker.js' },
  });
  workerStarted = true;
}

export async function activateOfflineDemo(): Promise<void> {
  if (typeof window !== 'undefined') {
    window.localStorage.setItem(OFFLINE_DEMO_KEY, 'true');
  }
  await startMswWorkerIfNeeded();
}

export function deactivateOfflineDemo(): void {
  if (typeof window !== 'undefined') {
    window.localStorage.removeItem(OFFLINE_DEMO_KEY);
  }
}
