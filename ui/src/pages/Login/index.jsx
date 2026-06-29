import { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router';
import { useTranslation } from 'react-i18next';
import { Loader2, Mail } from 'lucide-react';

import { Button } from '@/components/ui/button.jsx';
import { Input } from '@/components/ui/input.jsx';
import { Label } from '@/components/ui/label.jsx';
import { useAuth } from '@/contexts/AuthContext/index.jsx';
import { proxyPasswordReset, resendEmailVerification } from '@/lib/authProxy.js';
import { clearInputValidity, setPasswordInputValidity } from '@/lib/passwordInputValidation.js';

export default function LoginPage() {
  const { t } = useTranslation();
  const {
    signInGoogle,
    signInEmailLink,
    signInEmailPassword,
    registerEmailPassword,
    authDisabled,
    firebaseConfigured,
    useCookieAuth,
    useHybridAuth,
    isAuthenticated,
  } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const fromParam = new URLSearchParams(location.search).get('from');
  const safeFromParam = fromParam?.startsWith('/') && !fromParam.startsWith('//') ? fromParam : null;
  const from = location.state?.from || safeFromParam || '/design-studio';

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [emailSent, setEmailSent] = useState(false);
  const [resetSent, setResetSent] = useState(false);
  const [verificationSent, setVerificationSent] = useState(false);
  const [needsVerification, setNeedsVerification] = useState(false);
  const [isRegister, setIsRegister] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  if (isAuthenticated) {
    navigate(from, { replace: true });
    return null;
  }

  const showGoogle =
    !authDisabled && firebaseConfigured && (useHybridAuth || !useCookieAuth);
  const showEmailPassword = !authDisabled && useCookieAuth;
  const showMagicLink = !authDisabled && !useCookieAuth && firebaseConfigured;
  const authReady = authDisabled || showEmailPassword || firebaseConfigured;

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

  const handleEmailLink = async (e) => {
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

  const handleEmailPassword = async (e) => {
    e.preventDefault();
    setError('');
    setNeedsVerification(false);
    setBusy(true);
    try {
      if (isRegister) {
        await registerEmailPassword(email.trim(), password);
        setVerificationSent(true);
        setIsRegister(false);
      } else {
        await signInEmailPassword(email.trim(), password);
        navigate(from, { replace: true });
      }
    } catch (err) {
      const message = err.message || t('auth.error');
      setError(message);
      if (message.includes('验证邮箱')) {
        setNeedsVerification(true);
      }
    } finally {
      setBusy(false);
    }
  };

  const handleResendVerification = async () => {
    setError('');
    const trimmed = email.trim();
    if (!trimmed) {
      setError(t('auth.resetNeedEmail'));
      return;
    }
    setBusy(true);
    try {
      await resendEmailVerification(trimmed);
      setVerificationSent(true);
      setNeedsVerification(false);
    } catch (err) {
      setError(err.message || t('auth.error'));
    } finally {
      setBusy(false);
    }
  };

  const handlePasswordReset = async () => {
    setError('');
    const trimmed = email.trim();
    if (!trimmed) {
      setError(t('auth.resetNeedEmail'));
      return;
    }
    setBusy(true);
    try {
      await proxyPasswordReset(trimmed);
      setResetSent(true);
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

        {!authDisabled && !authReady && (
          <p className="rounded-lg bg-destructive/10 px-3 py-2 text-sm text-destructive">
            {t('auth.firebaseNotConfigured')}
          </p>
        )}

        {error && (
          <p className="rounded-lg bg-destructive/10 px-3 py-2 text-sm text-destructive">{error}</p>
        )}

        {verificationSent && (
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <Mail className="h-4 w-4 shrink-0" />
            {t('auth.verifySent', { email: email.trim() })}
          </p>
        )}

        {needsVerification && !verificationSent && (
          <Button
            type="button"
            variant="secondary"
            className="w-full"
            onClick={handleResendVerification}
            disabled={busy}
          >
            {t('auth.resendVerification')}
          </Button>
        )}

        {!authDisabled && authReady && showGoogle && (
          <Button type="button" className="w-full" onClick={handleGoogle} disabled={busy}>
            {busy ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
            {t('auth.google')}
          </Button>
        )}

        {!authDisabled && authReady && showGoogle && showEmailPassword && (
          <div className="relative">
            <div className="absolute inset-0 flex items-center">
              <span className="w-full border-t border-border" />
            </div>
            <div className="relative flex justify-center text-xs uppercase">
              <span className="bg-card px-2 text-muted-foreground">{t('auth.or')}</span>
            </div>
          </div>
        )}

        {!authDisabled && authReady && showEmailPassword && !verificationSent && (
          <>
            {resetSent ? (
              <p className="flex items-center gap-2 text-sm text-muted-foreground">
                <Mail className="h-4 w-4 shrink-0" />
                {t('auth.resetSent', { email: email.trim() })}
              </p>
            ) : (
              <form onSubmit={handleEmailPassword} className="space-y-3">
                <div className="space-y-2">
                  <Label htmlFor="email">{t('auth.email')}</Label>
                  <Input
                    id="email"
                    type="email"
                    autoComplete="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder={t('auth.emailPlaceholder')}
                    required
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="password">{t('auth.password')}</Label>
                  <Input
                    id="password"
                    type="password"
                    autoComplete={isRegister ? 'new-password' : 'current-password'}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder={
                      isRegister ? t('auth.passwordPlaceholderRegister') : t('auth.passwordPlaceholder')
                    }
                    minLength={6}
                    onInvalid={(e) => setPasswordInputValidity(e, t)}
                    onInput={clearInputValidity}
                    required
                  />
                </div>
                <Button type="submit" className="w-full" disabled={busy}>
                  {busy ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
                  {isRegister ? t('auth.register') : t('auth.signIn')}
                </Button>
                <div className="flex flex-col gap-2 text-center text-sm">
                  <button
                    type="button"
                    className="text-primary hover:underline"
                    onClick={() => {
                      setIsRegister((v) => !v);
                      setError('');
                    }}
                  >
                    {isRegister ? t('auth.hasAccount') : t('auth.noAccount')}
                  </button>
                  {!isRegister && (
                    <button
                      type="button"
                      className="text-muted-foreground hover:underline"
                      onClick={handlePasswordReset}
                      disabled={busy}
                    >
                      {t('auth.forgotPassword')}
                    </button>
                  )}
                </div>
              </form>
            )}
          </>
        )}

        {!authDisabled && authReady && showMagicLink && (
          <>
            {showGoogle && (
              <div className="relative">
                <div className="absolute inset-0 flex items-center">
                  <span className="w-full border-t border-border" />
                </div>
                <div className="relative flex justify-center text-xs uppercase">
                  <span className="bg-card px-2 text-muted-foreground">{t('auth.or')}</span>
                </div>
              </div>
            )}

            {emailSent ? (
              <p className="flex items-center gap-2 text-sm text-muted-foreground">
                <Mail className="h-4 w-4 shrink-0" />
                {t('auth.emailSent', { email })}
              </p>
            ) : (
              <form onSubmit={handleEmailLink} className="space-y-3">
                <div className="space-y-2">
                  <Label htmlFor="email-sdk">{t('auth.email')}</Label>
                  <Input
                    id="email-sdk"
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder={t('auth.emailPlaceholder')}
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
