import { useTranslation } from 'react-i18next';
import { Card, CardContent } from '@/components/ui/card';

const HIGHLIGHTS = ['highlight1', 'highlight2', 'highlight3'];

export default function ProjectOverviewPage() {
  const { t } = useTranslation();
  const contactEmail = t('about.contactEmail');

  return (
    <div className="mx-auto max-w-3xl space-y-8">
      <section className="space-y-4">
        <header className="space-y-2">
          <p className="text-xs font-medium uppercase tracking-[0.2em] text-primary">{t('about.eyebrow')}</p>
          <h1 className="font-serif text-4xl font-semibold">{t('about.title')}</h1>
        </header>

        <Card>
          <CardContent className="space-y-8 pt-6 text-muted-foreground leading-relaxed">
            <p>{t('about.intro')}</p>

            <div className="space-y-5">
              <h2 className="font-serif text-xl font-semibold text-foreground">{t('about.highlightsTitle')}</h2>
              {HIGHLIGHTS.map((key) => (
                <div key={key} className="space-y-2">
                  <h3 className="text-lg font-semibold text-foreground">{t(`about.${key}Title`)}</h3>
                  <p>{t(`about.${key}Body`)}</p>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      </section>

      <section className="space-y-4">
        <h2 className="font-serif text-2xl font-semibold">{t('about.contactTitle')}</h2>

        <Card>
          <CardContent className="pt-6">
            <dl className="m-0 flex items-center gap-3 text-sm">
              <dt className="shrink-0 font-medium text-foreground">{t('about.contactEmailLabel')}</dt>
              <dd className="m-0">
                <a href={`mailto:${contactEmail}`} className="text-primary hover:underline">
                  {contactEmail}
                </a>
              </dd>
            </dl>
          </CardContent>
        </Card>
      </section>
    </div>
  );
}
