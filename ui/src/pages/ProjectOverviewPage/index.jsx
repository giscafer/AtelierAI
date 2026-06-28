import { Trans, useTranslation } from 'react-i18next';
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from '@/components/ui/accordion';
import { Card, CardContent } from '@/components/ui/card';
import { MET_LINK_TRANS_COMPONENTS } from '@/config/metMuseumLink.jsx';

const HIGHLIGHTS = ['highlight1', 'highlight2', 'highlight3'];
const WORKFLOWS = ['workflow1', 'workflow2', 'workflow3'];
const AUDIENCES = ['audience1', 'audience2', 'audience3', 'audience4'];
const FAQ_ITEMS = ['faq1', 'faq2', 'faq3', 'faq4'];

const MET_LINK_I18N_KEYS = new Set(['about.workflow1Body', 'about.faq1A']);

function renderAboutText(t, i18nKey) {
  if (MET_LINK_I18N_KEYS.has(i18nKey)) {
    return <Trans i18nKey={i18nKey} components={MET_LINK_TRANS_COMPONENTS} />;
  }
  return t(i18nKey);
}

export default function ProjectOverviewPage() {
  const { t } = useTranslation();
  const contactEmail = t('about.contactEmail');

  return (
    <article className="mx-auto max-w-3xl space-y-8">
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

      <section className="space-y-4" aria-labelledby="workflows-heading">
        <h2 id="workflows-heading" className="font-serif text-2xl font-semibold">
          {t('about.workflowsTitle')}
        </h2>
        <div className="space-y-4">
          {WORKFLOWS.map((key) => (
            <Card key={key}>
              <CardContent className="space-y-2 pt-6 text-muted-foreground leading-relaxed">
                <h3 className="text-lg font-semibold text-foreground">{t(`about.${key}Title`)}</h3>
                <p>{renderAboutText(t, `about.${key}Body`)}</p>
              </CardContent>
            </Card>
          ))}
        </div>
      </section>

      <section className="space-y-4" aria-labelledby="audience-heading">
        <h2 id="audience-heading" className="font-serif text-2xl font-semibold">
          {t('about.audienceTitle')}
        </h2>
        <Card>
          <CardContent className="grid gap-6 pt-6 sm:grid-cols-2">
            {AUDIENCES.map((key) => (
              <div key={key} className="space-y-1.5">
                <h3 className="font-medium text-foreground">{t(`about.${key}Title`)}</h3>
                <p className="text-sm text-muted-foreground leading-relaxed">{t(`about.${key}Body`)}</p>
              </div>
            ))}
          </CardContent>
        </Card>
      </section>

      <section className="space-y-4" aria-labelledby="faq-heading">
        <h2 id="faq-heading" className="font-serif text-2xl font-semibold">
          {t('about.faqTitle')}
        </h2>
        <Accordion type="single" collapsible className="rounded-lg border border-border bg-card px-4">
          {FAQ_ITEMS.map((key) => (
            <AccordionItem key={key} value={key}>
              <AccordionTrigger className="text-left text-foreground hover:no-underline">
                {t(`about.${key}Q`)}
              </AccordionTrigger>
              <AccordionContent className="text-muted-foreground leading-relaxed">
                {renderAboutText(t, `about.${key}A`)}
              </AccordionContent>
            </AccordionItem>
          ))}
        </Accordion>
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
    </article>
  );
}
