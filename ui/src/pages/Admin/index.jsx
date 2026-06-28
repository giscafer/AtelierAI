import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Activity,
  ClipboardList,
  Loader2,
  MessageSquare,
  Users,
} from 'lucide-react';

import { Badge } from '@/components/ui/badge.jsx';
import { Button } from '@/components/ui/button.jsx';
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from '@/components/ui/card.jsx';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table.jsx';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs.jsx';
import { useAuth } from '@/contexts/AuthContext/index.jsx';
import { cn } from '@/lib/utils';
import { apiJson } from '@/lib/apiClient.js';

const USER_ROLES = ['user', 'admin', 'super_admin'];

const TAB_ICONS = {
  dashboard: Activity,
  users: Users,
  audit: ClipboardList,
  feedback: MessageSquare,
};

function formatDateTime(iso, locale) {
  if (!iso) return '—';
  return new Intl.DateTimeFormat(locale, {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(new Date(iso));
}

function formatDate(iso, locale) {
  if (!iso) return '—';
  return new Intl.DateTimeFormat(locale, { dateStyle: 'medium' }).format(new Date(iso));
}

function roleLabel(role, t) {
  if (role === 'super_admin') return t('account.roleSuperAdmin');
  if (role === 'admin') return t('account.roleAdmin');
  return t('account.roleUser');
}

function RoleBadge({ role }) {
  const { t } = useTranslation();
  const variant =
    role === 'super_admin' ? 'default' : role === 'admin' ? 'default' : 'secondary';
  return (
    <Badge variant={variant} className="font-normal">
      {roleLabel(role, t)}
    </Badge>
  );
}

function FeedbackStatusBadge({ status }) {
  const { t } = useTranslation();
  const variant =
    status === 'done'
      ? 'success'
      : status === 'triaged' || status === 'planned'
        ? 'info'
        : status === 'closed'
          ? 'outline'
          : 'secondary';
  return (
    <Badge variant={variant} className="font-normal">
      {t(`admin.feedbackStatusAll.${status}`, status)}
    </Badge>
  );
}

function PanelLoading() {
  const { t } = useTranslation();
  return (
    <Card className="bg-card shadow-sm">
      <CardContent className="flex items-center justify-center gap-2 py-16 text-muted-foreground">
        <Loader2 className="h-5 w-5 animate-spin" />
        <span>{t('admin.loading')}</span>
      </CardContent>
    </Card>
  );
}

function PanelEmpty({ message }) {
  return (
    <Card className="bg-card shadow-sm">
      <CardContent className="py-16 text-center text-sm text-muted-foreground">{message}</CardContent>
    </Card>
  );
}

export default function AdminPage() {
  const { t, i18n } = useTranslation();
  const { profile, isSuperAdmin } = useAuth();
  const locale = i18n.resolvedLanguage?.startsWith('zh') ? 'zh-CN' : 'en-US';
  const [tab, setTab] = useState('dashboard');

  const dashboard = useQuery({
    queryKey: ['admin', 'dashboard'],
    queryFn: () => apiJson('/api/admin/dashboard'),
    enabled: tab === 'dashboard',
  });

  const users = useQuery({
    queryKey: ['admin', 'users'],
    queryFn: () => apiJson('/api/admin/users'),
    enabled: tab === 'users',
  });

  const audit = useQuery({
    queryKey: ['admin', 'audit'],
    queryFn: () => apiJson('/api/admin/audit-events?limit=50'),
    enabled: tab === 'audit',
  });

  const feedback = useQuery({
    queryKey: ['admin', 'feedback'],
    queryFn: () => apiJson('/api/admin/feedback'),
    enabled: tab === 'feedback',
  });

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div>
        <h1 className="font-serif text-3xl font-semibold tracking-tight">{t('admin.title')}</h1>
        <p className="mt-2 text-muted-foreground">{t('admin.subtitle')}</p>
      </div>

      <Tabs value={tab} onValueChange={setTab} className="space-y-4">
        <TabsList className="h-auto flex-wrap gap-1 bg-muted/80 p-1">
          {Object.keys(TAB_ICONS).map((key) => {
            const TabIcon = TAB_ICONS[key];
            return (
              <TabsTrigger key={key} value={key} className="gap-1.5 px-3 py-2">
                <TabIcon className="h-4 w-4 shrink-0 opacity-70" />
                {t(`admin.tabs.${key}`)}
              </TabsTrigger>
            );
          })}
        </TabsList>

        <TabsContent value="dashboard" className="mt-0">
          {dashboard.isLoading && <PanelLoading />}
          {dashboard.isError && (
            <PanelEmpty message={dashboard.error?.message || t('admin.loadError')} />
          )}
          {dashboard.data && (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {[
                ['total_users', dashboard.data.total_users],
                ['dau', dashboard.data.dau],
                ['wau', dashboard.data.wau],
                ['today_workflow_completes', dashboard.data.today_workflow_completes],
                ['total_estimated_cost_usd', dashboard.data.total_estimated_cost_usd],
                ['video_count', dashboard.data.video_count],
              ].map(([key, value]) => (
                <Card key={key} className="bg-card shadow-sm">
                  <CardHeader className="pb-2">
                    <CardDescription className="text-xs uppercase tracking-wide">
                      {t(`admin.metrics.${key}`)}
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <p className="font-serif text-3xl font-semibold tabular-nums">{value ?? '—'}</p>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </TabsContent>

        <TabsContent value="users" className="mt-0">
          {users.isLoading && <PanelLoading />}
          {users.isError && (
            <PanelEmpty message={users.error?.message || t('admin.loadError')} />
          )}
          {users.data && users.data.users.length === 0 && (
            <PanelEmpty message={t('admin.empty.users')} />
          )}
          {users.data && users.data.users.length > 0 && (
            <Card className="overflow-hidden bg-card shadow-sm">
              <CardHeader className="border-b border-border bg-muted/30">
                <CardTitle className="font-serif text-lg">{t('admin.tabs.users')}</CardTitle>
                <CardDescription>
                  {t('admin.count', { count: users.data.users.length })}
                  {!isSuperAdmin && (
                    <span className="mt-1 block text-xs">{t('admin.roleChangeForbidden')}</span>
                  )}
                </CardDescription>
              </CardHeader>
              <CardContent className="p-0">
                <Table>
                  <TableHeader>
                    <TableRow className="bg-muted/40 hover:bg-muted/40">
                      <TableHead className="px-4">{t('admin.email')}</TableHead>
                      <TableHead className="px-4">{t('admin.displayName')}</TableHead>
                      <TableHead className="px-4">{t('admin.role')}</TableHead>
                      <TableHead className="px-4">{t('admin.status')}</TableHead>
                      <TableHead className="px-4">{t('admin.created')}</TableHead>
                      <TableHead className="px-4 text-right">{t('admin.actions')}</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody className="bg-card">
                    {users.data.users.map((u) => (
                      <UserAdminRow
                        key={u.uid}
                        user={u}
                        locale={locale}
                        currentUid={profile?.uid}
                        isSuperAdmin={isSuperAdmin}
                      />
                    ))}
                  </TableBody>
                </Table>
              </CardContent>
            </Card>
          )}
        </TabsContent>

        <TabsContent value="audit" className="mt-0">
          {audit.isLoading && <PanelLoading />}
          {audit.isError && (
            <PanelEmpty message={audit.error?.message || t('admin.loadError')} />
          )}
          {audit.data && audit.data.events.length === 0 && (
            <PanelEmpty message={t('admin.empty.audit')} />
          )}
          {audit.data && audit.data.events.length > 0 && (
            <Card className="overflow-hidden bg-card shadow-sm">
              <CardHeader className="border-b border-border bg-muted/30">
                <CardTitle className="font-serif text-lg">{t('admin.tabs.audit')}</CardTitle>
                <CardDescription>{t('admin.count', { count: audit.data.events.length })}</CardDescription>
              </CardHeader>
              <CardContent className="p-0">
                <Table>
                  <TableHeader>
                    <TableRow className="bg-muted/40 hover:bg-muted/40">
                      <TableHead className="px-4">{t('admin.time')}</TableHead>
                      <TableHead className="px-4">{t('admin.eventType')}</TableHead>
                      <TableHead className="px-4">{t('admin.workflow')}</TableHead>
                      <TableHead className="px-4">{t('admin.userId')}</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody className="bg-card">
                    {audit.data.events.map((e) => (
                      <TableRow key={e.id} className="bg-card">
                        <TableCell className="whitespace-nowrap px-4 tabular-nums text-muted-foreground">
                          {formatDateTime(e.created_at, locale)}
                        </TableCell>
                        <TableCell className="px-4">
                          <Badge variant="secondary" className="font-mono text-[11px] font-normal">
                            {e.event_type}
                          </Badge>
                        </TableCell>
                        <TableCell className="px-4 text-muted-foreground">
                          {e.workflow || '—'}
                        </TableCell>
                        <TableCell className="max-w-[180px] truncate px-4 font-mono text-xs text-muted-foreground">
                          {e.user_id || '—'}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </CardContent>
            </Card>
          )}
        </TabsContent>

        <TabsContent value="feedback" className="mt-0">
          {feedback.isLoading && <PanelLoading />}
          {feedback.isError && (
            <PanelEmpty message={feedback.error?.message || t('admin.loadError')} />
          )}
          {feedback.data && feedback.data.feedback.length === 0 && (
            <PanelEmpty message={t('admin.empty.feedback')} />
          )}
          {feedback.data && feedback.data.feedback.length > 0 && (
            <div className="space-y-4">
              <p className="text-sm text-muted-foreground">
                {t('admin.count', { count: feedback.data.feedback.length })}
              </p>
              {feedback.data.feedback.map((item) => (
                <FeedbackAdminRow key={item.id} item={item} locale={locale} />
              ))}
            </div>
          )}
        </TabsContent>
      </Tabs>
    </div>
  );
}

function UserAdminRow({ user, locale, currentUid, isSuperAdmin }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const isSelf = user.uid === currentUid;

  const update = useMutation({
    mutationFn: (body) =>
      apiJson(`/api/admin/users/${user.uid}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin', 'users'] });
      queryClient.invalidateQueries({ queryKey: ['admin', 'audit'] });
    },
  });

  const toggleSuspend = () => {
    const nextStatus = user.status === 'suspended' ? 'active' : 'suspended';
    update.mutate({ status: nextStatus });
  };

  return (
    <TableRow className={cn('bg-card', user.status === 'suspended' && 'bg-destructive/5')}>
      <TableCell className="px-4 font-medium">{user.email || '—'}</TableCell>
      <TableCell className="px-4 text-muted-foreground">{user.display_name || '—'}</TableCell>
      <TableCell className="px-4">
        {isSuperAdmin && !isSelf ? (
          <select
            className="h-8 max-w-[140px] rounded-md border border-input bg-background px-2 text-xs shadow-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50"
            value={user.role}
            disabled={update.isPending}
            onChange={(e) => update.mutate({ role: e.target.value })}
          >
            {USER_ROLES.map((role) => (
              <option key={role} value={role}>
                {roleLabel(role, t)}
              </option>
            ))}
          </select>
        ) : (
          <RoleBadge role={user.role} />
        )}
      </TableCell>
      <TableCell className="px-4">
        {user.status === 'suspended' ? (
          <Badge variant="destructive" className="font-normal">
            {t('account.suspended')}
          </Badge>
        ) : (
          <Badge variant="outline" className="bg-background font-normal">
            {t('admin.active')}
          </Badge>
        )}
      </TableCell>
      <TableCell className="px-4 tabular-nums text-muted-foreground">
        {formatDate(user.created_at, locale)}
      </TableCell>
      <TableCell className="px-4 text-right">
        <div className="flex flex-wrap justify-end gap-2">
          {isSelf ? (
            <span className="text-xs text-muted-foreground">{t('admin.selfHint')}</span>
          ) : (
            <Button
              size="sm"
              variant={user.status === 'suspended' ? 'outline' : 'destructive'}
              className={user.status === 'suspended' ? 'bg-background' : undefined}
              disabled={update.isPending}
              onClick={toggleSuspend}
            >
              {update.isPending ? (
                <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" />
              ) : null}
              {user.status === 'suspended' ? t('admin.unsuspend') : t('admin.suspend')}
            </Button>
          )}
        </div>
      </TableCell>
    </TableRow>
  );
}

function FeedbackAdminRow({ item, locale }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const update = useMutation({
    mutationFn: (status) =>
      apiJson(`/api/admin/feedback/${item.id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status }),
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['admin', 'feedback'] }),
  });

  const categoryLabel = t(`feedback.categories.${item.category}`, item.category);
  const submitter = item.email || item.user_id || t('admin.anonymous');

  return (
    <Card className="overflow-hidden bg-card shadow-sm">
      <CardHeader className="gap-3 border-b border-border bg-muted/30 pb-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0 space-y-2">
            <CardTitle className="font-serif text-lg leading-snug">{item.title}</CardTitle>
            <div className="flex flex-wrap gap-2">
              <Badge variant="outline" className="bg-background font-normal">
                {categoryLabel}
              </Badge>
              <FeedbackStatusBadge status={item.status} />
            </div>
          </div>
          <div className="text-right text-xs text-muted-foreground">
            <p>{t('admin.submittedAt')}</p>
            <p className="mt-0.5 tabular-nums">{formatDateTime(item.created_at, locale)}</p>
          </div>
        </div>
        <CardDescription className="text-xs">
          {t('admin.submittedBy')}: <span className="text-foreground">{submitter}</span>
        </CardDescription>
      </CardHeader>

      <CardContent className="pt-4">
        <div className="rounded-lg border border-border/60 bg-muted/50 px-4 py-3 text-sm leading-relaxed text-foreground">
          {item.body}
        </div>
        {item.admin_note && (
          <p className="mt-3 rounded-lg border border-dashed border-border bg-background px-4 py-2 text-xs text-muted-foreground">
            <span className="font-medium text-foreground">{t('admin.adminNote')}:</span> {item.admin_note}
          </p>
        )}
      </CardContent>

      <CardFooter className="flex flex-wrap gap-2 border-t border-border bg-muted/20 px-6 py-4">
        {['triaged', 'done', 'closed'].map((status) => (
          <Button
            key={status}
            size="sm"
            variant={item.status === status ? 'default' : 'outline'}
            className={cn(
              item.status !== status && 'bg-background hover:bg-muted',
            )}
            disabled={update.isPending || item.status === status}
            onClick={() => update.mutate(status)}
          >
            {update.isPending ? (
              <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" />
            ) : null}
            {t(`admin.feedbackStatus.${status}`)}
          </Button>
        ))}
      </CardFooter>
    </Card>
  );
}
