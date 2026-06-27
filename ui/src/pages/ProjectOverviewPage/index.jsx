import { useTranslation } from 'react-i18next';
import { Card, CardContent } from '@/components/ui/card';

export default function ProjectOverviewPage() {
  const { t } = useTranslation();
  const paragraphs = ['p1', 'p2', 'p3', 'p4'];

  return (
    <div className="mx-auto max-w-3xl space-y-8">
      <header className="space-y-2">
        <p className="text-xs font-medium uppercase tracking-[0.2em] text-primary">{t('about.eyebrow')}</p>
        <h1 className="font-serif text-4xl font-semibold">{t('about.title')}</h1>
      </header>

      <Card>
        <CardContent className="space-y-5 pt-6 text-muted-foreground leading-relaxed">
          {paragraphs.map((key) => (
            <p key={key}>{t(`about.${key}`)}</p>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
