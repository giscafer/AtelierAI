import { isRouteErrorResponse, useRouteError, Link } from 'react-router';
import { useTranslation } from 'react-i18next';
import { Home, RefreshCw } from 'lucide-react';

import { Button } from '@/components/ui/button.jsx';
import NotFoundPage from '@/pages/NotFound/index.jsx';

export default function RouteError() {
  const error = useRouteError();
  const { t } = useTranslation();

  if (isRouteErrorResponse(error) && error.status === 404) {
    return <NotFoundPage />;
  }

  const message =
    isRouteErrorResponse(error)
      ? error.statusText || error.data
      : error instanceof Error
        ? error.message
        : null;

  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-6">
      <div className="w-full max-w-md space-y-6 rounded-xl border border-border bg-card p-8 text-center shadow-sm">
        <div className="space-y-2">
          <h1 className="font-serif text-2xl font-semibold">{t('errors.unexpectedTitle')}</h1>
          <p className="text-sm text-muted-foreground">{t('errors.unexpectedBody')}</p>
          {import.meta.env.DEV && message && (
            <p className="mt-3 break-all rounded-lg bg-muted px-3 py-2 text-left font-mono text-xs text-muted-foreground">
              {String(message)}
            </p>
          )}
        </div>
        <div className="flex flex-col gap-2 sm:flex-row sm:justify-center">
          <Button type="button" variant="default" onClick={() => window.location.reload()}>
            <RefreshCw className="mr-2 h-4 w-4" />
            {t('errors.retry')}
          </Button>
          <Button asChild variant="secondary">
            <Link to="/">{t('errors.backHome')}</Link>
          </Button>
        </div>
      </div>
    </div>
  );
}
