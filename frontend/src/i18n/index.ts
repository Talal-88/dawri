// Language setup: Arabic or English, remembered on the device, with the page direction.
import i18next from 'i18next';

import { ar } from './ar';
import { en } from './en';

export const LANGUAGES = ['en', 'ar'] as const;
export type Language = (typeof LANGUAGES)[number];

const STORAGE_KEY = 'dawri.lang';

function isLanguage(value: unknown): value is Language {
  return LANGUAGES.includes(value as Language);
}

export function detectLanguage(): Language {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (isLanguage(saved)) return saved;
  } catch {
    // Storage blocked: fall back to the browser language.
  }
  const preferred = navigator.languages?.length ? navigator.languages : [navigator.language];
  return preferred.some((lang) => lang?.toLowerCase().startsWith('ar')) ? 'ar' : 'en';
}

export function directionOf(lang: Language): 'rtl' | 'ltr' {
  return lang === 'ar' ? 'rtl' : 'ltr';
}

function applyToDocument(lang: Language): void {
  document.documentElement.lang = lang;
  document.documentElement.dir = directionOf(lang);
}

export const i18n = i18next.createInstance();

void i18n.init({
  resources: { en: { translation: en }, ar: { translation: ar } },
  lng: detectLanguage(),
  fallbackLng: 'en',
  supportedLngs: [...LANGUAGES],
  interpolation: { escapeValue: false }, // React already escapes text
  initAsync: false, // the texts are bundled, so the first render already has them
});
applyToDocument(currentLanguage());

i18n.on('languageChanged', (lang) => {
  if (!isLanguage(lang)) return;
  applyToDocument(lang);
  try {
    localStorage.setItem(STORAGE_KEY, lang);
  } catch {
    // Not remembered, but the page still switches.
  }
});

export function currentLanguage(): Language {
  return isLanguage(i18n.language) ? i18n.language : 'en';
}

export function setLanguage(lang: Language): void {
  void i18n.changeLanguage(lang);
}

export type TFunction = (key: string, options?: Record<string, unknown>) => string;

export const t: TFunction = (key, options) => i18n.t(key, options ?? {}) as string;

/** Texts in a fixed language, for places that show both languages at once. */
export function fixedT(lang: Language): TFunction {
  const fixed = i18n.getFixedT(lang);
  return (key, options) => fixed(key, options ?? {}) as string;
}
