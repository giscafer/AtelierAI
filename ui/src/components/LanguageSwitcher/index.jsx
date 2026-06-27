import { useTranslation } from 'react-i18next';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  LanguageMenuItem,
  LanguageMenuTrigger,
} from '@/components/ui/dropdown-menu';

const LANGUAGES = [
  { code: 'en', labelKey: 'common.english' },
  { code: 'zh', labelKey: 'common.chinese' },
];

export default function LanguageSwitcher() {
  const { t, i18n } = useTranslation();
  const current = i18n.resolvedLanguage?.startsWith('zh') ? 'zh' : 'en';
  const currentLabel = current === 'zh' ? t('common.chinese') : t('common.english');

  return (
    <DropdownMenu>
      <LanguageMenuTrigger label={currentLabel} />
      <DropdownMenuContent align="end">
        <DropdownMenuLabel>{t('common.language')}</DropdownMenuLabel>
        <DropdownMenuSeparator />
        {LANGUAGES.map(({ code, labelKey }) => (
          <LanguageMenuItem
            key={code}
            active={current === code}
            onSelect={() => i18n.changeLanguage(code)}
          >
            {t(labelKey)}
          </LanguageMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
