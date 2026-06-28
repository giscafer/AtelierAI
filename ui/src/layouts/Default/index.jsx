import { useEffect, useMemo } from 'react';
import { Link, Outlet, NavLink, useLocation } from 'react-router';
import { useTranslation } from 'react-i18next';
import { Home, Images, Info, Layers, Sparkles, WandSparkles, Wifi, WifiOff } from 'lucide-react';
import { ReadyState } from 'react-use-websocket';

import LanguageSwitcher from '@/components/LanguageSwitcher/index.jsx';
import { resolveSeoRoute } from '@/config/seoRoutes.js';
import { SITE_NAME, SITE_URL } from '@/config/site.js';
import { useWebSocketContext } from '@/contexts/WebSocketContext/index.jsx';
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
  const { readyState } = useWebSocketContext();
  const isConnected = readyState === ReadyState.OPEN;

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
    <div className="min-h-screen bg-background studio-grid">
      <div className="mx-auto flex min-h-screen max-w-7xl flex-col lg:flex-row">
        <aside className="border-b border-border bg-card/80 backdrop-blur-sm lg:w-64 lg:border-b-0 lg:border-r">
          <div className="flex h-full flex-col gap-6 p-5">
            <Link to="/" className="flex items-center gap-3 rounded-lg transition-colors hover:opacity-90">
              <img src={AppIconSVG} alt={t('common.brand')} className="h-12 w-14 rounded-lg p-1" />
              <div>
                <p className="font-serif text-xl font-semibold leading-tight">{t('common.brand')}</p>
                <p className="text-xs text-muted-foreground">{t('common.brandSubtitle')}</p>
              </div>
            </Link>

            <nav className="flex flex-row gap-1 overflow-x-auto lg:flex-col lg:overflow-visible">
              <p className="mb-1 hidden px-2 text-xs font-medium uppercase tracking-widest text-muted-foreground lg:block">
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

            <div className="mt-auto space-y-3 border-t border-border pt-4">
              <div className="flex items-center gap-2 px-2 text-xs text-muted-foreground">
                {isConnected ? (
                  <>
                    <Wifi className="h-3.5 w-3.5 text-emerald-600" />
                    <span>WebSocket</span>
                  </>
                ) : (
                  <>
                    <WifiOff className="h-3.5 w-3.5 text-amber-600" />
                    <span>{t('common.wsDisconnected')}</span>
                  </>
                )}
              </div>
              <LanguageSwitcher />
            </div>
          </div>
        </aside>

        <main key={location.pathname} className="flex-1 p-4 sm:p-6 lg:p-10">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
