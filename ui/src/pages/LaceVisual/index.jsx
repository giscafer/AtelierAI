import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import ReactMarkdown from 'react-markdown';
import { ReadyState } from 'react-use-websocket';
import { CloudUpload, Film, ImageIcon, Loader2, Sparkles, X } from 'lucide-react';

import AgentArtifactGallery from '@/components/AgentArtifactGallery/index.jsx';
import { useWebSocketContext } from '@/contexts/WebSocketContext/index.jsx';
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from '@/components/ui/accordion';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group';
import { Separator } from '@/components/ui/separator';
import { Textarea } from '@/components/ui/textarea';
import { cn } from '@/lib/utils';

const MAX_REFERENCE_IMAGES = 2;

function readFileAsDataUrl(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

export default function LaceVisualPage() {
  const { t } = useTranslation();
  const { sendJsonMessage, lastJsonMessage, readyState } = useWebSocketContext();
  const fileInputRef = useRef(null);

  const [loadingImages, setLoadingImages] = useState(false);
  const [loadingVideo, setLoadingVideo] = useState(false);
  const [sessionId, setSessionId] = useState(null);
  const [referenceImages, setReferenceImages] = useState([]);
  const [garmentConstraints, setGarmentConstraints] = useState('');
  const [includeGrid, setIncludeGrid] = useState(true);
  const [analysis, setAnalysis] = useState('');
  const [imageArtifacts, setImageArtifacts] = useState([]);
  const [videoArtifacts, setVideoArtifacts] = useState([]);
  const [selectedImage, setSelectedImage] = useState('1');
  const [sceneDescription, setSceneDescription] = useState('');
  const [imageError, setImageError] = useState('');
  const [videoError, setVideoError] = useState('');

  const isWsReady = useMemo(() => readyState === ReadyState.OPEN, [readyState]);
  const hasGarmentImages = imageArtifacts.length > 0;
  const canGenerateGarments = referenceImages.length > 0 && !loadingImages;

  const clearGenerationResults = useCallback(() => {
    setAnalysis('');
    setImageArtifacts([]);
    setVideoArtifacts([]);
    setSessionId(null);
    setSelectedImage('1');
  }, []);

  useEffect(() => {
    if (!lastJsonMessage) return;
    const { event, data } = lastJsonMessage;
    if (data?.workflow !== 'lace_visual') return;

    const phase = data.phase;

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

    if (event === 'lace_visual_images_complete') {
      setSessionId(data.session_id);
      setLoadingImages(false);
      setImageError('');
    }

    if (event === 'lace_visual_video_complete') {
      setLoadingVideo(false);
      setVideoError('');
    }

    if (event === 'error') {
      const message = typeof data === 'string' ? data : data.message || t('lace.unknownError');
      if (phase === 'video') {
        setVideoError(message);
        setLoadingVideo(false);
      } else {
        setImageError(message);
        setLoadingImages(false);
      }
    }
  }, [lastJsonMessage, t]);

  const addReferenceFiles = useCallback(
    (fileList) => {
      const incoming = Array.from(fileList || []).filter((f) => f.type.startsWith('image/'));
      if (incoming.length === 0) {
        setImageError(t('lace.invalidFile'));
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
    if (!isWsReady) {
      setImageError(t('lace.wsError'));
      return;
    }

    setImageError('');
    setVideoError('');
    clearGenerationResults();
    setLoadingImages(true);

    const newSessionId = crypto.randomUUID();
    try {
      const images = await Promise.all(
        referenceImages.map(async ({ file }) => {
          const dataUrl = await readFileAsDataUrl(file);
          return {
            data: dataUrl.split(',')[1],
            mime_type: file.type,
          };
        }),
      );

      sendJsonMessage({
        event: 'start_lace_visual',
        data: {
          session_id: newSessionId,
          images,
          extra_constraints: garmentConstraints.trim(),
          include_grid: includeGrid,
        },
      });
    } catch {
      setLoadingImages(false);
      setImageError(t('lace.unknownError'));
    }
  }, [
    canGenerateGarments,
    clearGenerationResults,
    garmentConstraints,
    includeGrid,
    isWsReady,
    referenceImages,
    sendJsonMessage,
    t,
  ]);

  const handleGenerateVideo = useCallback(() => {
    if (!sessionId) {
      setVideoError(t('lace.needImagesFirst'));
      return;
    }
    if (!sceneDescription.trim()) {
      setVideoError(t('lace.needScene'));
      return;
    }

    setVideoError('');
    setLoadingVideo(true);
    sendJsonMessage({
      event: 'lace_visual_video',
      data: {
        session_id: sessionId,
        selected_image: parseInt(selectedImage, 10),
        scene_description: sceneDescription.trim(),
      },
    });
  }, [sessionId, sceneDescription, selectedImage, sendJsonMessage, t]);

  const handleReset = useCallback(() => {
    setLoadingImages(false);
    setLoadingVideo(false);
    setSessionId(null);
    referenceImages.forEach(({ previewUrl }) => URL.revokeObjectURL(previewUrl));
    setReferenceImages([]);
    setGarmentConstraints('');
    setIncludeGrid(true);
    setAnalysis('');
    setImageArtifacts([]);
    setVideoArtifacts([]);
    setSelectedImage('1');
    setSceneDescription('');
    setImageError('');
    setVideoError('');
  }, [referenceImages]);

  return (
    <div className="mx-auto max-w-3xl space-y-8">
      <header className="space-y-2">
        <p className="text-xs font-medium uppercase tracking-[0.2em] text-primary">{t('lace.eyebrow')}</p>
        <h1 className="font-serif text-4xl font-semibold">{t('lace.title')}</h1>
        <p className="text-muted-foreground">{t('lace.subtitle')}</p>
      </header>

      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <ImageIcon className="h-5 w-5 text-primary" />
            <CardTitle>{t('lace.garmentSection')}</CardTitle>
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
                <p className="text-sm text-muted-foreground">{t('lace.generatingImages')}</p>
              </div>
            ) : (
              <div className="flex flex-col items-center gap-3">
                <CloudUpload className="h-10 w-10 text-muted-foreground" />
                <p className="font-medium">{t('lace.uploadTitle')}</p>
                <p className="text-sm text-muted-foreground">{t('lace.uploadHint')}</p>
                <p className="text-xs text-muted-foreground">
                  {t('lace.uploadCount', { current: referenceImages.length, max: MAX_REFERENCE_IMAGES })}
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
                      {t('lace.referenceN', { n: index + 1 })}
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
            <Label htmlFor="garment-constraints">{t('lace.constraintsLabel')}</Label>
            <Textarea
              id="garment-constraints"
              rows={1}
              className="min-h-9 resize-y"
              value={garmentConstraints}
              placeholder={t('lace.constraintsPlaceholder')}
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
              <span className="block text-sm font-medium">{t('lace.includeGridLabel')}</span>
              <span className="block text-xs text-muted-foreground">{t('lace.includeGridHint')}</span>
            </span>
          </label>

          <Button
            className="w-full sm:w-auto"
            onClick={handleGenerateGarments}
            disabled={!canGenerateGarments || !isWsReady}
          >
            {loadingImages ? (
              <>
                <Loader2 className="animate-spin" />
                {t('lace.generatingImages')}
              </>
            ) : (
              <>
                <Sparkles />
                {t('lace.generateGarments')}
              </>
            )}
          </Button>

          {hasGarmentImages && <AgentArtifactGallery artifacts={imageArtifacts} />}

          {analysis && (
            <Accordion type="single" collapsible className="rounded-lg border px-4">
              <AccordionItem value="analysis" className="border-none">
                <AccordionTrigger className="py-3 hover:no-underline">
                  {t('lace.analysisTitle')}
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
            <CardTitle>{t('lace.videoSection')}</CardTitle>
            <CardDescription className="ml-0 w-full sm:ml-2 sm:w-auto">
              ({t('lace.videoOptional')})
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
              <AlertDescription>{t('lace.videoHintEmpty')}</AlertDescription>
            </Alert>
          ) : (
            <div className="space-y-4">
              <Alert variant="success">
                <AlertDescription>
                  {t('lace.videoHintReady', { count: imageArtifacts.length })}
                </AlertDescription>
              </Alert>

              <div className="space-y-3">
                <Label>{t('lace.selectImage')}</Label>
                <RadioGroup
                  className="flex flex-wrap gap-4"
                  value={selectedImage}
                  onValueChange={setSelectedImage}
                >
                  {imageArtifacts.map((artifact, i) => (
                    <div key={i + 1} className="flex items-center gap-2">
                      <RadioGroupItem value={String(i + 1)} id={`img-${i + 1}`} />
                      <Label htmlFor={`img-${i + 1}`}>
                        {artifact.is_grid ? t('lace.gridImage') : t('lace.imageN', { n: i + 1 })}
                      </Label>
                    </div>
                  ))}
                </RadioGroup>
              </div>

              <div className="space-y-2">
                <Label htmlFor="scene">{t('lace.sceneLabel')}</Label>
                <Textarea
                  id="scene"
                  rows={3}
                  value={sceneDescription}
                  placeholder={t('lace.scenePlaceholder')}
                  onChange={(e) => setSceneDescription(e.target.value)}
                />
              </div>

              <Button
                onClick={handleGenerateVideo}
                disabled={loadingVideo || !isWsReady || !sceneDescription.trim()}
              >
                {loadingVideo ? (
                  <>
                    <Loader2 className="animate-spin" />
                    {t('lace.generatingVideo')}
                  </>
                ) : (
                  <>
                    <Film />
                    {t('lace.generateVideo')}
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
    </div>
  );
}
