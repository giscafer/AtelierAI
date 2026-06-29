import i18n from '@/i18n/index.js';

/** Map i18n / browser language to Firebase Auth locale (emails + reset pages). */
export function firebaseLocale(lang = i18n.language) {
  const raw = (lang || '').trim().replace('_', '-');
  if (!raw) return 'en';
  const lower = raw.toLowerCase();
  const primary = lower.split('-')[0];
  if (primary === 'zh') {
    if (lower === 'zh-tw' || lower === 'zh-hk' || lower === 'zh-hant') return 'zh-TW';
    return 'zh-CN';
  }
  if (primary === 'en') return 'en';
  return raw;
}
