import { Link } from 'react-router';
import { useTranslation } from 'react-i18next';
import { Home, LogIn } from 'lucide-react';

import { Button } from '@/components/ui/button.jsx';

export default function NotFoundPage() {
  const { t } = useTranslation();

  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-6">
      <div className="w-full max-w-md space-y-6 rounded-xl border border-border bg-card p-8 text-center shadow-sm">
        <p className="font-serif text-6xl font-semibold text-muted-foreground/40">404</p>
        <div className="space-y-2">
          <h1 className="font-serif text-2xl font-semibold">{t('errors.notFoundTitle')}</h1>
          <p className="text-sm text-muted-foreground">{t('errors.notFoundBody')}</p>
        </div>
        <div className="flex flex-col gap-2 sm:flex-row sm:justify-center">
          <Button asChild variant="default">
            <Link to="/">
              <Home className="mr-2 h-4 w-4" />
              {t('errors.backHome')}
            </Link>
          </Button>
          <Button asChild variant="secondary">
            <Link to="/login">
              <LogIn className="mr-2 h-4 w-4" />
              {t('auth.signIn')}
            </Link>
          </Button>
        </div>
      </div>
    </div>
  );
}
