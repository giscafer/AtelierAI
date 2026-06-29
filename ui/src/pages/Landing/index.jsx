import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router';
import { Trans, useTranslation } from 'react-i18next';
import { ArrowRight, Images, Layers, Sparkles, WandSparkles } from 'lucide-react';

import LanguageSwitcher from '@/components/LanguageSwitcher/index.jsx';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { LANDING_OG_IMAGE, SALES_CONTACT_EMAIL, SITE_NAME, SITE_URL, TECH_CONTACT_EMAIL } from '@/config/site.js';
import { MET_LINK_TRANS_COMPONENTS } from '@/config/metMuseumLink.jsx';
import { usePageMeta } from '@/hooks/usePageMeta.js';
import AppIconSVG from '@/Assets/logo.svg';

const WORKFLOW_CARDS = [
  {
    to: '/design-studio',
    icon: WandSparkles,
    titleKey: 'workflowDesignTitle',
    bodyKey: 'workflowDesignBody',
    image: '/images/moodboard.png',
    imageAltKey: 'demoMoodboardAlt',
    span: 'lg:col-span-7',
  },
  {
    to: '/panorama-weaver',
    icon: Sparkles,
    titleKey: 'workflowWeaverTitle',
    bodyKey: 'workflowWeaverBody',
    image: '/images/garment_image_lace.png',
    imageAltKey: 'demoWeaverAlt',
    span: 'lg:col-span-5',
  },
  {
    to: '/garment-three-view',
    icon: Layers,
    titleKey: 'workflowThreeViewTitle',
    bodyKey: 'workflowThreeViewBody',
    image: '/images/garment_side_view.png',
    imageAltKey: 'demoThreeViewAlt',
    span: 'lg:col-span-5',
  },
  {
    to: '/library',
    icon: Images,
    titleKey: 'workflowLibraryTitle',
    bodyKey: 'workflowLibraryBody',
    image: '/images/design_studio.png',
    imageAltKey: 'demoLibraryAlt',
    span: 'lg:col-span-7',
  },
];

const TRUST_ITEMS = [
  { titleKey: 'trust1Title', bodyKey: 'trust1Body' },
  { titleKey: 'trust2Title', bodyKey: 'trust2Body' },
  { titleKey: 'trust3Title', bodyKey: 'trust3Body' },
];

export default function LandingPage() {
  const { t, i18n } = useTranslation();
  const [contactOpen, setContactOpen] = useState(false);

  useEffect(() => {
    document.documentElement.lang = i18n.resolvedLanguage?.startsWith('zh') ? 'zh-CN' : 'en';
  }, [i18n.resolvedLanguage]);

  const jsonLd = useMemo(() => {
    const inLanguage = i18n.resolvedLanguage?.startsWith('zh') ? 'zh-CN' : 'en';

    return {
      '@context': 'https://schema.org',
      '@graph': [
        {
          '@type': 'WebSite',
          name: SITE_NAME,
          url: SITE_URL,
          inLanguage,
          description: t('seo.landing.description'),
        },
        {
          '@type': 'SoftwareApplication',
          name: SITE_NAME,
          applicationCategory: 'DesignApplication',
          operatingSystem: 'Web',
          url: SITE_URL,
          inLanguage,
          description: t('seo.landing.description'),
          image: `${SITE_URL}${LANDING_OG_IMAGE}`,
          offers: { '@type': 'Offer', price: '0', priceCurrency: 'USD' },
          featureList: [
            t('landing.workflowDesignTitle'),
            t('landing.workflowWeaverTitle'),
            t('landing.workflowThreeViewTitle'),
          ],
        },
      ],
    };
  }, [t, i18n.resolvedLanguage]);

  usePageMeta({
    title: t('seo.landing.title'),
    description: t('seo.landing.description'),
    keywords: t('seo.landing.keywords'),
    path: '',
    image: LANDING_OG_IMAGE,
    jsonLd,
  });

  return (
    <div className="min-h-[100dvh] bg-background text-foreground">
      <header className="sticky top-0 z-40 border-b border-border/80 bg-background/90 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
          <Link to="/" className="flex items-center gap-2.5 shrink-0">
            <img src={AppIconSVG} alt={t('common.brand')} className="h-9 w-10 rounded-md p-0.5" />
            <span className="font-serif text-lg font-semibold leading-none">{t('common.brand')}</span>
          </Link>

          <nav className="hidden items-center gap-1 lg:flex" aria-label={t('landing.navLabel')}>
            <Link
              to="/design-studio"
              className="rounded-md px-3 py-2 text-sm text-muted-foreground transition-colors hover:text-foreground"
            >
              {t('nav.designStudio')}
            </Link>
            <Link
              to="/panorama-weaver"
              className="rounded-md px-3 py-2 text-sm text-muted-foreground transition-colors hover:text-foreground"
            >
              {t('nav.panoramaWeaver')}
            </Link>
            <Link
              to="/garment-three-view"
              className="rounded-md px-3 py-2 text-sm text-muted-foreground transition-colors hover:text-foreground"
            >
              {t('nav.garmentThreeView')}
            </Link>
            <Link
              to="/library"
              className="rounded-md px-3 py-2 text-sm text-muted-foreground transition-colors hover:text-foreground"
            >
              {t('nav.library')}
            </Link>
            <Link
              to="/about"
              className="rounded-md px-3 py-2 text-sm text-muted-foreground transition-colors hover:text-foreground"
            >
              {t('nav.about')}
            </Link>
          </nav>

          <div className="flex items-center gap-2">
            <LanguageSwitcher />
            <Button asChild size="sm" className="hidden sm:inline-flex">
              <Link to="/design-studio">{t('landing.heroCta')}</Link>
            </Button>
          </div>
        </div>
      </header>

      <main>
        <section className="mx-auto max-w-7xl px-4 pt-12 pb-16 sm:px-6 sm:pt-16 lg:px-8 lg:pb-24">
          <div className="grid items-center gap-10 lg:grid-cols-2 lg:gap-14">
            <div className="space-y-6 lg:pr-4">
              <h1 className="font-serif text-4xl font-semibold leading-[1.08] sm:text-5xl lg:text-6xl">
                {t('landing.heroTitle')}
              </h1>
              <p className="max-w-[65ch] text-base font-medium leading-relaxed text-foreground/90 sm:text-lg">
                {t('landing.heroLead')}
              </p>
              <p className="max-w-[65ch] text-base leading-relaxed text-muted-foreground sm:text-lg">
                {t('landing.heroSubtitle')}
              </p>
              <div className="flex flex-wrap items-center gap-3">
                <Button asChild size="lg" className="group">
                  <Link to="/design-studio">
                    {t('landing.heroCta')}
                    <ArrowRight className="transition-transform group-hover:translate-x-0.5" />
                  </Link>
                </Button>
                <Button asChild variant="outline" size="lg">
                  <Link to="/about">{t('landing.heroSecondary')}</Link>
                </Button>
              </div>
            </div>

            <div className="relative">
              <div className="overflow-hidden rounded-2xl border border-border bg-card shadow-[0_24px_80px_oklch(0.22_0.02_30/0.12)]">
                <img
                  src="/images/weaver_grid_image.png"
                  // src="/images/design_studio.png"
                  alt={t('landing.heroImageAlt')}
                  className="aspect-[4/5] w-full object-cover object-top"
                  width={1000}
                  height={1200}
                  loading="eager"
                />
              </div>
              <div
                className="absolute -bottom-4 -left-4 hidden max-w-[220px] rounded-xl border border-border bg-card/95 p-4 shadow-lg sm:block lg:-left-6"
                aria-hidden="true"
              >
                <p className="font-serif text-lg font-semibold leading-tight">{t('landing.heroStat')}</p>
                <p className="mt-1 text-xs text-muted-foreground">{t('landing.heroStatLabel')}</p>
              </div>
            </div>
          </div>
        </section>

        <section className="border-t border-border bg-card/30" aria-labelledby="demo-heading">
          <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8 lg:py-20">
            <div className="mb-8 max-w-2xl">
              <h2 id="demo-heading" className="font-serif text-3xl font-semibold sm:text-4xl">
                {t('landing.demoTitle')}
              </h2>
              <p className="mt-3 text-muted-foreground leading-relaxed">{t('landing.demoSubtitle')}</p>
            </div>
            <div className="overflow-hidden rounded-2xl border border-border bg-card shadow-md">
              <video
                className="aspect-video w-full bg-muted object-cover"
                src="/videos/design-studio.mp4"
                poster="/images/moodboard.png"
                controls
                playsInline
                preload="metadata"
                aria-label={t('landing.demoVideoAlt')}
              >
                {t('landing.demoVideoAlt')}
              </video>
            </div>
          </div>
        </section>

        <section className="border-t border-border bg-card/40" aria-labelledby="workflows-heading">
          <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8 lg:py-24">
            <div className="mb-10 max-w-2xl">
              <h2 id="workflows-heading" className="font-serif text-3xl font-semibold sm:text-4xl">
                {t('landing.workflowsTitle')}
              </h2>
              <p className="mt-3 text-muted-foreground leading-relaxed">{t('landing.workflowsSubtitle')}</p>
            </div>

            <div className="grid gap-5 lg:grid-cols-12">
              {WORKFLOW_CARDS.map((card) => {
                const { to, icon: WorkflowIcon, titleKey, bodyKey, image, imageAltKey, span } = card;
                return (
                <Link
                  key={to}
                  to={to}
                  className={`group relative overflow-hidden rounded-2xl border border-border bg-card transition-all hover:border-primary/30 hover:shadow-md ${span}`}
                >
                  <div className="grid sm:grid-cols-2">
                    <div className="relative min-h-[200px] sm:min-h-[240px]">
                      <img
                        src={image}
                        alt={t(`landing.${imageAltKey}`)}
                        className="absolute inset-0 h-full w-full object-cover object-top transition-transform duration-500 group-hover:scale-[1.03]"
                        loading="lazy"
                      />
                      <div className="absolute inset-0 bg-gradient-to-t from-card/80 via-card/20 to-transparent sm:bg-gradient-to-r" />
                    </div>
                    <div className="flex flex-col justify-center gap-3 p-6 sm:p-8">
                      <WorkflowIcon className="h-5 w-5 text-primary" strokeWidth={1.75} />
                      <h3 className="font-serif text-xl font-semibold">{t(`landing.${titleKey}`)}</h3>
                      <p className="text-sm leading-relaxed text-muted-foreground">{t(`landing.${bodyKey}`)}</p>
                      <span className="inline-flex items-center gap-1 text-sm font-medium text-primary">
                        {t('landing.explore')}
                        <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
                      </span>
                    </div>
                  </div>
                </Link>
                );
              })}
            </div>
          </div>
        </section>

        <section className="border-t border-border" aria-labelledby="trust-heading">
          <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8 lg:py-20">
            <h2 id="trust-heading" className="font-serif text-3xl font-semibold sm:text-4xl">
              {t('landing.trustTitle')}
            </h2>
            <div className="mt-10 grid gap-8 md:grid-cols-3">
              {TRUST_ITEMS.map(({ titleKey, bodyKey }) => (
                <div key={titleKey} className="space-y-3 border-t border-border pt-6">
                  <h3 className="font-serif text-xl font-semibold">{t(`landing.${titleKey}`)}</h3>
                  <p className="text-sm leading-relaxed text-muted-foreground">
                    <Trans
                      i18nKey={`landing.${bodyKey}`}
                      components={MET_LINK_TRANS_COMPONENTS}
                    />
                  </p>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section className="border-t border-border bg-primary text-primary-foreground">
          <div className="mx-auto flex max-w-7xl flex-col items-start justify-between gap-6 px-4 py-14 sm:px-6 lg:flex-row lg:items-center lg:px-8 lg:py-16">
            <div className="max-w-2xl space-y-2">
              <h2 className="font-serif text-2xl font-semibold sm:text-3xl">{t('landing.ctaTitle')}</h2>
              <p className="text-primary-foreground/85 leading-relaxed">{t('landing.ctaBody')}</p>
            </div>
            <Button asChild size="lg" variant="secondary" className="shrink-0">
              <Link to="/design-studio">{t('landing.heroCta')}</Link>
            </Button>
          </div>
        </section>
      </main>

      <footer className="border-t border-border">
        <div className="mx-auto flex max-w-7xl flex-col gap-4 px-4 py-8 text-sm text-muted-foreground sm:flex-row sm:items-center sm:justify-between sm:px-6 lg:px-8">
          <p>{t('landing.footer', { year: new Date().getFullYear() })}</p>
          <div className="flex flex-wrap gap-4">
            <Link to="/about" className="hover:text-foreground">{t('nav.about')}</Link>
            <Link to="/library" className="hover:text-foreground">{t('nav.library')}</Link>
            <button
              type="button"
              className="hover:text-foreground"
              onClick={() => setContactOpen(true)}
            >
              {t('landing.footerContact')}
            </button>
          </div>
        </div>
      </footer>

      <Dialog open={contactOpen} onOpenChange={setContactOpen}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>{t('landing.contactDialogTitle')}</DialogTitle>
          </DialogHeader>
          <div className="space-y-4 text-sm">
            <div className="space-y-1">
              <p className="font-medium text-foreground">{t('landing.contactSalesLabel')}</p>
              <a href={`mailto:${SALES_CONTACT_EMAIL}`} className="text-primary hover:underline">
                {SALES_CONTACT_EMAIL}
              </a>
            </div>
            <div className="space-y-1">
              <p className="font-medium text-foreground">{t('landing.contactTechLabel')}</p>
              <a href={`mailto:${TECH_CONTACT_EMAIL}`} className="text-primary hover:underline">
                {TECH_CONTACT_EMAIL}
              </a>
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
