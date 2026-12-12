import { useCallback, useSyncExternalStore } from 'react';

import { type Language, type TFunction, currentLanguage, i18n, setLanguage } from './index';

function subscribe(onChange: () => void): () => void {
  i18n.on('languageChanged', onChange);
  return () => i18n.off('languageChanged', onChange);
}

/** The current language and a `t` that changes with it, so components re-render on a switch. */
export function useTranslation(): {
  t: TFunction;
  lang: Language;
  setLang: (lang: Language) => void;
} {
  const lang = useSyncExternalStore(subscribe, currentLanguage);
  // eslint-disable-next-line react-hooks/exhaustive-deps -- a new t for each language
  const t = useCallback<TFunction>((key, options) => i18n.t(key, options ?? {}) as string, [lang]);
  return { t, lang, setLang: setLanguage };
}
