import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { Button } from '@/components/ui/button.jsx';
import { Input } from '@/components/ui/input.jsx';
import { Label } from '@/components/ui/label.jsx';
import { apiJson } from '@/lib/apiClient.js';

const CATEGORIES = ['bug', 'feature', 'billing', 'other'];

export default function FeedbackPage() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [form, setForm] = useState({ category: 'feature', title: '', body: '' });
  const [message, setMessage] = useState('');

  const { data: mine } = useQuery({
    queryKey: ['feedback', 'mine'],
    queryFn: () => apiJson('/api/feedback/mine'),
  });

  const submit = useMutation({
    mutationFn: () =>
      apiJson('/api/feedback', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(form),
      }),
    onSuccess: () => {
      setMessage(t('feedback.success'));
      setForm({ category: 'feature', title: '', body: '' });
      queryClient.invalidateQueries({ queryKey: ['feedback', 'mine'] });
    },
    onError: (err) => setMessage(err.message),
  });

  return (
    <div className="mx-auto max-w-2xl space-y-8">
      <div>
        <h1 className="font-serif text-3xl font-semibold">{t('feedback.title')}</h1>
        <p className="mt-2 text-muted-foreground">{t('feedback.subtitle')}</p>
      </div>

      <form
        className="space-y-4 rounded-xl border border-border bg-card p-6"
        onSubmit={(e) => {
          e.preventDefault();
          setMessage('');
          submit.mutate();
        }}
      >
        <div className="space-y-2">
          <Label>{t('feedback.category')}</Label>
          <select
            className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
            value={form.category}
            onChange={(e) => setForm((f) => ({ ...f, category: e.target.value }))}
          >
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {t(`feedback.categories.${c}`)}
              </option>
            ))}
          </select>
        </div>
        <div className="space-y-2">
          <Label htmlFor="title">{t('feedback.formTitle')}</Label>
          <Input
            id="title"
            value={form.title}
            onChange={(e) => setForm((f) => ({ ...f, title: e.target.value }))}
            required
            maxLength={200}
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="body">{t('feedback.formBody')}</Label>
          <textarea
            id="body"
            className="min-h-[120px] w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
            value={form.body}
            onChange={(e) => setForm((f) => ({ ...f, body: e.target.value }))}
            required
          />
        </div>
        {message && <p className="text-sm text-muted-foreground">{message}</p>}
        <Button type="submit" disabled={submit.isPending}>
          {t('feedback.submit')}
        </Button>
      </form>

      {mine?.feedback?.length > 0 && (
        <section className="space-y-3">
          <h2 className="font-serif text-xl font-semibold">{t('feedback.history')}</h2>
          <ul className="space-y-2">
            {mine.feedback.map((item) => (
              <li key={item.id} className="rounded-lg border border-border p-4 text-sm">
                <div className="flex justify-between gap-2">
                  <span className="font-medium">{item.title}</span>
                  <span className="shrink-0 text-muted-foreground">
                    {t(`feedback.statuses.${item.status}`, item.status)}
                  </span>
                </div>
                <p className="mt-1 text-muted-foreground">{item.body}</p>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
