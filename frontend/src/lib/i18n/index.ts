import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';
import { en } from './en';
import { hi } from './hi';

import { getScopedStorageKey } from '@/lib/storageNamespace';

export type AppLanguage = 'en' | 'hi';

const BASE_STORAGE_KEY = 'dharti_lang';

export function getInitialLanguage(): AppLanguage {
  if (typeof window === 'undefined') return 'en';
  const stored = window.localStorage.getItem(getScopedStorageKey(BASE_STORAGE_KEY));
  if (stored === 'en' || stored === 'hi') return stored;
  return 'en';
}

export function persistLanguage(lang: AppLanguage): void {
  if (typeof window !== 'undefined') {
    window.localStorage.setItem(getScopedStorageKey(BASE_STORAGE_KEY), lang);
    document.documentElement.lang = lang;
  }
}

void i18n.use(initReactI18next).init({
  resources: {
    en: { translation: en },
    hi: { translation: hi },
  },
  lng: getInitialLanguage(),
  fallbackLng: 'en',
  interpolation: {
    escapeValue: false,
  },
});

export default i18n;
