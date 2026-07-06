import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router';
import { useTranslation } from 'react-i18next';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Loader2, WandSparkles } from 'lucide-react';

import AgentLogViewer from '@/components/AgentLogViewer/index.jsx';
import AgentArtifactGallery from '@/components/AgentArtifactGallery/index.jsx';
import ModelSelector from '@/components/ModelSelector/index.jsx';
import StateViewer from '@/components/StateViewer/index.jsx';
import { useAgentStreamContext } from '@/contexts/AgentStreamContext/index.jsx';
import {
  getStoredModelKey,
  IMAGE_MODEL_STORAGE_KEY,
} from '@/hooks/useMediaModels.js';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Textarea } from '@/components/ui/textarea';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Alert, AlertDescription } from '@/components/ui/alert';

const DESIGN_BRIEF_MAX_LENGTH = 1000;

export default function DesignStudioPage() {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const { isApiHealthy, runWorkflowJob } = useAgentStreamContext();

  const [loading, setLoading] = useState(false);
  const [tab, setTab] = useState('logs');
  const [imageModel, setImageModel] = useState(() =>
    getStoredModelKey(IMAGE_MODEL_STORAGE_KEY, 'flux-2-pro'));

  const lang = i18n.resolvedLanguage?.startsWith('zh') ? 'zh' : 'en';
  const defaultPrompt = t('home.defaultPrompt');

  const { data: cachedPrompt = defaultPrompt } = useQuery({
    queryKey: ['agentPrompt', lang],
    queryFn: () => defaultPrompt,
    staleTime: Infinity,
  });

  const [inputValue, setInputValue] = useState(cachedPrompt);

  useEffect(() => {
    setInputValue(cachedPrompt);
  }, [cachedPrompt, lang]);

  useEffect(() => {
    const timeout = setTimeout(() => {
      queryClient.setQueryData(['agentPrompt', lang], inputValue);
    }, 300);
    return () => clearTimeout(timeout);
  }, [inputValue, queryClient, lang]);

  const { data: agentLogs = [] } = useQuery({
    queryKey: ['agentLogs'],
    queryFn: () => [],
    staleTime: Infinity,
    initialData: [],
  });

  const { data: agentState = {} } = useQuery({
    queryKey: ['agentState'],
    queryFn: () => ({}),
    staleTime: Infinity,
    initialData: {},
  });

  const { data: agentArtifacts = [] } = useQuery({
    queryKey: ['agentArtifacts'],
    queryFn: () => [],
    staleTime: Infinity,
    initialData: [],
  });

  const galleryArtifacts = useMemo(
    () => agentArtifacts.filter((item) => !item.mime_type?.startsWith('video/')),
    [agentArtifacts],
  );

  const handleClick = useCallback(async () => {
    if (!isApiHealthy || loading) return;

    queryClient.setQueryData(['agentPrompt', lang], inputValue);
    queryClient.setQueryData(['agentLogs'], []);
    queryClient.setQueryData(['agentState'], {});
    queryClient.setQueryData(['agentArtifacts'], []);
    setLoading(true);
    setTab('logs');

    try {
      await runWorkflowJob(
        'start-design',
        { prompt: inputValue, image_model: imageModel },
        (event, data) => {
          if (['function_call', 'function_response', 'text_response'].includes(event)) {
            setLoading(!data?.is_final);
            queryClient.setQueryData(['agentLogs'], (prev = []) => [...prev, { event, data }]);
          }
          if (event === 'artifact' && !data?.mime_type?.startsWith('video/')) {
            queryClient.setQueryData(['agentArtifacts'], (prev = []) => [...prev, data]);
            if (data?.filename === 'generated_image.png') {
              setTab('gallery');
            }
          }
          if (event === 'state') {
            queryClient.setQueryData(['agentState'], (prev = {}) => ({ ...prev, ...data }));
          }
          if (event === 'error') {
            setLoading(false);
          }
          if (event === 'done') {
            setLoading(false);
            const artifacts = queryClient.getQueryData(['agentArtifacts']) ?? [];
            if (artifacts.some((item) => item.filename === 'generated_image.png')) {
              setTab('gallery');
            }
          }
        },
      );
    } catch {
      setLoading(false);
    }
  }, [imageModel, inputValue, isApiHealthy, loading, queryClient, runWorkflowJob, lang]);

  return (
    <div className="mx-auto max-w-3xl space-y-8">
      <header className="space-y-2">
        <p className="text-xs font-medium uppercase tracking-[0.2em] text-primary">{t('home.eyebrow')}</p>
        <h1 className="font-serif text-4xl font-semibold sm:text-5xl">{t('home.title')}</h1>
        <p className="max-w-2xl text-muted-foreground">{t('home.subtitle')}</p>
      </header>

      <Card className="border-border/80 shadow-md">
        <CardHeader className="pb-4">
          <CardTitle className="text-xl">{t('home.promptLabel')}</CardTitle>
        </CardHeader>
        <CardContent className="space-y-5">
          <Textarea
            id="design-prompt"
            aria-label={t('home.promptLabel')}
            rows={5}
            maxLength={DESIGN_BRIEF_MAX_LENGTH}
            value={inputValue}
            placeholder={t('home.promptPlaceholder')}
            onChange={(e) => setInputValue(e.target.value)}
            className="resize-none bg-background/60"
          />
          <p className="text-right text-xs text-muted-foreground">
            {t('home.promptCharCount', { current: inputValue.length, max: DESIGN_BRIEF_MAX_LENGTH })}
          </p>

          {!isApiHealthy && (
            <Alert variant="info">
              <AlertDescription>{t('common.apiOffline')}</AlertDescription>
            </Alert>
          )}

          <ModelSelector
            id="design-image-model"
            type="image"
            value={imageModel}
            onChange={setImageModel}
            hasReference={false}
          />

          <Button
            size="lg"
            onClick={handleClick}
            disabled={loading || !isApiHealthy}
            className="group min-w-[200px]"
          >
            {loading ? (
              <>
                <Loader2 className="animate-spin" />
                {t('home.agentsWorking')}
              </>
            ) : (
              <>
                <WandSparkles className="h-4 w-4 shrink-0 transition-transform duration-300 group-hover:-rotate-12 group-hover:scale-110 group-active:rotate-6" />
                {t('home.startDesign')}
              </>
            )}
          </Button>
        </CardContent>
      </Card>

      {agentLogs.length > 0 && (
        <Card>
          <CardContent className="pt-6">
            <Tabs value={tab} onValueChange={setTab}>
              <TabsList className="grid w-full grid-cols-3">
                <TabsTrigger value="logs">{t('home.tabLogs')}</TabsTrigger>
                <TabsTrigger value="state" disabled={Object.keys(agentState).length === 0}>
                  {t('home.tabState')}
                </TabsTrigger>
                <TabsTrigger value="gallery" disabled={galleryArtifacts.length === 0}>
                  {t('home.tabGallery')}
                </TabsTrigger>
              </TabsList>
              <TabsContent value="logs">
                <AgentLogViewer logs={agentLogs} />
              </TabsContent>
              <TabsContent value="state">
                <StateViewer state={agentState} />
              </TabsContent>
              <TabsContent value="gallery">
                <AgentArtifactGallery artifacts={galleryArtifacts} layout="studio" />
              </TabsContent>
            </Tabs>
          </CardContent>
        </Card>
      )}

      <section className="space-y-4 border-t border-border pt-8" aria-labelledby="capabilities-heading">
        <h2 id="capabilities-heading" className="font-serif text-2xl font-semibold">
          {t('home.capabilitiesTitle')}
        </h2>
        <div className="grid gap-4 sm:grid-cols-3">
          {[
            { to: '/panorama-weaver', titleKey: 'capability1Title', bodyKey: 'capability1Body' },
            { to: '/garment-three-view', titleKey: 'capability2Title', bodyKey: 'capability2Body' },
            { to: '/library', titleKey: 'capability3Title', bodyKey: 'capability3Body' },
          ].map(({ to, titleKey, bodyKey }) => (
            <Link
              key={to}
              to={to}
              className="group rounded-lg border border-border bg-card/60 p-4 transition-colors hover:border-primary/40 hover:bg-card"
            >
              <h3 className="font-medium text-foreground group-hover:text-primary">{t(`home.${titleKey}`)}</h3>
              <p className="mt-2 text-sm text-muted-foreground leading-relaxed">{t(`home.${bodyKey}`)}</p>
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}
