import { Link } from 'react-router';
import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import {
  Coins,
  Images,
  LogOut,
  MessageSquare,
  Shield,
  Sparkles,
  User,
} from 'lucide-react';

import ApiStatusBadge from '@/components/ApiStatusBadge/index.jsx';
import CreditRulesDialog, { CreditRulesTrigger } from '@/components/CreditRulesDialog/index.jsx';
import { Badge } from '@/components/ui/badge.jsx';
import { Button } from '@/components/ui/button.jsx';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card.jsx';
import { Separator } from '@/components/ui/separator.jsx';
import { useAuth } from '@/contexts/AuthContext/index.jsx';
import { creditActivityLabel, planDescription, planLabel, planPeriodCreditsLabel } from '@/lib/billingLabels.js';
import { apiJson } from '@/lib/apiClient.js';

function roleLabel(role, t) {
  if (role === 'super_admin') return t('account.roleSuperAdmin');
  if (role === 'admin') return t('account.roleAdmin');
  return t('account.roleUser');
}

function planPriceLabel(plan, t) {
  if (plan.price_usd_monthly == null) return t('account.priceCustom');
  if (plan.price_usd_monthly === 0) return t('account.priceFree');
  return t('account.pricePerMonth', { price: plan.price_usd_monthly });
}

function formatActivityTime(iso, locale) {
  if (!iso) return '—';
  return new Intl.DateTimeFormat(locale, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(new Date(iso));
}

function BillingSection() {
  const { t, i18n } = useTranslation();
  const locale = i18n.resolvedLanguage?.startsWith('zh') ? 'zh-CN' : 'en-US';
  const [rulesOpen, setRulesOpen] = useState(false);

  const { data: status } = useQuery({
    queryKey: ['billing', 'status'],
    queryFn: () => apiJson('/api/billing/status'),
    staleTime: 60_000,
  });

  const billingEnabled = status?.enabled === true;

  const { data: billing, isLoading: billingLoading } = useQuery({
    queryKey: ['billing', 'me'],
    queryFn: () => apiJson('/api/billing/me'),
    enabled: billingEnabled,
  });

  const { data: plansData } = useQuery({
    queryKey: ['billing', 'plans'],
    queryFn: () => apiJson('/api/billing/plans'),
    enabled: billingEnabled,
  });

  if (!billingEnabled) {
    return null;
  }

  const plan = billing?.plan;
  const creditActivity = billing?.credit_activity ?? [];
  const creditCatalog = billing?.credit_estimate_catalog ?? [];
  const plans = plansData?.plans ?? [];
  const contactEmail = billing?.contact_email ?? status?.contact_email ?? '';

  return (
    <section className="space-y-4">
      <div>
        <h2 className="font-serif text-xl font-semibold tracking-tight">{t('account.billingTitle')}</h2>
        <p className="mt-1 text-sm text-muted-foreground">{t('account.billingSubtitle')}</p>
      </div>

      <Card>
        <CardHeader className="pb-3">
          <div className="flex items-center gap-2">
            <Coins className="h-5 w-5 text-primary" />
            <CardTitle className="font-serif text-lg">
              {plan?.plan_id ? planLabel(plan.plan_id, t) : '—'}
            </CardTitle>
            {plan?.plan_id && (
              <Badge variant="secondary" className="ml-auto uppercase">
                {plan.plan_id}
              </Badge>
            )}
          </div>
          {plan?.plan_id && planDescription(plan.plan_id, t) && (
            <CardDescription>{planDescription(plan.plan_id, t)}</CardDescription>
          )}
        </CardHeader>
        <CardContent className="space-y-4">
          {billingLoading ? (
            <p className="text-sm text-muted-foreground">{t('common.loading')}</p>
          ) : (
            <>
              <dl className="grid gap-3 sm:grid-cols-2">
                <div className="rounded-lg bg-secondary/40 px-3 py-2">
                  <dt className="text-xs text-muted-foreground">{t('account.creditsBalance')}</dt>
                  <dd className="mt-0.5 text-2xl font-semibold tabular-nums">{billing?.balance ?? 0}</dd>
                </div>
                <div className="rounded-lg bg-secondary/40 px-3 py-2 sm:col-span-2">
                  <dt className="text-xs text-muted-foreground">{t('account.videoQuota')}</dt>
                  <dd className="mt-0.5 font-medium">
                    {plan?.video_allowed
                      ? t('account.videoQuotaValue', {
                          used: billing?.video_used_this_month ?? 0,
                          limit: billing?.video_limit_this_month ?? 0,
                        })
                      : t('account.videoNotIncluded')}
                  </dd>
                </div>
              </dl>

              <div>
                <h3 className="text-sm font-medium">{t('account.creditActivityTitle')}</h3>
                <p className="mt-1 text-xs text-muted-foreground">{t('account.creditActivityHint')}</p>
                {creditActivity.length === 0 ? (
                  <p className="mt-2 text-sm text-muted-foreground">{t('account.noCreditActivity')}</p>
                ) : (
                  <ul className="mt-2 max-h-[300px] space-y-1.5 overflow-y-auto text-sm pr-1">
                    {creditActivity.map((item) => (
                      <li
                        key={item.id}
                        className="flex items-start justify-between gap-3 rounded-md bg-secondary/30 px-3 py-2"
                      >
                        <div className="min-w-0 space-y-0.5">
                          <p className="leading-snug text-foreground">{creditActivityLabel(item, t)}</p>
                          <p className="text-xs tabular-nums text-muted-foreground">
                            {formatActivityTime(item.created_at, locale)}
                          </p>
                        </div>
                        <span
                          className={
                            item.delta >= 0
                              ? 'shrink-0 font-semibold tabular-nums text-emerald-600 dark:text-emerald-400'
                              : 'shrink-0 font-semibold tabular-nums text-destructive'
                          }
                        >
                          {item.delta >= 0 ? `+${item.delta}` : item.delta}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <p className="text-xs text-muted-foreground">
                {t('account.upgradeHint', { email: contactEmail })}
              </p>
            </>
          )}
        </CardContent>
      </Card>

      {plans.length > 0 && (
        <Card>
          <CardHeader className="pb-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Sparkles className="h-5 w-5 text-muted-foreground" />
                <CardTitle className="text-base">{t('account.plansTitle')}</CardTitle>
              </div>
              <CreditRulesTrigger onClick={() => setRulesOpen(true)} />
            </div>
          </CardHeader>
          <CardContent>
            <ul className="grid gap-2 sm:grid-cols-2">
              {plans.map((p) => {
                const periodCredits = planPeriodCreditsLabel(p, t, {
                  signupCredits: status?.signup_credits,
                });
                return (
                <li
                  key={p.plan_id}
                  className={`rounded-xl border px-4 py-3 text-sm ${
                    p.plan_id === plan?.plan_id
                      ? 'border-primary/40 bg-primary/5'
                      : 'border-border bg-card'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium">{planLabel(p.plan_id, t)}</span>
                    <span className="text-xs text-muted-foreground">{planPriceLabel(p, t)}</span>
                  </div>
                  {planDescription(p.plan_id, t) && (
                    <p className="mt-1 text-xs text-muted-foreground">{planDescription(p.plan_id, t)}</p>
                  )}
                  {periodCredits && (
                    <p className="mt-1.5 text-xs font-medium tabular-nums text-foreground">
                      {periodCredits}
                    </p>
                  )}
                </li>
                );
              })}
            </ul>
          </CardContent>
        </Card>
      )}

      <CreditRulesDialog
        open={rulesOpen}
        onOpenChange={setRulesOpen}
        creditCatalog={creditCatalog}
      />
    </section>
  );
}

export default function AccountPage() {
  const { t } = useTranslation();
  const { profile, isAdmin, signOut, authDisabled, refreshProfile } = useAuth();

  const { data: feedbackData } = useQuery({
    queryKey: ['feedback', 'mine'],
    queryFn: () => apiJson('/api/feedback/mine'),
  });

  const displayName = profile?.display_name || profile?.email || '—';
  const initial = displayName.charAt(0).toUpperCase();
  const feedbackCount = feedbackData?.feedback?.length ?? 0;

  return (
    <div className="mx-auto max-w-2xl space-y-8">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-serif text-3xl font-semibold tracking-tight">{t('account.title')}</h1>
          <p className="mt-2 text-muted-foreground">{t('account.subtitle')}</p>
        </div>
        <ApiStatusBadge />
      </div>

      <Card>
        <CardHeader className="flex flex-row items-center gap-4 space-y-0 pb-4">
          <span className="flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl bg-primary/10 font-serif text-2xl font-semibold text-primary">
            {initial}
          </span>
          <div className="min-w-0 flex-1 space-y-1">
            <CardTitle className="truncate font-serif text-xl">{displayName}</CardTitle>
            <CardDescription className="truncate">{profile?.email}</CardDescription>
            <div className="flex flex-wrap gap-2 pt-1">
              <Badge variant="secondary">{roleLabel(profile?.role, t)}</Badge>
              {profile?.status === 'suspended' && (
                <Badge variant="destructive">{t('account.suspended')}</Badge>
              )}
            </div>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <dl className="grid gap-3 text-sm sm:grid-cols-2">
            <div className="rounded-lg bg-secondary/40 px-3 py-2">
              <dt className="text-xs text-muted-foreground">{t('account.userId')}</dt>
              <dd className="mt-0.5 truncate font-mono text-xs">{profile?.uid}</dd>
            </div>
            <div className="rounded-lg bg-secondary/40 px-3 py-2">
              <dt className="text-xs text-muted-foreground">{t('account.feedbackCount')}</dt>
              <dd className="mt-0.5 font-medium">{feedbackCount}</dd>
            </div>
          </dl>
          <Button type="button" variant="outline" size="sm" onClick={() => refreshProfile()}>
            {t('account.refreshProfile')}
          </Button>
        </CardContent>
      </Card>

      <BillingSection />

      <section className="space-y-3">
        <h2 className="text-sm font-medium uppercase tracking-widest text-muted-foreground">
          {t('account.quickLinks')}
        </h2>
        <div className="grid gap-2 sm:grid-cols-2">
          <Link
            to="/library"
            className="flex items-center gap-3 rounded-xl border border-border bg-card px-4 py-3 text-sm transition-colors hover:bg-secondary/60"
          >
            <Images className="h-5 w-5 text-muted-foreground" />
            <span className="font-medium">{t('nav.library')}</span>
          </Link>
          <Link
            to="/feedback"
            className="flex items-center gap-3 rounded-xl border border-border bg-card px-4 py-3 text-sm transition-colors hover:bg-secondary/60"
          >
            <MessageSquare className="h-5 w-5 text-muted-foreground" />
            <span className="font-medium">{t('nav.feedback')}</span>
          </Link>
          {isAdmin && (
            <Link
              to="/admin"
              className="flex items-center gap-3 rounded-xl border border-border bg-card px-4 py-3 text-sm transition-colors hover:bg-secondary/60"
            >
              <Shield className="h-5 w-5 text-muted-foreground" />
              <span className="font-medium">{t('nav.admin')}</span>
            </Link>
          )}
        </div>
      </section>

      {!authDisabled && (
        <>
          <Separator />
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-muted-foreground">{t('account.signOutHint')}</p>
            <Button type="button" variant="outline" onClick={() => signOut()}>
              <LogOut className="mr-2 h-4 w-4" />
              {t('auth.signOut')}
            </Button>
          </div>
        </>
      )}

      {!profile && (
        <Card className="border-dashed">
          <CardContent className="flex items-center gap-3 py-6 text-sm text-muted-foreground">
            <User className="h-5 w-5" />
            {t('account.loading')}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
