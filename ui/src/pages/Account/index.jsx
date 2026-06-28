import { Link } from 'react-router';
import { useQuery } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import {
  Images,
  LogOut,
  MessageSquare,
  Shield,
  User,
} from 'lucide-react';

import ApiStatusBadge from '@/components/ApiStatusBadge/index.jsx';
import { Badge } from '@/components/ui/badge.jsx';
import { Button } from '@/components/ui/button.jsx';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card.jsx';
import { Separator } from '@/components/ui/separator.jsx';
import { useAuth } from '@/contexts/AuthContext/index.jsx';
import { apiJson } from '@/lib/apiClient.js';

function roleLabel(role, t) {
  if (role === 'super_admin') return t('account.roleSuperAdmin');
  if (role === 'admin') return t('account.roleAdmin');
  return t('account.roleUser');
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
