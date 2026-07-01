import { useCallback, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import ReactMarkdown from 'react-markdown';
import { CloudUpload, Film, ImageIcon, Loader2, Sparkles, X } from 'lucide-react';

import AgentArtifactGallery from '@/components/AgentArtifactGallery/index.jsx';
import VideoUpgradeDialog from '@/components/VideoUpgradeDialog/index.jsx';
import WorkflowStreamPanel from '@/components/WorkflowStreamPanel/index.jsx';
import { useAgentStreamContext } from '@/contexts/AgentStreamContext/index.jsx';
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from '@/components/ui/accordion';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group';
import { Separator } from '@/components/ui/separator';
import { Textarea } from '@/components/ui/textarea';
import { cn } from '@/lib/utils';
import { lookupPantoneTcx } from '@/lib/pantoneTcx.js';
import { compressImagesForUpload } from '@/lib/compressImage.js';
import { useVideoEntitlement } from '@/hooks/useVideoEntitlement.js';
import {
  DEFAULT_DISPLAY_SCENE,
  DISPLAY_SCENE_OPTIONS,
} from '@/constants/panoramaWeaver.js';
import {
  isFabricWeaverWorkflow,
  WS_FABRIC_WEAVER_IMAGES_COMPLETE,
  WS_FABRIC_WEAVER_VIDEO_COMPLETE,
} from '@/constants/workflows.js';

const MAX_REFERENCE_IMAGES = 2;
const DEFAULT_FABRIC_COLOR = '#C4A77D';

function normalizeHexColor(value) {
  const raw = String(value || '').trim();
  if (!raw) return null;
  const withHash = raw.startsWith('#') ? raw : `#${raw}`;
  if (/^#[0-9A-Fa-f]{6}$/.test(withHash)) return withHash.toUpperCase();
  return null;
}

function normalizeStreamLog(event, data) {
  if (event === 'artifact' && data?.content) {
    const { content, ...rest } = data;
    return {
      event,
      data: { ...rest, content_kb: Math.round(String(content).length / 1024) },
    };
  }
  return { event, data };
}

export default function PanoramaWeaverPage() {
  const { t } = useTranslation();
  const { isApiHealthy, runWorkflowJob } = useAgentStreamContext();
  const {
    billingEnabled,
    videoAllowed,
    currentPlan,
    upgradePlan,
    contactEmail,
    upgradeOpen,
    setUpgradeOpen,
    requireVideo,
  } = useVideoEntitlement();
  const fileInputRef = useRef(null);

  const [loadingImages, setLoadingImages] = useState(false);
  const [loadingVideo, setLoadingVideo] = useState(false);
  const [sessionId, setSessionId] = useState(null);
  const [referenceImages, setReferenceImages] = useState([]);
  const [garmentConstraints, setGarmentConstraints] = useState('');
  const [includeGrid, setIncludeGrid] = useState(true);
  const [recolorFabric, setRecolorFabric] = useState(false);
  const [fabricColor, setFabricColor] = useState(DEFAULT_FABRIC_COLOR);
  const [hexInput, setHexInput] = useState(DEFAULT_FABRIC_COLOR);
  const [pantoneInput, setPantoneInput] = useState('');
  const [pantoneResolved, setPantoneResolved] = useState(null);
  const [pantoneError, setPantoneError] = useState('');
  const [displayScene, setDisplayScene] = useState(DEFAULT_DISPLAY_SCENE);
  const [analysis, setAnalysis] = useState('');
  const [imageArtifacts, setImageArtifacts] = useState([]);
  const [videoArtifacts, setVideoArtifacts] = useState([]);
  const [selectedImage, setSelectedImage] = useState('1');
  const [sceneDescription, setSceneDescription] = useState('');
  const [imageError, setImageError] = useState('');
  const [videoError, setVideoError] = useState('');
  const [streamLogs, setStreamLogs] = useState([]);
  const [streamPhase, setStreamPhase] = useState('images');
  const [streamPanelOpen, setStreamPanelOpen] = useState(false);

  const appendStreamLog = useCallback((event, data) => {
    setStreamLogs((prev) => [...prev, normalizeStreamLog(event, data)]);
  }, []);

  const hasGarmentImages = imageArtifacts.length > 0;
  const canGenerateGarments = referenceImages.length > 0 && !loadingImages;

  const applyPantoneLookup = useCallback(() => {
    const trimmed = pantoneInput.trim();
    if (!trimmed) {
      setPantoneError('');
      setPantoneResolved(null);
      return true;
    }

    const match = lookupPantoneTcx(trimmed);
    if (!match) {
      setPantoneError(t('panoramaWeaver.pantoneNotFound'));
      setPantoneResolved(null);
      return false;
    }

    setPantoneError('');
    setPantoneResolved(match);
    setFabricColor(match.hex);
    setHexInput(match.hex);
    setPantoneInput(`${match.tcx} TCX`);
    return true;
  }, [pantoneInput, t]);

  const handleHexCommit = useCallback((value) => {
    const normalized = normalizeHexColor(value);
    if (!normalized) {
      setHexInput(fabricColor);
      return;
    }
    setFabricColor(normalized);
    setHexInput(normalized);
    setPantoneInput('');
    setPantoneResolved(null);
    setPantoneError('');
  }, [fabricColor]);

  const handleColorPickerChange = useCallback((value) => {
    const normalized = normalizeHexColor(value);
    if (!normalized) return;
    setFabricColor(normalized);
    setHexInput(normalized);
    setPantoneInput('');
    setPantoneResolved(null);
    setPantoneError('');
  }, []);

  const handleFabricWeaverEvent = useCallback(
    (event, data, phaseHint) => {
      if (!isFabricWeaverWorkflow(data?.workflow) && event !== 'error') return;
      const phase = data?.phase ?? phaseHint;

      if (['log', 'text_response', 'artifact', 'error', 'done'].includes(event)) {
        appendStreamLog(event, data);
      }

      if (event === WS_FABRIC_WEAVER_IMAGES_COMPLETE || event === WS_FABRIC_WEAVER_VIDEO_COMPLETE) {
        appendStreamLog(event, data);
      }

      if (event === 'text_response' && phase === 'images' && data.text) {
        setAnalysis(data.text);
      }

      if (event === 'artifact') {
        if (phase === 'images') {
          setImageArtifacts((prev) => [...prev, data]);
        } else if (phase === 'video') {
          setVideoArtifacts((prev) => [...prev, data]);
        }
      }

      if (event === WS_FABRIC_WEAVER_IMAGES_COMPLETE) {
        setSessionId(data.session_id);
        setLoadingImages(false);
        setImageError('');
      }

      if (event === WS_FABRIC_WEAVER_VIDEO_COMPLETE) {
        setLoadingVideo(false);
        setVideoError('');
      }

      if (event === 'error') {
        const message = typeof data === 'string' ? data : data.message || t('panoramaWeaver.unknownError');
        if (phase === 'video') {
          setVideoError(message);
          setLoadingVideo(false);
        } else {
          setImageError(message);
          setLoadingImages(false);
        }
      }

      if (event === 'done') {
        if (phase === 'video' || phaseHint === 'video') {
          setLoadingVideo(false);
        } else {
          setLoadingImages(false);
        }
      }
    },
    [appendStreamLog, t],
  );

  const clearGenerationResults = useCallback(() => {
    setAnalysis('');
    setImageArtifacts([]);
    setVideoArtifacts([]);
    setSessionId(null);
    setSelectedImage('1');
  }, []);

  const addReferenceFiles = useCallback(
    (fileList) => {
      const incoming = Array.from(fileList || []).filter((f) => f.type.startsWith('image/'));
      if (incoming.length === 0) {
        setImageError(t('panoramaWeaver.invalidFile'));
        return;
      }

      setImageError('');
      setVideoError('');
      clearGenerationResults();

      setReferenceImages((prev) => {
        const merged = [...prev];
        for (const file of incoming) {
          if (merged.length >= MAX_REFERENCE_IMAGES) break;
          merged.push({
            id: crypto.randomUUID(),
            file,
            previewUrl: URL.createObjectURL(file),
          });
        }
        return merged;
      });
    },
    [clearGenerationResults, t],
  );

  const removeReferenceImage = useCallback((id) => {
    setReferenceImages((prev) => {
      const target = prev.find((item) => item.id === id);
      if (target?.previewUrl) URL.revokeObjectURL(target.previewUrl);
      return prev.filter((item) => item.id !== id);
    });
    clearGenerationResults();
  }, [clearGenerationResults]);

  const handleDrop = useCallback(
    (e) => {
      e.preventDefault();
      addReferenceFiles(e.dataTransfer.files);
    },
    [addReferenceFiles],
  );

  const handleGenerateGarments = useCallback(async () => {
    if (!canGenerateGarments) return;
    if (!isApiHealthy) {
      setImageError(t('panoramaWeaver.apiError'));
      return;
    }

    if (recolorFabric && pantoneInput.trim() && !applyPantoneLookup()) {
      return;
    }

    setImageError('');
    setVideoError('');
    clearGenerationResults();
    setStreamLogs([]);
    setStreamPhase('images');
    setStreamPanelOpen(false);
    setLoadingImages(true);

    const newSessionId = crypto.randomUUID();
    try {
      const images = await compressImagesForUpload(referenceImages.map(({ file }) => file));

      await runWorkflowJob(
        'fabric-weaver/images',
        {
          session_id: newSessionId,
          images,
          extra_constraints: garmentConstraints.trim(),
          include_grid: includeGrid,
          recolor_fabric: recolorFabric,
          fabric_color: fabricColor,
          fabric_pantone: pantoneResolved?.tcx ?? '',
          display_scene: displayScene,
        },
        (event, data) => handleFabricWeaverEvent(event, data, 'images'),
      );
    } catch {
      setLoadingImages(false);
      setImageError(t('panoramaWeaver.unknownError'));
    }
  }, [
    applyPantoneLookup,
    canGenerateGarments,
    clearGenerationResults,
    garmentConstraints,
    handleFabricWeaverEvent,
    includeGrid,
    recolorFabric,
    fabricColor,
    pantoneInput,
    pantoneResolved,
    displayScene,
    isApiHealthy,
    referenceImages,
    runWorkflowJob,
    t,
  ]);

  const startVideoGeneration = useCallback(async () => {
    setVideoError('');
    setStreamPhase('video');
    setLoadingVideo(true);

    try {
      await runWorkflowJob(
        'fabric-weaver/video',
        {
          session_id: sessionId,
          selected_image: parseInt(selectedImage, 10),
          scene_description: sceneDescription.trim(),
        },
        (event, data) => handleFabricWeaverEvent(event, data, 'video'),
      );
    } catch {
      setLoadingVideo(false);
      setVideoError(t('panoramaWeaver.unknownError'));
    }
  }, [
    handleFabricWeaverEvent,
    runWorkflowJob,
    sceneDescription,
    selectedImage,
    sessionId,
    t,
  ]);

  const handleGenerateVideo = useCallback(() => {
    if (!sessionId) {
      setVideoError(t('panoramaWeaver.needImagesFirst'));
      return;
    }
    if (!sceneDescription.trim()) {
      setVideoError(t('panoramaWeaver.needScene'));
      return;
    }
    if (!isApiHealthy) {
      setVideoError(t('panoramaWeaver.apiError'));
      return;
    }

    requireVideo(startVideoGeneration);
  }, [
    isApiHealthy,
    requireVideo,
    sceneDescription,
    sessionId,
    startVideoGeneration,
    t,
  ]);

  const handleReset = useCallback(() => {
    setLoadingImages(false);
    setLoadingVideo(false);
    setSessionId(null);
    referenceImages.forEach(({ previewUrl }) => URL.revokeObjectURL(previewUrl));
    setReferenceImages([]);
    setGarmentConstraints('');
    setIncludeGrid(true);
    setRecolorFabric(false);
    setFabricColor(DEFAULT_FABRIC_COLOR);
    setHexInput(DEFAULT_FABRIC_COLOR);
    setPantoneInput('');
    setPantoneResolved(null);
    setPantoneError('');
    setDisplayScene(DEFAULT_DISPLAY_SCENE);
    setAnalysis('');
    setImageArtifacts([]);
    setVideoArtifacts([]);
    setSelectedImage('1');
    setSceneDescription('');
    setImageError('');
    setVideoError('');
    setStreamLogs([]);
    setStreamPanelOpen(false);
  }, [referenceImages]);

  const streamPanelVisible = loadingImages || loadingVideo || streamLogs.length > 0;
  const streamPanelRunning = loadingImages || loadingVideo;

  return (
    <div className="mx-auto max-w-3xl space-y-8">
      <header className="space-y-2">
        <p className="text-xs font-medium uppercase tracking-[0.2em] text-primary">{t('panoramaWeaver.eyebrow')}</p>
        <h1 className="font-serif text-4xl font-semibold">{t('panoramaWeaver.title')}</h1>
        <p className="text-muted-foreground">{t('panoramaWeaver.subtitle')}</p>
      </header>

      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <ImageIcon className="h-5 w-5 text-primary" />
            <CardTitle>{t('panoramaWeaver.garmentSection')}</CardTitle>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          {imageError && (
            <Alert variant="destructive">
              <AlertDescription>{imageError}</AlertDescription>
            </Alert>
          )}

          <div
            role="button"
            tabIndex={0}
            onDrop={handleDrop}
            onDragOver={(e) => e.preventDefault()}
            onClick={() => !loadingImages && referenceImages.length < MAX_REFERENCE_IMAGES && fileInputRef.current?.click()}
            onKeyDown={(e) =>
              e.key === 'Enter'
              && !loadingImages
              && referenceImages.length < MAX_REFERENCE_IMAGES
              && fileInputRef.current?.click()
            }
            className={cn(
              'rounded-xl border-2 border-dashed border-border bg-muted/30 p-8 text-center transition-colors',
              loadingImages || referenceImages.length >= MAX_REFERENCE_IMAGES
                ? 'cursor-default'
                : 'cursor-pointer hover:border-primary/50 hover:bg-muted/50',
            )}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept="image/*"
              multiple
              hidden
              onChange={(e) => {
                addReferenceFiles(e.target.files);
                e.target.value = '';
              }}
            />
            {loadingImages ? (
              <div className="flex flex-col items-center gap-3">
                <Loader2 className="h-8 w-8 animate-spin text-primary" />
                <p className="text-sm text-muted-foreground">{t('panoramaWeaver.generatingImages')}</p>
              </div>
            ) : (
              <div className="flex flex-col items-center gap-3">
                <CloudUpload className="h-10 w-10 text-muted-foreground" />
                <p className="font-medium">{t('panoramaWeaver.uploadTitle')}</p>
                <p className="text-sm text-muted-foreground">{t('panoramaWeaver.uploadHint')}</p>
                <p className="text-xs text-muted-foreground">
                  {t('panoramaWeaver.uploadCount', { current: referenceImages.length, max: MAX_REFERENCE_IMAGES })}
                </p>
              </div>
            )}
          </div>

          {referenceImages.length > 0 && (
            <div className="grid grid-cols-2 gap-3">
              {referenceImages.map(({ id, previewUrl }, index) => (
                <div key={id} className="relative overflow-hidden rounded-lg border bg-background">
                  <img
                    src={previewUrl}
                    alt=""
                    className="aspect-[3/4] w-full object-contain"
                  />
                  <div className="absolute inset-x-0 top-0 flex items-center justify-between bg-gradient-to-b from-black/50 to-transparent px-2 py-1.5">
                    <span className="text-xs font-medium text-white">
                      {t('panoramaWeaver.referenceN', { n: index + 1 })}
                    </span>
                    {!loadingImages && (
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon"
                        className="h-7 w-7 text-white hover:bg-white/20 hover:text-white"
                        onClick={(e) => {
                          e.stopPropagation();
                          removeReferenceImage(id);
                        }}
                      >
                        <X className="h-4 w-4" />
                      </Button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}

          <div className="space-y-2">
            <Label htmlFor="garment-constraints">{t('panoramaWeaver.constraintsLabel')}</Label>
            <Textarea
              id="garment-constraints"
              rows={1}
              className="min-h-12 resize-y"
              value={garmentConstraints}
              placeholder={t('panoramaWeaver.constraintsPlaceholder')}
              onChange={(e) => setGarmentConstraints(e.target.value)}
              disabled={loadingImages}
            />
          </div>

          <label className="flex cursor-pointer items-start gap-3 rounded-lg border bg-muted/20 px-4 py-3">
            <input
              type="checkbox"
              className="mt-1 h-4 w-4 rounded border-border accent-primary"
              checked={includeGrid}
              onChange={(e) => setIncludeGrid(e.target.checked)}
              disabled={loadingImages}
            />
            <span className="space-y-0.5">
              <span className="block text-sm font-medium">{t('panoramaWeaver.includeGridLabel')}</span>
              <span className="block text-xs text-muted-foreground">{t('panoramaWeaver.includeGridHint')}</span>
            </span>
          </label>

          <div className="grid gap-3 sm:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
            <label className="flex cursor-pointer items-start gap-3 rounded-lg border bg-muted/20 px-4 py-3">
              <input
                type="checkbox"
                className="mt-1 h-4 w-4 rounded border-border accent-primary"
                checked={recolorFabric}
                onChange={(e) => setRecolorFabric(e.target.checked)}
                disabled={loadingImages}
              />
              <span className="space-y-0.5">
                <span className="block text-sm font-medium">{t('panoramaWeaver.recolorFabricLabel')}</span>
                <span className="block text-xs text-muted-foreground">{t('panoramaWeaver.recolorFabricHint')}</span>
              </span>
            </label>

            <div className="flex items-center gap-3 rounded-lg border bg-muted/20 px-4 py-3">
              <Label htmlFor="display-scene" className="shrink-0 text-sm">
                {t('panoramaWeaver.displaySceneLabel')}
              </Label>
              <select
                id="display-scene"
                className="h-9 min-w-0 flex-1 rounded-md border border-input bg-background px-3 text-sm shadow-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50"
                value={displayScene}
                onChange={(e) => setDisplayScene(e.target.value)}
                disabled={loadingImages}
                title={t('panoramaWeaver.displaySceneHint')}
              >
                {DISPLAY_SCENE_OPTIONS.map((scene) => (
                  <option key={scene} value={scene}>
                    {t(`panoramaWeaver.displayScene.${scene}`)}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {recolorFabric && (
            <div className="space-y-2 rounded-lg border bg-muted/20 px-4 py-3">
              <Label htmlFor="pantone-tcx">{t('panoramaWeaver.fabricColorLabel')}</Label>
              <div className="flex flex-wrap items-center gap-3">
                <label
                  htmlFor="fabric-color"
                  className="relative h-10 w-10 shrink-0 cursor-pointer overflow-hidden rounded-md border shadow-sm"
                  style={{ backgroundColor: fabricColor }}
                >
                  <input
                    id="fabric-color"
                    type="color"
                    className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
                    value={fabricColor}
                    onChange={(e) => handleColorPickerChange(e.target.value)}
                    disabled={loadingImages}
                  />
                </label>
                <Input
                  id="pantone-tcx"
                  className="min-w-[9rem] flex-1 font-mono uppercase"
                  value={pantoneInput}
                  placeholder={t('panoramaWeaver.pantonePlaceholder')}
                  onChange={(e) => {
                    setPantoneInput(e.target.value);
                    setPantoneError('');
                  }}
                  onBlur={applyPantoneLookup}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault();
                      applyPantoneLookup();
                    }
                  }}
                  disabled={loadingImages}
                  aria-label={t('panoramaWeaver.pantoneLabel')}
                />
                <Input
                  className="w-28 font-mono uppercase"
                  value={hexInput}
                  onChange={(e) => setHexInput(e.target.value.toUpperCase())}
                  onBlur={(e) => handleHexCommit(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault();
                      handleHexCommit(e.target.value);
                    }
                  }}
                  disabled={loadingImages}
                  aria-label={t('panoramaWeaver.hexColorLabel')}
                />
              </div>
              {pantoneResolved && (
                <p className="text-xs text-muted-foreground">
                  {t('panoramaWeaver.pantoneResolved', {
                    name: pantoneResolved.name,
                    tcx: pantoneResolved.tcx,
                    hex: pantoneResolved.hex,
                  })}
                </p>
              )}
              {pantoneError && (
                <p className="text-xs text-destructive">{pantoneError}</p>
              )}
              {!pantoneResolved && !pantoneError && (
                <p className="text-xs text-muted-foreground">{t('panoramaWeaver.fabricColorHint')}</p>
              )}
            </div>
          )}

          <Button
            className="w-full sm:w-auto"
            onClick={handleGenerateGarments}
            disabled={!canGenerateGarments || !isApiHealthy}
          >
            {loadingImages ? (
              <>
                <Loader2 className="animate-spin" />
                {t('panoramaWeaver.generatingImages')}
              </>
            ) : (
              <>
                <Sparkles />
                {t('panoramaWeaver.generateGarments')}
              </>
            )}
          </Button>

          {loadingImages && (
            <p className="text-sm text-muted-foreground">
              {t('panoramaWeaver.progressHintInline')}
            </p>
          )}

          {hasGarmentImages && <AgentArtifactGallery artifacts={imageArtifacts} layout="fabric-garments" />}

          {analysis && (
            <Accordion type="single" collapsible className="rounded-lg border px-4">
              <AccordionItem value="analysis" className="border-none">
                <AccordionTrigger className="py-3 hover:no-underline">
                  {t('panoramaWeaver.analysisTitle')}
                </AccordionTrigger>
                <AccordionContent>
                  <div className="prose prose-sm max-w-none text-muted-foreground dark:prose-invert">
                    <ReactMarkdown>{analysis}</ReactMarkdown>
                  </div>
                </AccordionContent>
              </AccordionItem>
            </Accordion>
          )}
        </CardContent>
      </Card>

      <Separator />

      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center gap-2">
            <Film className="h-5 w-5 text-accent-foreground" />
            <CardTitle>{t('panoramaWeaver.videoSection')}</CardTitle>
            <CardDescription className="ml-0 w-full sm:ml-2 sm:w-auto">
              ({t('panoramaWeaver.videoOptional')})
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          {videoError && (
            <Alert variant="destructive">
              <AlertDescription>{videoError}</AlertDescription>
            </Alert>
          )}

          {!hasGarmentImages ? (
            <Alert variant="info">
              <AlertDescription>{t('panoramaWeaver.videoHintEmpty')}</AlertDescription>
            </Alert>
          ) : (
            <div className="space-y-4">
              <Alert variant="success">
                <AlertDescription>
                  {t('panoramaWeaver.videoHintReady', { count: imageArtifacts.length })}
                </AlertDescription>
              </Alert>

              <div className="space-y-3">
                <Label>{t('panoramaWeaver.selectImage')}</Label>
                <RadioGroup
                  className="flex flex-wrap gap-4"
                  value={selectedImage}
                  onValueChange={setSelectedImage}
                >
                  {imageArtifacts.map((artifact, i) => (
                    <div key={i + 1} className="flex items-center gap-2">
                      <RadioGroupItem value={String(i + 1)} id={`img-${i + 1}`} />
                      <Label htmlFor={`img-${i + 1}`}>
                        {artifact.is_grid ? t('panoramaWeaver.gridImage') : t('panoramaWeaver.imageN', { n: i + 1 })}
                      </Label>
                    </div>
                  ))}
                </RadioGroup>
              </div>

              <div className="space-y-2">
                <Label htmlFor="scene">{t('panoramaWeaver.sceneLabel')}</Label>
                <Textarea
                  id="scene"
                  rows={3}
                  value={sceneDescription}
                  placeholder={t('panoramaWeaver.scenePlaceholder')}
                  onChange={(e) => setSceneDescription(e.target.value)}
                />
              </div>

              {billingEnabled && !videoAllowed && (
                <p className="text-xs text-muted-foreground">{t('billing.videoUpgrade.lockedHint')}</p>
              )}

              <Button
                onClick={handleGenerateVideo}
                disabled={loadingVideo || !isApiHealthy || !sceneDescription.trim()}
              >
                {loadingVideo ? (
                  <>
                    <Loader2 className="animate-spin" />
                    {t('panoramaWeaver.generatingVideo')}
                  </>
                ) : (
                  <>
                    <Film />
                    {t('panoramaWeaver.generateVideo')}
                  </>
                )}
              </Button>

              {videoArtifacts.length > 0 && <AgentArtifactGallery artifacts={videoArtifacts} />}
            </div>
          )}
        </CardContent>
      </Card>

      {(hasGarmentImages || videoArtifacts.length > 0 || referenceImages.length > 0) && (
        <Button variant="outline" onClick={handleReset}>
          {t('common.reset')}
        </Button>
      )}

      <WorkflowStreamPanel
        visible={streamPanelVisible}
        isRunning={streamPanelRunning}
        open={streamPanelOpen}
        onOpenChange={setStreamPanelOpen}
        logs={streamLogs}
        phase={streamPhase}
        title={streamPhase === 'video' ? t('panoramaWeaver.progressTitleVideo') : t('panoramaWeaver.progressTitle')}
        subtitle={streamPanelRunning ? t('panoramaWeaver.progressRunning') : t('panoramaWeaver.progressDone')}
      />

      <VideoUpgradeDialog
        open={upgradeOpen}
        onOpenChange={setUpgradeOpen}
        currentPlan={currentPlan}
        upgradePlan={upgradePlan}
        contactEmail={contactEmail}
      />
    </div>
  );
}
