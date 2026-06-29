import { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router';
import { useTranslation } from 'react-i18next';
import { Loader2 } from 'lucide-react';

import { Button } from '@/components/ui/button.jsx';
import { Input } from '@/components/ui/input.jsx';
import { Label } from '@/components/ui/label.jsx';
import {
  confirmPasswordReset,
  verifyPasswordResetOob,
} from '@/lib/authProxy.js';
import { clearInputValidity, setPasswordInputValidity } from '@/lib/passwordInputValidation.js';

export default function ResetPasswordPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const mode = searchParams.get('mode');
  const oobCode = searchParams.get('oobCode') || searchParams.get('oob_code') || '';

  const [emailMasked, setEmailMasked] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [verifying, setVerifying] = useState(Boolean(oobCode));
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!oobCode) {
      setError(t('auth.resetInvalidLink'));
      setVerifying(false);
      return;
    }
    if (mode && mode !== 'resetPassword') {
      setError(t('auth.resetInvalidLink'));
      setVerifying(false);
      return;
    }

    let cancelled = false;
    verifyPasswordResetOob(oobCode)
      .then((data) => {
        if (!cancelled) setEmailMasked(data.email_masked || data.email || '');
      })
      .catch((err) => {
        if (!cancelled) setError(err.message || t('auth.resetInvalidLink'));
      })
      .finally(() => {
        if (!cancelled) setVerifying(false);
      });

    return () => {
      cancelled = true;
    };
  }, [oobCode, mode, t]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    if (password !== confirm) {
      setError(t('auth.passwordMismatch'));
      return;
    }
    setBusy(true);
    try {
      await confirmPasswordReset(oobCode, password);
      setDone(true);
    } catch (err) {
      setError(err.message || t('auth.error'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-6">
      <div className="w-full max-w-md space-y-6 rounded-xl border border-border bg-card p-8 shadow-sm">
        <div className="space-y-2 text-center">
          <h1 className="font-serif text-2xl font-semibold">{t('auth.resetTitle')}</h1>
          <p className="text-sm text-muted-foreground">{t('auth.resetSubtitle')}</p>
        </div>

        {error && (
          <p className="rounded-lg bg-destructive/10 px-3 py-2 text-sm text-destructive">{error}</p>
        )}

        {verifying && (
          <p className="flex items-center justify-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" />
            {t('auth.resetVerifying')}
          </p>
        )}

        {done && (
          <div className="space-y-4 text-center">
            <p className="text-sm text-muted-foreground">{t('auth.resetSuccess')}</p>
            <Button type="button" className="w-full" onClick={() => navigate('/login', { replace: true })}>
              {t('auth.signIn')}
            </Button>
          </div>
        )}

        {!verifying && !done && !error && oobCode && (
          <form onSubmit={handleSubmit} className="space-y-3">
            {emailMasked && (
              <p className="text-center text-sm text-muted-foreground">
                {t('auth.resetForEmail', { email: emailMasked })}
              </p>
            )}
            <div className="space-y-2">
              <Label htmlFor="new-password">{t('auth.newPassword')}</Label>
              <Input
                id="new-password"
                type="password"
                autoComplete="new-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={t('auth.newPasswordPlaceholder')}
                minLength={6}
                onInvalid={(e) => setPasswordInputValidity(e, t)}
                onInput={clearInputValidity}
                required
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="confirm-password">{t('auth.confirmPassword')}</Label>
              <Input
                id="confirm-password"
                type="password"
                autoComplete="new-password"
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
                placeholder={t('auth.confirmPasswordPlaceholder')}
                minLength={6}
                onInvalid={(e) => setPasswordInputValidity(e, t)}
                onInput={clearInputValidity}
                required
              />
            </div>
            <Button type="submit" className="w-full" disabled={busy}>
              {busy ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
              {t('auth.resetSubmit')}
            </Button>
          </form>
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
