import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';
import LanguageDetector from 'i18next-browser-languagedetector';

import en from './locales/en.json';
import zh from './locales/zh.json';

const resources = {
  en: { translation: en },
  zh: { translation: zh },
};

/** Prevent Chrome auto-translate from mutating the React DOM (breaks routing/render). */
function lockBrowserTranslate(language) {
  if (typeof document === 'undefined') return;
  const isZh = language?.startsWith('zh');
  document.documentElement.lang = isZh ? 'zh-CN' : 'en';
  document.documentElement.setAttribute('translate', 'no');
  document.documentElement.classList.add('notranslate');
  document.body?.setAttribute('translate', 'no');
  document.body?.classList.add('notranslate');
  document.getElementById('root')?.setAttribute('translate', 'no');
  document.getElementById('root')?.classList.add('notranslate');
}

i18n
  .use(LanguageDetector)
  .use(initReactI18next)
  .init({
    resources,
    fallbackLng: 'en',
    supportedLngs: ['en', 'zh'],
    nonExplicitSupportedLngs: true,
    load: 'languageOnly',
    interpolation: { escapeValue: false },
    detection: {
      order: ['localStorage', 'navigator'],
      caches: ['localStorage'],
      lookupLocalStorage: 'atelier-ai-lang',
    },
  });

i18n.on('languageChanged', lockBrowserTranslate);
i18n.on('initialized', () => lockBrowserTranslate(i18n.resolvedLanguage));

export default i18n;
