import { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router';
import { useTranslation } from 'react-i18next';
import { Loader2 } from 'lucide-react';

import { Button } from '@/components/ui/button.jsx';
import { confirmEmailVerification } from '@/lib/authProxy.js';

export default function VerifyEmailPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const mode = searchParams.get('mode');
  const oobCode = searchParams.get('oobCode') || searchParams.get('oob_code') || '';

  const [busy, setBusy] = useState(Boolean(oobCode));
  const [done, setDone] = useState(false);
  const [email, setEmail] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    if (!oobCode) {
      setError(t('auth.verifyInvalidLink'));
      setBusy(false);
      return;
    }
    if (mode && mode !== 'verifyEmail') {
      setError(t('auth.verifyInvalidLink'));
      setBusy(false);
      return;
    }

    let cancelled = false;
    confirmEmailVerification(oobCode)
      .then((data) => {
        if (!cancelled) {
          setEmail(data.email || '');
          setDone(true);
        }
      })
      .catch((err) => {
        if (!cancelled) setError(err.message || t('auth.verifyInvalidLink'));
      })
      .finally(() => {
        if (!cancelled) setBusy(false);
      });

    return () => {
      cancelled = true;
    };
  }, [oobCode, mode, t]);

  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-6">
      <div className="w-full max-w-md space-y-6 rounded-xl border border-border bg-card p-8 shadow-sm">
        <div className="space-y-2 text-center">
          <h1 className="font-serif text-2xl font-semibold">{t('auth.verifyTitle')}</h1>
          <p className="text-sm text-muted-foreground">{t('auth.verifySubtitle')}</p>
        </div>

        {error && (
          <p className="rounded-lg bg-destructive/10 px-3 py-2 text-sm text-destructive">{error}</p>
        )}

        {busy && (
          <p className="flex items-center justify-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" />
            {t('auth.verifyConfirming')}
          </p>
        )}

        {done && (
          <div className="space-y-4 text-center">
            <p className="text-sm text-muted-foreground">
              {email ? t('auth.verifySuccessFor', { email }) : t('auth.verifySuccess')}
            </p>
            <Button type="button" className="w-full" onClick={() => navigate('/login', { replace: true })}>
              {t('auth.signIn')}
            </Button>
          </div>
        )}

        {!done && (
          <p className="text-center text-sm">
            <Link to="/login" className="text-primary hover:underline">
              {t('auth.backToLogin')}
            </Link>
          </p>
        )}
      </div>
    </div>
  );
}
