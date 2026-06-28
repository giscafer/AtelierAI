import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { Button } from '@/components/ui/button.jsx';
import { apiJson } from '@/lib/apiClient.js';

const TABS = ['dashboard', 'users', 'audit', 'feedback'];

export default function AdminPage() {
  const { t } = useTranslation();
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
    <div className="space-y-6">
      <div>
        <h1 className="font-serif text-3xl font-semibold">{t('admin.title')}</h1>
        <p className="text-muted-foreground">{t('admin.subtitle')}</p>
      </div>

      <div className="flex flex-wrap gap-2">
        {TABS.map((key) => (
          <Button
            key={key}
            variant={tab === key ? 'default' : 'secondary'}
            size="sm"
            onClick={() => setTab(key)}
          >
            {t(`admin.tabs.${key}`)}
          </Button>
        ))}
      </div>

      {tab === 'dashboard' && dashboard.data && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {[
            ['total_users', dashboard.data.total_users],
            ['dau', dashboard.data.dau],
            ['wau', dashboard.data.wau],
            ['today_workflow_completes', dashboard.data.today_workflow_completes],
            ['total_estimated_cost_usd', dashboard.data.total_estimated_cost_usd],
            ['video_count', dashboard.data.video_count],
          ].map(([key, value]) => (
            <div key={key} className="rounded-xl border border-border bg-card p-4">
              <p className="text-xs uppercase tracking-wide text-muted-foreground">
                {t(`admin.metrics.${key}`)}
              </p>
              <p className="mt-2 font-serif text-2xl font-semibold">{value}</p>
            </div>
          ))}
        </div>
      )}

      {tab === 'users' && users.data && (
        <div className="overflow-x-auto rounded-xl border border-border">
          <table className="w-full text-sm">
            <thead className="bg-secondary/50 text-left">
              <tr>
                <th className="p-3">{t('admin.email')}</th>
                <th className="p-3">{t('admin.role')}</th>
                <th className="p-3">{t('admin.created')}</th>
              </tr>
            </thead>
            <tbody>
              {users.data.users.map((u) => (
                <tr key={u.uid} className="border-t border-border">
                  <td className="p-3">{u.email}</td>
                  <td className="p-3">{u.role}</td>
                  <td className="p-3 text-muted-foreground">{u.created_at?.slice(0, 10)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === 'audit' && audit.data && (
        <ul className="space-y-2 text-sm">
          {audit.data.events.map((e) => (
            <li key={e.id} className="rounded-lg border border-border p-3">
              <span className="font-medium">{e.event_type}</span>
              {e.workflow && <span className="text-muted-foreground"> · {e.workflow}</span>}
              <span className="float-right text-muted-foreground">{e.created_at?.slice(0, 19)}</span>
            </li>
          ))}
        </ul>
      )}

      {tab === 'feedback' && feedback.data && (
        <ul className="space-y-3">
          {feedback.data.feedback.map((item) => (
            <FeedbackAdminRow key={item.id} item={item} />
          ))}
        </ul>
      )}
    </div>
  );
}

function FeedbackAdminRow({ item }) {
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

  return (
    <li className="rounded-xl border border-border p-4 text-sm">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="font-medium">{item.title}</p>
          <p className="text-muted-foreground">{item.body}</p>
          <p className="mt-1 text-xs text-muted-foreground">
            {item.category} · {item.status} · {item.email || item.user_id}
          </p>
        </div>
        <div className="flex gap-2">
          {['triaged', 'done', 'closed'].map((status) => (
            <Button
              key={status}
              size="sm"
              variant="outline"
              disabled={update.isPending || item.status === status}
              onClick={() => update.mutate(status)}
            >
              {t(`admin.feedbackStatus.${status}`)}
            </Button>
          ))}
        </div>
      </div>
    </li>
  );
}
