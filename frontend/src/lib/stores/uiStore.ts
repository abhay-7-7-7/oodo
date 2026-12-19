import { create } from 'zustand';
import i18n, { getInitialLanguage, persistLanguage, type AppLanguage } from '@/lib/i18n';
import { isOfflineDemoFlagEnabled } from '@/mocks/runtimeFallback';

export type ThemeMode = 'light' | 'dark';

const THEME_STORAGE_KEY = 'dharti_theme';

function getInitialTheme(): ThemeMode {
  if (typeof window === 'undefined') return 'light';
  const stored = window.localStorage.getItem(THEME_STORAGE_KEY);
  if (stored === 'light' || stored === 'dark') return stored;
  return 'light';
}

export function applyThemeToDom(theme: ThemeMode): void {
  if (typeof document === 'undefined') return;
  const root = document.documentElement;
  if (theme === 'dark') {
    root.classList.add('dark');
  } else {
    root.classList.remove('dark');
  }
}

interface UiState {
  theme: ThemeMode;
  language: AppLanguage;
  sidebarOpen: boolean;
  commandOpen: boolean;
  devDrawerOpen: boolean;
  selectedMapVillageId: string | null;
  impactBookingId: string | null;
  offlineDemoActive: boolean;
  serverUnreachable: boolean;
  toggleTheme: () => void;
  setTheme: (theme: ThemeMode) => void;
  toggleLanguage: () => void;
  setLanguage: (lang: AppLanguage) => void;
  setSidebarOpen: (open: boolean) => void;
  setCommandOpen: (open: boolean) => void;
  setDevDrawerOpen: (open: boolean) => void;
  setSelectedMapVillageId: (id: string | null) => void;
  setImpactBookingId: (id: string | null) => void;
  setOfflineDemoActive: (active: boolean) => void;
  setServerUnreachable: (unreachable: boolean) => void;
}

const initialTheme = getInitialTheme();
applyThemeToDom(initialTheme);

export const useUiStore = create<UiState>((set, get) => ({
  theme: initialTheme,
  language: getInitialLanguage(),
  sidebarOpen: true,
  commandOpen: false,
  devDrawerOpen: false,
  selectedMapVillageId: null,
  impactBookingId: null,
  offlineDemoActive: isOfflineDemoFlagEnabled(),
  serverUnreachable: false,

  toggleTheme: () => {
    const next: ThemeMode = get().theme === 'light' ? 'dark' : 'light';
    if (typeof window !== 'undefined') window.localStorage.setItem(THEME_STORAGE_KEY, next);
    applyThemeToDom(next);
    set({ theme: next });
  },

  setTheme: (theme) => {
    if (typeof window !== 'undefined') window.localStorage.setItem(THEME_STORAGE_KEY, theme);
    applyThemeToDom(theme);
    set({ theme });
  },

  toggleLanguage: () => {
    const next: AppLanguage = get().language === 'en' ? 'hi' : 'en';
    persistLanguage(next);
    void i18n.changeLanguage(next);
    set({ language: next });
  },

  setLanguage: (lang) => {
    persistLanguage(lang);
    void i18n.changeLanguage(lang);
    set({ language: lang });
  },

  setSidebarOpen: (open) => set({ sidebarOpen: open }),
  setCommandOpen: (open) => set({ commandOpen: open }),
  setDevDrawerOpen: (open) => set({ devDrawerOpen: open }),
  setSelectedMapVillageId: (id) => set({ selectedMapVillageId: id }),
  setImpactBookingId: (id) => set({ impactBookingId: id }),
  setOfflineDemoActive: (active) => set({ offlineDemoActive: active }),
  setServerUnreachable: (unreachable) => set({ serverUnreachable: unreachable }),
}));
