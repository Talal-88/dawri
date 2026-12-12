import { useTranslation } from './useTranslation';

export function LanguageSwitch({ className = '' }: { className?: string }) {
  const { t, lang, setLang } = useTranslation();
  const other = lang === 'ar' ? 'en' : 'ar';
  return (
    <button
      type="button"
      onClick={() => setLang(other)}
      lang={other}
      aria-label={t('common.languageLabel')}
      className={`rounded-lg px-2 py-1 text-sm ring-1 ring-brand-100/50 hover:bg-brand-800 ${className}`}
    >
      {t('common.language')}
    </button>
  );
}
