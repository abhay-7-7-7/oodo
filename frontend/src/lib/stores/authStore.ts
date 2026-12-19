import { create } from 'zustand';
import i18n, { persistLanguage, type AppLanguage } from '@/lib/i18n';
import { getScopedStorageKey } from '@/lib/storageNamespace';

export type UserRole = 'owner' | 'manager' | 'operator' | 'mechanic' | 'farmer';

export interface AuthUser {
  id: string;
  role: UserRole;
  name: string;
  phone?: string | null;
  email?: string | null;
  language?: string | null;
  is_active: boolean;
  operator_id?: string | null;
  farmer_id?: string | null;
  created_at?: string;
  updated_at?: string;
}

const TOKEN_STORAGE_KEY = 'dharti_access_token';
const USER_STORAGE_KEY = 'dharti_user';

interface StoredSession {
  token: string | null;
  user: AuthUser | null;
}

function tokenKey(): string {
  return getScopedStorageKey(TOKEN_STORAGE_KEY);
}

function userKey(): string {
  return getScopedStorageKey(USER_STORAGE_KEY);
}

function loadSession(): StoredSession {
  if (typeof window === 'undefined') return { token: null, user: null };
  try {
    const token = window.sessionStorage.getItem(tokenKey());
    const rawUser = window.sessionStorage.getItem(userKey());
    const user = rawUser ? (JSON.parse(rawUser) as AuthUser) : null;
    if (!token || !user) return { token: null, user: null };
    return { token, user };
  } catch {
    return { token: null, user: null };
  }
}

function saveSession(token: string | null, user: AuthUser | null): void {
  if (typeof window === 'undefined') return;
  try {
    if (token && user) {
      window.sessionStorage.setItem(tokenKey(), token);
      window.sessionStorage.setItem(userKey(), JSON.stringify(user));
    } else {
      window.sessionStorage.removeItem(tokenKey());
      window.sessionStorage.removeItem(userKey());
    }
  } catch {
    // ignore storage quota errors
  }
}

interface AuthState {
  token: string | null;
  user: AuthUser | null;
  isAuthenticated: boolean;
  setSession: (token: string, user: AuthUser) => void;
  setUser: (user: AuthUser) => void;
  clearSession: () => void;
}

const initial = loadSession();

export const useAuthStore = create<AuthState>((set) => ({
  token: initial.token,
  user: initial.user,
  isAuthenticated: Boolean(initial.token && initial.user),

  setSession: (token, user) => {
    saveSession(token, user);
    // Operators and farmers default to Hindi if no explicit user choice is saved yet.
    const savedLang = window.localStorage.getItem(getScopedStorageKey('dharti_lang'));
    if (!savedLang && (user.role === 'operator' || user.role === 'farmer')) {
      persistLanguage('hi');
      void i18n.changeLanguage('hi');
    } else if (!savedLang && (user.language === 'hi' || user.language === 'en')) {
      persistLanguage(user.language as AppLanguage);
      void i18n.changeLanguage(user.language);
    }
    set({ token, user, isAuthenticated: true });
  },

  setUser: (user) => {
    const token = useAuthStore.getState().token;
    saveSession(token, user);
    set({ user });
  },

  clearSession: () => {
    saveSession(null, null);
    set({ token: null, user: null, isAuthenticated: false });
  },
}));

export function isStaffRole(role: UserRole | undefined): boolean {
  return role === 'owner' || role === 'manager' || role === 'mechanic';
}

export function isAdminRole(role: UserRole | undefined): boolean {
  return role === 'owner' || role === 'manager';
}

export function homeRouteForRole(role: UserRole): string {
  switch (role) {
    case 'owner':
    case 'manager':
      return '/';
    case 'mechanic':
      return '/fleet/machines';
    case 'operator':
      return '/operator/today';
    case 'farmer':
      return '/farmer/home';
  }
}
