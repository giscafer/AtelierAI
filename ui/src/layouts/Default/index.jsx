import { useEffect, useMemo } from 'react';
import { Link, Outlet, NavLink, useLocation } from 'react-router';
import { useTranslation } from 'react-i18next';
import { Home, Images, Info, Layers, Sparkles, WandSparkles } from 'lucide-react';

import LanguageSwitcher from '@/components/LanguageSwitcher/index.jsx';
import SidebarUserMenu from '@/components/SidebarUserMenu/index.jsx';
import { resolveSeoRoute } from '@/config/seoRoutes.js';
import { SITE_NAME, SITE_URL } from '@/config/site.js';
import { usePageMeta } from '@/hooks/usePageMeta.js';
import { cn } from '@/lib/utils';
import AppIconSVG from '@/Assets/logo.svg';

const NAV_ITEMS = [
  { to: '/', icon: Home, labelKey: 'nav.home', end: true },
  { to: '/design-studio', icon: WandSparkles, labelKey: 'nav.designStudio' },
  { to: '/panorama-weaver', icon: Sparkles, labelKey: 'nav.panoramaWeaver' },
  { to: '/garment-three-view', icon: Layers, labelKey: 'nav.garmentThreeView' },
  { to: '/library', icon: Images, labelKey: 'nav.library' },
  { to: '/about', icon: Info, labelKey: 'nav.about' },
];

export default function AppLayout() {
  const { t, i18n } = useTranslation();
  const location = useLocation();

  const seoRoute = resolveSeoRoute(location.pathname);
  const seoKey = seoRoute.i18nKey;

  const jsonLd = useMemo(() => {
    const inLanguage = i18n.resolvedLanguage?.startsWith('zh') ? 'zh-CN' : 'en';

    if (seoKey === 'about') {
      return {
        '@context': 'https://schema.org',
        '@type': 'SoftwareApplication',
        name: SITE_NAME,
        applicationCategory: 'DesignApplication',
        operatingSystem: 'Web',
        url: SITE_URL,
        inLanguage,
        description: t('seo.about.description'),
        offers: { '@type': 'Offer', price: '0', priceCurrency: 'USD' },
      };
    }

    return {
      '@context': 'https://schema.org',
      '@type': 'WebSite',
      name: SITE_NAME,
      url: SITE_URL,
      inLanguage,
      description: t(`seo.${seoKey}.description`),
    };
  }, [seoKey, t, i18n.resolvedLanguage]);

  usePageMeta({
    title: t(`seo.${seoKey}.title`),
    description: t(`seo.${seoKey}.description`),
    keywords: t(`seo.${seoKey}.keywords`),
    path: seoRoute.canonicalPath,
    jsonLd,
  });

  useEffect(() => {
    document.documentElement.lang = i18n.resolvedLanguage?.startsWith('zh') ? 'zh-CN' : 'en';
  }, [i18n.resolvedLanguage]);

  return (
    <div className="flex h-dvh flex-col overflow-hidden bg-background studio-grid lg:flex-row">
      <div className="mx-auto flex h-full w-full max-w-7xl flex-col lg:flex-row">
        <aside className="flex shrink-0 flex-col border-b border-border bg-card/80 backdrop-blur-sm lg:h-full lg:w-64 lg:shrink-0 lg:border-b-0 lg:border-r">
          <div className="flex flex-col gap-5 p-4 lg:h-full lg:p-5">
            <div className="flex shrink-0 items-start justify-between gap-2">
              <Link to="/" className="flex min-w-0 flex-1 items-center gap-3 rounded-lg transition-opacity hover:opacity-90">
                <img src={AppIconSVG} alt={t('common.brand')} className="h-11 w-12 shrink-0 rounded-lg p-0.5" />
                <div className="min-w-0">
                  <p className="truncate font-serif text-lg font-semibold leading-tight">{t('common.brand')}</p>
                  <p className="truncate text-[11px] text-muted-foreground">{t('common.brandSubtitle')}</p>
                </div>
              </Link>
              <LanguageSwitcher compact className="shrink-0" />
            </div>

            <nav className="flex shrink-0 flex-row gap-1 overflow-x-auto lg:min-h-0 lg:flex-1 lg:flex-col lg:overflow-x-visible lg:overflow-y-auto">
              <p className="mb-1 hidden px-2 text-[10px] font-medium uppercase tracking-widest text-muted-foreground lg:block">
                {t('nav.main')}
              </p>
              {NAV_ITEMS.map(({ to, icon, labelKey, end }) => {
                const NavIcon = icon;
                return (
                  <NavLink
                    key={to}
                    to={to}
                    end={end}
                    className={({ isActive }) =>
                      cn(
                        'inline-flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition-colors whitespace-nowrap',
                        isActive
                          ? 'bg-primary text-primary-foreground shadow-sm'
                          : 'text-muted-foreground hover:bg-secondary hover:text-foreground',
                      )
                    }
                  >
                    <NavIcon className="h-4 w-4 shrink-0" />
                    {t(labelKey)}
                  </NavLink>
                );
              })}
            </nav>

            <div className="mt-auto shrink-0 border-t border-border/80 pt-4">
              <SidebarUserMenu />
            </div>
          </div>
        </aside>

        <main key={location.pathname} className="min-h-0 flex-1 overflow-y-auto p-4 sm:p-6 lg:p-10">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
