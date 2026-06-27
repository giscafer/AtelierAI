import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ReadyState } from 'react-use-websocket';
import { CloudUpload, Film, ImageIcon, Loader2 } from 'lucide-react';

import AgentArtifactGallery from '@/components/AgentArtifactGallery/index.jsx';
import { useWebSocketContext } from '@/contexts/WebSocketContext/index.jsx';
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group';
import { Separator } from '@/components/ui/separator';
import { Textarea } from '@/components/ui/textarea';
import { cn } from '@/lib/utils';

export default function LaceVisualPage() {
  const { t } = useTranslation();
  const { sendJsonMessage, lastJsonMessage, readyState } = useWebSocketContext();
  const fileInputRef = useRef(null);

  const [loadingImages, setLoadingImages] = useState(false);
  const [loadingVideo, setLoadingVideo] = useState(false);
  const [sessionId, setSessionId] = useState(null);
  const [previewUrl, setPreviewUrl] = useState(null);
  const [analysis, setAnalysis] = useState('');
  const [imageArtifacts, setImageArtifacts] = useState([]);
  const [videoArtifacts, setVideoArtifacts] = useState([]);
  const [selectedImage, setSelectedImage] = useState('1');
  const [sceneDescription, setSceneDescription] = useState('');
  const [imageError, setImageError] = useState('');
  const [videoError, setVideoError] = useState('');

  const isWsReady = useMemo(() => readyState === ReadyState.OPEN, [readyState]);
  const hasGarmentImages = imageArtifacts.length > 0;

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

  const handleFileSelect = useCallback(
    (file) => {
      if (!file || !file.type.startsWith('image/')) {
        setImageError(t('lace.invalidFile'));
        return;
      }

      if (!isWsReady) {
        setImageError(t('lace.wsError'));
        return;
      }

      setImageError('');
      setVideoError('');
      setImageArtifacts([]);
      setVideoArtifacts([]);
      setAnalysis('');
      setSessionId(null);
      setSelectedImage('1');

      const reader = new FileReader();
      reader.onload = () => setPreviewUrl(reader.result);
      reader.readAsDataURL(file);

      setLoadingImages(true);
      const newSessionId = crypto.randomUUID();

      const fileReader = new FileReader();
      fileReader.onload = () => {
        const base64 = fileReader.result.split(',')[1];
        sendJsonMessage({
          event: 'start_lace_visual',
          data: {
            session_id: newSessionId,
            image: base64,
            mime_type: file.type,
          },
        });
      };
      fileReader.readAsDataURL(file);
    },
    [isWsReady, sendJsonMessage, t],
  );

  const handleDrop = useCallback(
    (e) => {
      e.preventDefault();
      handleFileSelect(e.dataTransfer.files[0]);
    },
    [handleFileSelect],
  );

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
    setPreviewUrl(null);
    setAnalysis('');
    setImageArtifacts([]);
    setVideoArtifacts([]);
    setSelectedImage('1');
    setSceneDescription('');
    setImageError('');
    setVideoError('');
  }, []);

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
            onClick={() => !loadingImages && fileInputRef.current?.click()}
            onKeyDown={(e) => e.key === 'Enter' && !loadingImages && fileInputRef.current?.click()}
            className={cn(
              'rounded-xl border-2 border-dashed border-border bg-muted/30 p-8 text-center transition-colors',
              loadingImages ? 'cursor-default' : 'cursor-pointer hover:border-primary/50 hover:bg-muted/50',
            )}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept="image/*"
              hidden
              onChange={(e) => handleFileSelect(e.target.files[0])}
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
                {previewUrl && (
                  <img src={previewUrl} alt="" className="mt-2 max-h-44 rounded-lg border object-contain" />
                )}
              </div>
            )}
          </div>

          {analysis && (
            <Alert variant="info">
              <AlertTitle>{t('lace.analysisTitle')}</AlertTitle>
              <AlertDescription className="whitespace-pre-wrap">{analysis}</AlertDescription>
            </Alert>
          )}

          {hasGarmentImages && <AgentArtifactGallery artifacts={imageArtifacts} />}
        </CardContent>
      </Card>

      <Separator />

      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center gap-2">
            <Film className="h-5 w-5 text-accent-foreground" />
            <CardTitle>{t('lace.videoSection')}</CardTitle>
            <CardDescription className="ml-0 w-full sm:ml-2 sm:w-auto">({t('lace.videoOptional')})</CardDescription>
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
                  {imageArtifacts.map((_, i) => (
                    <div key={i + 1} className="flex items-center gap-2">
                      <RadioGroupItem value={String(i + 1)} id={`img-${i + 1}`} />
                      <Label htmlFor={`img-${i + 1}`}>{t('lace.imageN', { n: i + 1 })}</Label>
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

      {(hasGarmentImages || videoArtifacts.length > 0) && (
        <Button variant="outline" onClick={handleReset}>
          {t('common.reset')}
        </Button>
      )}
    </div>
  );
}
