import { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router';
import { useTranslation } from 'react-i18next';
import { Loader2, Mail } from 'lucide-react';

import { Button } from '@/components/ui/button.jsx';
import { Input } from '@/components/ui/input.jsx';
import { Label } from '@/components/ui/label.jsx';
import { useAuth } from '@/contexts/AuthContext/index.jsx';

export default function LoginPage() {
  const { t } = useTranslation();
  const { signInGoogle, signInEmailLink, authDisabled, firebaseConfigured, isAuthenticated } =
    useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const fromParam = new URLSearchParams(location.search).get('from');
  const safeFromParam = fromParam?.startsWith('/') && !fromParam.startsWith('//') ? fromParam : null;
  const from = location.state?.from || safeFromParam || '/design-studio';

  const [email, setEmail] = useState('');
  const [emailSent, setEmailSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  if (isAuthenticated) {
    navigate(from, { replace: true });
    return null;
  }

  const handleGoogle = async () => {
    setError('');
    setBusy(true);
    try {
      await signInGoogle();
      navigate(from, { replace: true });
    } catch (err) {
      setError(err.message || t('auth.error'));
    } finally {
      setBusy(false);
    }
  };

  const handleEmail = async (e) => {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      await signInEmailLink(email.trim());
      setEmailSent(true);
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
          <h1 className="font-serif text-2xl font-semibold">{t('auth.title')}</h1>
          <p className="text-sm text-muted-foreground">{t('auth.subtitle')}</p>
        </div>

        {authDisabled && (
          <p className="rounded-lg bg-secondary px-3 py-2 text-sm text-muted-foreground">
            {t('auth.devMode')}
          </p>
        )}

        {!authDisabled && !firebaseConfigured && (
          <p className="rounded-lg bg-destructive/10 px-3 py-2 text-sm text-destructive">
            {t('auth.firebaseNotConfigured')}
          </p>
        )}

        {error && (
          <p className="rounded-lg bg-destructive/10 px-3 py-2 text-sm text-destructive">{error}</p>
        )}

        {!authDisabled && firebaseConfigured && (
          <>
            <Button type="button" className="w-full" onClick={handleGoogle} disabled={busy}>
              {busy ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
              {t('auth.google')}
            </Button>

            <div className="relative">
              <div className="absolute inset-0 flex items-center">
                <span className="w-full border-t border-border" />
              </div>
              <div className="relative flex justify-center text-xs uppercase">
                <span className="bg-card px-2 text-muted-foreground">{t('auth.or')}</span>
              </div>
            </div>

            {emailSent ? (
              <p className="flex items-center gap-2 text-sm text-muted-foreground">
                <Mail className="h-4 w-4 shrink-0" />
                {t('auth.emailSent', { email })}
              </p>
            ) : (
              <form onSubmit={handleEmail} className="space-y-3">
                <div className="space-y-2">
                  <Label htmlFor="email">{t('auth.email')}</Label>
                  <Input
                    id="email"
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@company.com"
                    required
                  />
                </div>
                <Button type="submit" variant="secondary" className="w-full" disabled={busy}>
                  {t('auth.magicLink')}
                </Button>
              </form>
            )}
          </>
        )}

        <p className="text-center text-sm">
          <Link to="/" className="text-primary hover:underline">
            {t('auth.backHome')}
          </Link>
        </p>
      </div>
    </div>
  );
}
