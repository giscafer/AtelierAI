import { useTranslation } from 'react-i18next';
import { ChevronDown, Languages } from 'lucide-react';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  LanguageMenuItem,
  LanguageMenuTrigger,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import { cn } from '@/lib/utils';

const LANGUAGES = [
  { code: 'en', labelKey: 'common.english', short: 'EN' },
  { code: 'zh', labelKey: 'common.chinese', short: '中' },
];

export default function LanguageSwitcher({ compact = false, className }) {
  const { t, i18n } = useTranslation();
  const current = i18n.resolvedLanguage?.startsWith('zh') ? 'zh' : 'en';
  const currentLabel = current === 'zh' ? t('common.chinese') : t('common.english');
  const currentShort = LANGUAGES.find((l) => l.code === current)?.short ?? 'EN';

  if (compact) {
    return (
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <button
            type="button"
            title={t('common.language')}
            aria-label={t('common.language')}
            className={cn(
              'inline-flex h-8 w-8 items-center justify-center rounded-lg border border-border/80 bg-background/60 text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground',
              className,
            )}
          >
            <Languages className="h-4 w-4" />
            <span className="sr-only">{currentShort}</span>
          </button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="min-w-[8rem]">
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

  return (
    <DropdownMenu>
      <LanguageMenuTrigger label={currentLabel} className={className} />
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
