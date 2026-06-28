import { useEffect } from 'react';
import { Outlet, NavLink, useLocation } from 'react-router';
import { useTranslation } from 'react-i18next';
import { Home, Images, Info, Layers, Sparkles, Wifi, WifiOff } from 'lucide-react';
import { ReadyState } from 'react-use-websocket';

import LanguageSwitcher from '@/components/LanguageSwitcher/index.jsx';
import { useWebSocketContext } from '@/contexts/WebSocketContext/index.jsx';
import { cn } from '@/lib/utils';
import AppIconSVG from '@/Assets/logo.svg';

const NAV_ITEMS = [
  { to: '/', icon: Home, labelKey: 'nav.home', end: true },
  { to: '/lace-visual', icon: Sparkles, labelKey: 'nav.laceVisual' },
  { to: '/garment-three-view', icon: Layers, labelKey: 'nav.garmentThreeView' },
  { to: '/library', icon: Images, labelKey: 'nav.library' },
  { to: '/about', icon: Info, labelKey: 'nav.about' },
];

export default function AppLayout() {
  const { t, i18n } = useTranslation();
  const location = useLocation();
  const { readyState } = useWebSocketContext();
  const isConnected = readyState === ReadyState.OPEN;

  useEffect(() => {
    document.documentElement.lang = i18n.resolvedLanguage?.startsWith('zh') ? 'zh-CN' : 'en';
  }, [i18n.resolvedLanguage]);

  return (
    <div className="min-h-screen bg-background studio-grid">
      <div className="mx-auto flex min-h-screen max-w-7xl flex-col lg:flex-row">
        <aside className="border-b border-border bg-card/80 backdrop-blur-sm lg:w-64 lg:border-b-0 lg:border-r">
          <div className="flex h-full flex-col gap-6 p-5">
            <div className="flex items-center gap-3">
              <img src={AppIconSVG} alt="" className="h-10 w-10 rounded-lg border border-border bg-background p-1" />
              <div>
                <p className="font-serif text-xl font-semibold leading-tight">{t('common.brand')}</p>
                <p className="text-xs text-muted-foreground">{t('common.brandSubtitle')}</p>
              </div>
            </div>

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
