import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Activity,
  Ban,
  Check,
  ClipboardList,
  Coins,
  Copy,
  Loader2,
  MessageSquare,
  Sparkles,
  UserCheck,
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
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog.jsx';
import { Input } from '@/components/ui/input.jsx';
import { Label } from '@/components/ui/label.jsx';
import { Textarea } from '@/components/ui/textarea.jsx';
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
import { planLabel } from '@/lib/billingLabels.js';

const USER_ROLES = ['user', 'admin', 'super_admin'];

const AUDIT_EVENT_TYPES = [
  'auth.login',
  'auth.logout',
  'workflow.start',
  'workflow.complete',
  'library.meta_update',
  'library.delete',
  'admin.user_update',
  'video.request',
];

const AUDIT_PAGE_SIZES = [10, 20, 50, 100];

const USER_STATUSES = ['active', 'suspended'];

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

const USER_TABLE_STICKY_EMAIL_HEAD =
  'sticky left-0 z-20 min-w-[220px] bg-muted/40 px-4 shadow-[8px_0_12px_-8px_hsl(var(--border))]';
const USER_TABLE_STICKY_EMAIL_CELL =
  'sticky left-0 z-10 min-w-[220px] max-w-[280px] bg-card px-4 font-medium shadow-[8px_0_12px_-8px_hsl(var(--border))] group-hover:bg-muted/50';
const USER_TABLE_STICKY_ACTIONS_HEAD =
  'sticky right-0 z-20 min-w-[7.5rem] bg-muted/40 px-2 text-right shadow-[-8px_0_12px_-8px_hsl(var(--border))]';
const USER_TABLE_STICKY_ACTIONS_CELL =
  'sticky right-0 z-10 min-w-[7.5rem] bg-card px-2 text-right shadow-[-8px_0_12px_-8px_hsl(var(--border))] group-hover:bg-muted/50';

function AdminActionButton({ label, onClick, disabled, variant = 'outline', className, children }) {
  return (
    <span className="group/tip relative inline-flex">
      <Button
        type="button"
        variant={variant}
        size="icon"
        className={cn('h-8 w-8 shrink-0', variant === 'outline' && 'bg-background', className)}
        disabled={disabled}
        aria-label={label}
        onClick={onClick}
      >
        {children}
      </Button>
      <span
        role="tooltip"
        className="pointer-events-none absolute bottom-full left-1/2 z-50 mb-2 -translate-x-1/2 whitespace-nowrap rounded-md border border-border bg-popover px-2 py-1 text-xs font-medium text-popover-foreground opacity-0 shadow-md transition-opacity duration-150 group-hover/tip:opacity-100 group-focus-within/tip:opacity-100"
      >
        {label}
      </span>
    </span>
  );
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
  const [userEmail, setUserEmail] = useState('');
  const [userEmailInput, setUserEmailInput] = useState('');
  const [userStatus, setUserStatus] = useState('');
  const [userPage, setUserPage] = useState(1);
  const [userPageSize, setUserPageSize] = useState(10);
  const [auditEventType, setAuditEventType] = useState('');
  const [auditEmail, setAuditEmail] = useState('');
  const [auditEmailInput, setAuditEmailInput] = useState('');
  const [auditPage, setAuditPage] = useState(1);
  const [auditPageSize, setAuditPageSize] = useState(10);

  const dashboard = useQuery({
    queryKey: ['admin', 'dashboard'],
    queryFn: () => apiJson('/api/admin/dashboard'),
    enabled: tab === 'dashboard',
  });

  const users = useQuery({
    queryKey: ['admin', 'users', userEmail, userStatus, userPage, userPageSize],
    queryFn: () => {
      const params = new URLSearchParams({
        page: String(userPage),
        limit: String(userPageSize),
      });
      if (userEmail.trim()) params.set('email', userEmail.trim());
      if (userStatus) params.set('status', userStatus);
      return apiJson(`/api/admin/users?${params.toString()}`);
    },
    enabled: tab === 'users',
    placeholderData: keepPreviousData,
  });

  const userRows = users.data?.users ?? [];
  const userTotal = users.data?.total ?? 0;
  const userPages = users.data?.pages ?? 0;
  const userCurrentPage = users.data?.page ?? userPage;
  const userLimit = users.data?.limit ?? userPageSize;

  const audit = useQuery({
    queryKey: ['admin', 'audit', auditEventType, auditEmail, auditPage, auditPageSize],
    queryFn: () => {
      const params = new URLSearchParams({
        page: String(auditPage),
        limit: String(auditPageSize),
      });
      if (auditEventType) params.set('event_type', auditEventType);
      if (auditEmail.trim()) params.set('email', auditEmail.trim());
      return apiJson(`/api/admin/audit-events?${params.toString()}`);
    },
    enabled: tab === 'audit',
    placeholderData: keepPreviousData,
  });

  const auditRows = audit.data?.events ?? [];
  const auditTotal = audit.data?.total ?? 0;
  const auditPages = audit.data?.pages ?? 0;
  const auditCurrentPage = audit.data?.page ?? auditPage;
  const auditLimit = audit.data?.limit ?? auditPageSize;

  const feedback = useQuery({
    queryKey: ['admin', 'feedback'],
    queryFn: () => apiJson('/api/admin/feedback'),
    enabled: tab === 'feedback',
  });

  const billingStatus = useQuery({
    queryKey: ['billing', 'status'],
    queryFn: () => apiJson('/api/billing/status'),
    staleTime: 60_000,
  });

  const billingPlans = useQuery({
    queryKey: ['billing', 'plans'],
    queryFn: () => apiJson('/api/billing/plans'),
    enabled: billingStatus.data?.enabled === true,
    staleTime: 60_000,
  });

  const billingEnabled = billingStatus.data?.enabled === true;
  const planOptions = billingPlans.data?.plans ?? [];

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
          <Card className="overflow-hidden bg-card shadow-sm">
            <CardHeader className="border-b border-border bg-muted/30">
              <div className="flex flex-wrap items-center gap-2">
                <CardTitle className="font-serif text-lg">{t('admin.tabs.users')}</CardTitle>
                {users.isFetching && (
                  <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" aria-hidden />
                )}
              </div>
              <CardDescription>
                {t('admin.count', { count: userTotal })}
                {!isSuperAdmin && (
                  <span className="mt-1 block text-xs">{t('admin.roleChangeForbidden')}</span>
                )}
              </CardDescription>
              <div className="flex flex-wrap items-center gap-x-6 gap-y-3 pt-3">
                <div className="flex items-center gap-2.5">
                  <label
                    className="shrink-0 text-sm text-muted-foreground"
                    htmlFor="user-status"
                  >
                    {t('admin.status')}
                  </label>
                  <select
                    id="user-status"
                    className="h-9 min-w-[140px] rounded-md border border-input bg-background px-3 text-sm shadow-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50"
                    value={userStatus}
                    disabled={users.isFetching}
                    onChange={(e) => {
                      setUserStatus(e.target.value);
                      setUserPage(1);
                    }}
                  >
                    <option value="">{t('admin.filterAll')}</option>
                    {USER_STATUSES.map((status) => (
                      <option key={status} value={status}>
                        {status === 'suspended' ? t('account.suspended') : t('admin.active')}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="flex items-center gap-2.5">
                  <label className="shrink-0 text-sm text-muted-foreground" htmlFor="user-email">
                    {t('admin.email')}
                  </label>
                  <Input
                    id="user-email"
                    type="search"
                    className="h-9 w-52 bg-background"
                    placeholder={t('admin.auditEmailPlaceholder')}
                    value={userEmailInput}
                    disabled={users.isFetching}
                    onChange={(e) => setUserEmailInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        setUserEmail(userEmailInput);
                        setUserPage(1);
                      }
                    }}
                  />
                  <Button
                    type="button"
                    variant="outline"
                    className="h-9 shrink-0 bg-background"
                    disabled={users.isFetching}
                    onClick={() => {
                      setUserEmail(userEmailInput);
                      setUserPage(1);
                    }}
                  >
                    {users.isFetching ? (
                      <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" />
                    ) : null}
                    {t('admin.filterApply')}
                  </Button>
                </div>
                <div className="flex items-center gap-2.5">
                  <label
                    className="shrink-0 text-sm text-muted-foreground"
                    htmlFor="user-page-size"
                  >
                    {t('admin.pageSize')}
                  </label>
                  <select
                    id="user-page-size"
                    className="h-9 rounded-md border border-input bg-background px-3 text-sm shadow-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50"
                    value={userPageSize}
                    disabled={users.isFetching}
                    onChange={(e) => {
                      setUserPageSize(Number(e.target.value));
                      setUserPage(1);
                    }}
                  >
                    {AUDIT_PAGE_SIZES.map((size) => (
                      <option key={size} value={size}>
                        {size}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
            </CardHeader>

            {users.isError ? (
              <CardContent className="py-16 text-center text-sm text-destructive">
                {users.error?.message || t('admin.loadError')}
              </CardContent>
            ) : users.isLoading && !users.data ? (
              <CardContent className="flex items-center justify-center gap-2 py-16 text-muted-foreground">
                <Loader2 className="h-5 w-5 animate-spin" />
                <span>{t('admin.loading')}</span>
              </CardContent>
            ) : (
              <>
                <CardContent className="relative overflow-x-auto p-0">
                  {users.isFetching && (
                    <div
                      className="pointer-events-none absolute inset-0 z-10 bg-background/40"
                      aria-hidden
                    />
                  )}
                  {userRows.length === 0 ? (
                    <div className="py-16 text-center text-sm text-muted-foreground">
                      {t('admin.empty.users')}
                    </div>
                  ) : (
                    <Table className="min-w-[1080px]">
                      <TableHeader>
                        <TableRow className="bg-muted/40 hover:bg-muted/40">
                          <TableHead className={USER_TABLE_STICKY_EMAIL_HEAD}>{t('admin.email')}</TableHead>
                          <TableHead className="min-w-[120px] px-4">{t('admin.displayName')}</TableHead>
                          <TableHead className="min-w-[120px] px-4">{t('admin.role')}</TableHead>
                          <TableHead className="min-w-[88px] px-4">{t('admin.status')}</TableHead>
                          {billingEnabled && (
                            <>
                              <TableHead className="min-w-[96px] whitespace-nowrap px-4">{t('admin.plan')}</TableHead>
                              <TableHead className="min-w-[104px] whitespace-nowrap px-4">{t('admin.creditsBalance')}</TableHead>
                            </>
                          )}
                          <TableHead className="min-w-[140px] whitespace-nowrap px-4">{t('admin.created')}</TableHead>
                          <TableHead className={USER_TABLE_STICKY_ACTIONS_HEAD}>{t('admin.actions')}</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody
                        className={cn('bg-card transition-opacity', users.isFetching && 'opacity-60')}
                      >
                        {userRows.map((u) => (
                          <UserAdminRow
                            key={u.uid}
                            user={u}
                            locale={locale}
                            currentUid={profile?.uid}
                            isSuperAdmin={isSuperAdmin}
                            billingEnabled={billingEnabled}
                            planOptions={planOptions}
                          />
                        ))}
                      </TableBody>
                    </Table>
                  )}
                </CardContent>
                {userPages > 1 && (
                  <CardFooter className="flex flex-wrap items-center justify-between gap-3 border-t border-border bg-muted/20 px-6 py-4">
                    <p className="text-sm text-muted-foreground">
                      {t('admin.paginationSummary', {
                        from: (userCurrentPage - 1) * userLimit + 1,
                        to: Math.min(userCurrentPage * userLimit, userTotal),
                        total: userTotal,
                      })}
                    </p>
                    <div className="flex items-center gap-2">
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        className="bg-background"
                        disabled={userCurrentPage <= 1 || users.isFetching}
                        onClick={() => setUserPage((p) => Math.max(1, p - 1))}
                      >
                        {t('admin.prevPage')}
                      </Button>
                      <span className="min-w-[4.5rem] text-center text-sm tabular-nums text-muted-foreground">
                        {userCurrentPage} / {userPages}
                      </span>
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        className="bg-background"
                        disabled={userCurrentPage >= userPages || users.isFetching}
                        onClick={() => setUserPage((p) => p + 1)}
                      >
                        {t('admin.nextPage')}
                      </Button>
                    </div>
                  </CardFooter>
                )}
              </>
            )}
          </Card>
        </TabsContent>

        <TabsContent value="audit" className="mt-0">
          <Card className="overflow-hidden bg-card shadow-sm">
            <CardHeader className="border-b border-border bg-muted/30">
              <div className="flex flex-wrap items-center gap-2">
                <CardTitle className="font-serif text-lg">{t('admin.tabs.audit')}</CardTitle>
                {audit.isFetching && (
                  <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" aria-hidden />
                )}
              </div>
              <CardDescription>{t('admin.count', { count: auditTotal })}</CardDescription>
              <div className="flex flex-wrap items-center gap-x-6 gap-y-3 pt-3">
                <div className="flex items-center gap-2.5">
                  <label
                    className="shrink-0 text-sm text-muted-foreground"
                    htmlFor="audit-event-type"
                  >
                    {t('admin.eventType')}
                  </label>
                  <select
                    id="audit-event-type"
                    className="h-9 min-w-[180px] rounded-md border border-input bg-background px-3 text-sm shadow-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50"
                    value={auditEventType}
                    disabled={audit.isFetching}
                    onChange={(e) => {
                      setAuditEventType(e.target.value);
                      setAuditPage(1);
                    }}
                  >
                    <option value="">{t('admin.filterAll')}</option>
                    {AUDIT_EVENT_TYPES.map((type) => (
                      <option key={type} value={type}>
                        {type}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="flex items-center gap-2.5">
                  <label className="shrink-0 text-sm text-muted-foreground" htmlFor="audit-email">
                    {t('admin.email')}
                  </label>
                  <Input
                    id="audit-email"
                    type="search"
                    className="h-9 w-52 bg-background"
                    placeholder={t('admin.auditEmailPlaceholder')}
                    value={auditEmailInput}
                    disabled={audit.isFetching}
                    onChange={(e) => setAuditEmailInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        setAuditEmail(auditEmailInput);
                        setAuditPage(1);
                      }
                    }}
                  />
                  <Button
                    type="button"
                    variant="outline"
                    className="h-9 shrink-0 bg-background"
                    disabled={audit.isFetching}
                    onClick={() => {
                      setAuditEmail(auditEmailInput);
                      setAuditPage(1);
                    }}
                  >
                    {audit.isFetching ? (
                      <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" />
                    ) : null}
                    {t('admin.filterApply')}
                  </Button>
                </div>
                <div className="flex items-center gap-2.5">
                  <label
                    className="shrink-0 text-sm text-muted-foreground"
                    htmlFor="audit-page-size"
                  >
                    {t('admin.pageSize')}
                  </label>
                  <select
                    id="audit-page-size"
                    className="h-9 rounded-md border border-input bg-background px-3 text-sm shadow-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50"
                    value={auditPageSize}
                    disabled={audit.isFetching}
                    onChange={(e) => {
                      setAuditPageSize(Number(e.target.value));
                      setAuditPage(1);
                    }}
                  >
                    {AUDIT_PAGE_SIZES.map((size) => (
                      <option key={size} value={size}>
                        {size}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
            </CardHeader>

            {audit.isError ? (
              <CardContent className="py-16 text-center text-sm text-destructive">
                {audit.error?.message || t('admin.loadError')}
              </CardContent>
            ) : audit.isLoading && !audit.data ? (
              <CardContent className="flex items-center justify-center gap-2 py-16 text-muted-foreground">
                <Loader2 className="h-5 w-5 animate-spin" />
                <span>{t('admin.loading')}</span>
              </CardContent>
            ) : (
              <>
                <CardContent className="relative p-0">
                  {audit.isFetching && (
                    <div
                      className="pointer-events-none absolute inset-0 z-10 bg-background/40"
                      aria-hidden
                    />
                  )}
                  {auditRows.length === 0 ? (
                    <div className="py-16 text-center text-sm text-muted-foreground">
                      {t('admin.empty.audit')}
                    </div>
                  ) : (
                    <Table>
                      <TableHeader>
                        <TableRow className="bg-muted/40 hover:bg-muted/40">
                          <TableHead className="px-4">{t('admin.time')}</TableHead>
                          <TableHead className="px-4">{t('admin.eventType')}</TableHead>
                          <TableHead className="px-4">{t('admin.workflow')}</TableHead>
                          <TableHead className="px-4">{t('admin.email')}</TableHead>
                          <TableHead className="px-4">{t('admin.userId')}</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody
                        className={cn('bg-card transition-opacity', audit.isFetching && 'opacity-60')}
                      >
                        {auditRows.map((e) => (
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
                            <TableCell className="max-w-[200px] truncate px-4">
                              {e.user_email || '—'}
                            </TableCell>
                            <TableCell className="px-4">
                              <CopyableUserId userId={e.user_id} />
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  )}
                </CardContent>
                {auditPages > 1 && (
                  <CardFooter className="flex flex-wrap items-center justify-between gap-3 border-t border-border bg-muted/20 px-6 py-4">
                    <p className="text-sm text-muted-foreground">
                      {t('admin.paginationSummary', {
                        from: (auditCurrentPage - 1) * auditLimit + 1,
                        to: Math.min(auditCurrentPage * auditLimit, auditTotal),
                        total: auditTotal,
                      })}
                    </p>
                    <div className="flex items-center gap-2">
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        className="bg-background"
                        disabled={auditCurrentPage <= 1 || audit.isFetching}
                        onClick={() => setAuditPage((p) => Math.max(1, p - 1))}
                      >
                        {t('admin.prevPage')}
                      </Button>
                      <span className="min-w-[4.5rem] text-center text-sm tabular-nums text-muted-foreground">
                        {auditCurrentPage} / {auditPages}
                      </span>
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        className="bg-background"
                        disabled={auditCurrentPage >= auditPages || audit.isFetching}
                        onClick={() => setAuditPage((p) => p + 1)}
                      >
                        {t('admin.nextPage')}
                      </Button>
                    </div>
                  </CardFooter>
                )}
              </>
            )}
          </Card>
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

function CopyableUserId({ userId }) {
  const { t } = useTranslation();
  const [copied, setCopied] = useState(false);

  if (!userId) {
    return <span className="text-muted-foreground">—</span>;
  }

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(userId);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      /* clipboard unavailable */
    }
  };

  return (
    <div className="flex items-center gap-0.5">
      <span
        className="max-w-[148px] truncate font-mono text-xs text-muted-foreground"
        title={userId}
      >
        {userId}
      </span>
      <Button
        type="button"
        variant="ghost"
        size="icon"
        className="h-7 w-7 shrink-0 text-muted-foreground hover:text-foreground"
        aria-label={copied ? t('admin.copiedUserId') : t('admin.copyUserId')}
        title={copied ? t('admin.copiedUserId') : t('admin.copyUserId')}
        onClick={handleCopy}
      >
        {copied ? <Check className="h-3.5 w-3.5 text-primary" /> : <Copy className="h-3.5 w-3.5" />}
      </Button>
    </div>
  );
}

function UserAdminRow({ user, locale, currentUid, isSuperAdmin, billingEnabled, planOptions }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const isSelf = user.uid === currentUid;
  const [pendingRole, setPendingRole] = useState(null);
  const [pendingStatus, setPendingStatus] = useState(null);
  const [pendingCredits, setPendingCredits] = useState(false);
  const [pendingPlan, setPendingPlan] = useState(null);
  const [creditDelta, setCreditDelta] = useState('');
  const [creditNote, setCreditNote] = useState('');
  const [selectedPlanId, setSelectedPlanId] = useState(user.billing?.plan_id ?? 'free');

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
      setPendingRole(null);
      setPendingStatus(null);
    },
  });

  const adjustCredits = useMutation({
    mutationFn: (body) =>
      apiJson(`/api/admin/users/${user.uid}/billing/credits`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin', 'users'] });
      queryClient.invalidateQueries({ queryKey: ['admin', 'audit'] });
      setPendingCredits(false);
      setCreditDelta('');
      setCreditNote('');
    },
  });

  const changePlan = useMutation({
    mutationFn: (body) =>
      apiJson(`/api/admin/users/${user.uid}/billing/plan`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['admin', 'users'] });
      queryClient.invalidateQueries({ queryKey: ['admin', 'audit'] });
      setPendingPlan(null);
    },
  });

  const openStatusConfirm = () => {
    setPendingStatus(user.status === 'suspended' ? 'active' : 'suspended');
  };

  const confirmStatusChange = () => {
    if (!pendingStatus) return;
    update.mutate({ status: pendingStatus });
  };

  const handleRoleSelect = (nextRole) => {
    if (nextRole === user.role) return;
    setPendingRole(nextRole);
  };

  const confirmRoleChange = () => {
    if (!pendingRole) return;
    update.mutate({ role: pendingRole });
  };

  const openCreditsDialog = () => {
    setCreditDelta('');
    setCreditNote('');
    setPendingCredits(true);
  };

  const confirmCreditsChange = () => {
    const delta = Number.parseInt(creditDelta, 10);
    if (!Number.isFinite(delta) || delta === 0) return;
    adjustCredits.mutate({ delta, note: creditNote.trim() || null });
  };

  const openPlanDialog = () => {
    setSelectedPlanId(user.billing?.plan_id ?? 'free');
    setPendingPlan(user.billing?.plan_id ?? 'free');
  };

  const confirmPlanChange = () => {
    if (!selectedPlanId || selectedPlanId === user.billing?.plan_id) {
      setPendingPlan(null);
      return;
    }
    changePlan.mutate({ plan_id: selectedPlanId });
  };

  const billingBusy = adjustCredits.isPending || changePlan.isPending;

  return (
    <>
      <TableRow className={cn('group bg-card', user.status === 'suspended' && 'bg-destructive/5')}>
        <TableCell
          className={cn(
            USER_TABLE_STICKY_EMAIL_CELL,
            user.status === 'suspended' && 'bg-destructive/5 group-hover:bg-destructive/10',
          )}
          title={user.email || undefined}
        >
          <span className="block truncate">{user.email || '—'}</span>
        </TableCell>
        <TableCell className="px-4 text-muted-foreground">{user.display_name || '—'}</TableCell>
        <TableCell className="px-4">
          {isSuperAdmin && !isSelf ? (
            <select
              className="h-8 max-w-[140px] rounded-md border border-input bg-background px-2 text-xs shadow-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50"
              value={user.role}
              disabled={update.isPending}
              onChange={(e) => handleRoleSelect(e.target.value)}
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
        {billingEnabled && (
          <>
            <TableCell className="px-4">
              <Badge variant="outline" className="bg-background font-normal whitespace-nowrap">
                {planLabel(user.billing?.plan_id, t)}
              </Badge>
            </TableCell>
            <TableCell className="whitespace-nowrap px-4 tabular-nums text-muted-foreground">
              {user.billing?.balance ?? '—'}
            </TableCell>
          </>
        )}
        <TableCell className="whitespace-nowrap px-4 tabular-nums text-muted-foreground">
          {formatDate(user.created_at, locale)}
        </TableCell>
        <TableCell
          className={cn(
            USER_TABLE_STICKY_ACTIONS_CELL,
            user.status === 'suspended' && 'bg-destructive/5 group-hover:bg-destructive/5',
          )}
        >
          <div className="flex justify-end gap-1">
            {isSelf ? (
              <span className="px-1 text-xs text-muted-foreground" title={t('admin.selfHint')}>
                {t('admin.selfHint')}
              </span>
            ) : (
              <>
                {billingEnabled && (
                  <>
                    <AdminActionButton
                      label={t('admin.adjustCredits')}
                      disabled={billingBusy || update.isPending}
                      onClick={openCreditsDialog}
                    >
                      {adjustCredits.isPending ? (
                        <Loader2 className="h-4 w-4 animate-spin" />
                      ) : (
                        <Coins className="h-4 w-4" />
                      )}
                    </AdminActionButton>
                    {isSuperAdmin && (
                      <AdminActionButton
                        label={t('admin.changePlan')}
                        disabled={billingBusy || update.isPending}
                        onClick={openPlanDialog}
                      >
                        {changePlan.isPending ? (
                          <Loader2 className="h-4 w-4 animate-spin" />
                        ) : (
                          <Sparkles className="h-4 w-4" />
                        )}
                      </AdminActionButton>
                    )}
                  </>
                )}
                <AdminActionButton
                  label={user.status === 'suspended' ? t('admin.unsuspend') : t('admin.suspend')}
                  variant="outline"
                  className={
                    user.status === 'suspended'
                      ? 'text-primary hover:bg-primary/10 hover:text-primary'
                      : 'text-destructive hover:bg-destructive/10 hover:text-destructive'
                  }
                  disabled={update.isPending || billingBusy}
                  onClick={openStatusConfirm}
                >
                  {update.isPending ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : user.status === 'suspended' ? (
                    <UserCheck className="h-4 w-4" />
                  ) : (
                    <Ban className="h-4 w-4" />
                  )}
                </AdminActionButton>
              </>
            )}
          </div>
        </TableCell>
      </TableRow>

      <Dialog open={!!pendingRole} onOpenChange={(open) => !open && !update.isPending && setPendingRole(null)}>
        <DialogContent className="max-w-sm">
          <DialogHeader>
            <DialogTitle>{t('admin.roleChangeConfirmTitle')}</DialogTitle>
          </DialogHeader>
          <p className="text-sm text-muted-foreground">
            {t('admin.roleChangeConfirmBody', {
              email: user.email || user.uid,
              fromRole: roleLabel(user.role, t),
              toRole: pendingRole ? roleLabel(pendingRole, t) : '',
            })}
          </p>
          <DialogFooter>
            <Button
              variant="outline"
              disabled={update.isPending}
              onClick={() => setPendingRole(null)}
            >
              {t('common.close')}
            </Button>
            <Button disabled={update.isPending} onClick={confirmRoleChange}>
              {update.isPending ? <Loader2 className="mr-1.5 h-4 w-4 animate-spin" /> : null}
              {t('admin.roleChangeConfirm')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog
        open={!!pendingStatus}
        onOpenChange={(open) => !open && !update.isPending && setPendingStatus(null)}
      >
        <DialogContent className="max-w-sm">
          <DialogHeader>
            <DialogTitle>
              {pendingStatus === 'suspended'
                ? t('admin.suspendConfirmTitle')
                : t('admin.unsuspendConfirmTitle')}
            </DialogTitle>
          </DialogHeader>
          <p className="text-sm text-muted-foreground">
            {t(
              pendingStatus === 'suspended'
                ? 'admin.suspendConfirmBody'
                : 'admin.unsuspendConfirmBody',
              { email: user.email || user.uid },
            )}
          </p>
          <DialogFooter>
            <Button
              variant="outline"
              disabled={update.isPending}
              onClick={() => setPendingStatus(null)}
            >
              {t('common.close')}
            </Button>
            <Button
              variant={pendingStatus === 'suspended' ? 'destructive' : 'default'}
              disabled={update.isPending}
              onClick={confirmStatusChange}
            >
              {update.isPending ? <Loader2 className="mr-1.5 h-4 w-4 animate-spin" /> : null}
              {pendingStatus === 'suspended'
                ? t('admin.suspendConfirm')
                : t('admin.unsuspendConfirm')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog
        open={pendingCredits}
        onOpenChange={(open) => !open && !adjustCredits.isPending && setPendingCredits(false)}
      >
        <DialogContent className="max-w-sm">
          <DialogHeader>
            <DialogTitle>{t('admin.adjustCreditsTitle')}</DialogTitle>
          </DialogHeader>
          <p className="text-sm text-muted-foreground">
            {t('admin.adjustCreditsBody', { email: user.email || user.uid })}
          </p>
          <div className="space-y-3">
            <div className="space-y-1.5">
              <Label htmlFor={`credit-delta-${user.uid}`}>{t('admin.adjustCreditsDelta')}</Label>
              <Input
                id={`credit-delta-${user.uid}`}
                type="number"
                value={creditDelta}
                onChange={(e) => setCreditDelta(e.target.value)}
                placeholder="100"
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor={`credit-note-${user.uid}`}>{t('admin.adjustCreditsNote')}</Label>
              <Textarea
                id={`credit-note-${user.uid}`}
                rows={2}
                value={creditNote}
                onChange={(e) => setCreditNote(e.target.value)}
              />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" disabled={adjustCredits.isPending} onClick={() => setPendingCredits(false)}>
              {t('common.close')}
            </Button>
            <Button disabled={adjustCredits.isPending} onClick={confirmCreditsChange}>
              {adjustCredits.isPending ? <Loader2 className="mr-1.5 h-4 w-4 animate-spin" /> : null}
              {t('admin.adjustCreditsConfirm')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog
        open={pendingPlan !== null}
        onOpenChange={(open) => !open && !changePlan.isPending && setPendingPlan(null)}
      >
        <DialogContent className="max-w-sm">
          <DialogHeader>
            <DialogTitle>{t('admin.changePlanTitle')}</DialogTitle>
          </DialogHeader>
          <p className="text-sm text-muted-foreground">
            {t('admin.changePlanBody', { email: user.email || user.uid })}
          </p>
          <div className="space-y-1.5">
            <Label htmlFor={`plan-select-${user.uid}`}>{t('admin.changePlanSelect')}</Label>
            <select
              id={`plan-select-${user.uid}`}
              className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm shadow-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
              value={selectedPlanId}
              onChange={(e) => setSelectedPlanId(e.target.value)}
            >
              {planOptions.map((plan) => (
                <option key={plan.plan_id} value={plan.plan_id}>
                  {planLabel(plan.plan_id, t)}
                </option>
              ))}
            </select>
          </div>
          <DialogFooter>
            <Button variant="outline" disabled={changePlan.isPending} onClick={() => setPendingPlan(null)}>
              {t('common.close')}
            </Button>
            <Button disabled={changePlan.isPending} onClick={confirmPlanChange}>
              {changePlan.isPending ? <Loader2 className="mr-1.5 h-4 w-4 animate-spin" /> : null}
              {t('admin.changePlanConfirm')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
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
