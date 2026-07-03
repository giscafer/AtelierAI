import { useCallback, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { CloudUpload, ImageIcon, Loader2, Sparkles, X } from 'lucide-react';

import AgentArtifactGallery from '@/components/AgentArtifactGallery/index.jsx';
import { useAgentStreamContext } from '@/contexts/AgentStreamContext/index.jsx';
import { Alert, AlertDescription } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Label } from '@/components/ui/label';
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group';
import { TextareaField } from '@/components/ui/textarea-field';
import { cn } from '@/lib/utils';
import { compressImagesForUpload } from '@/lib/compressImage.js';

const MAX_REFERENCE_IMAGES = 1;
const ASPECT_RATIO_OPTIONS = ['16:9', '4:3', '1:1', '3:4', '9:16'];
const DEFAULT_ASPECT_RATIO = '16:9';
const USER_REQUIREMENT_MAX_LENGTH = 500;

export default function GarmentThreeViewPage() {
  const { t } = useTranslation();
  const { isApiHealthy, runWorkflowJob } = useAgentStreamContext();
  const fileInputRef = useRef(null);

  const [loading, setLoading] = useState(false);
  const [referenceImages, setReferenceImages] = useState([]);
  const [aspectRatio, setAspectRatio] = useState(DEFAULT_ASPECT_RATIO);
  const [userRequirement, setUserRequirement] = useState('');
  const [artifacts, setArtifacts] = useState([]);
  const [error, setError] = useState('');

  const hasResults = artifacts.length > 0;
  const canGenerate = referenceImages.length > 0 && !loading;

  const clearResults = useCallback(() => {
    setArtifacts([]);
  }, []);

  const handleWorkflowEvent = useCallback(
    (event, data) => {
      if (data?.workflow && data.workflow !== 'garment_three_view' && event !== 'error') return;

      if (event === 'artifact') {
        setArtifacts((prev) => [...prev, data]);
      }

      if (event === 'garment_three_view_complete' || event === 'done') {
        setLoading(false);
        setError('');
      }

      if (event === 'error') {
        const message = typeof data === 'string' ? data : data.message || t('threeView.unknownError');
        setError(message);
        setLoading(false);
      }
    },
    [t],
  );

  const addReferenceFiles = useCallback(
    (fileList) => {
      const incoming = Array.from(fileList || []).filter((f) => f.type.startsWith('image/'));
      if (incoming.length === 0) {
        setError(t('threeView.invalidFile'));
        return;
      }

      setError('');
      clearResults();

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
    [clearResults, t],
  );

  const removeReferenceImage = useCallback((id) => {
    setReferenceImages((prev) => {
      const target = prev.find((item) => item.id === id);
      if (target?.previewUrl) URL.revokeObjectURL(target.previewUrl);
      return prev.filter((item) => item.id !== id);
    });
    clearResults();
  }, [clearResults]);

  const handleDrop = useCallback(
    (e) => {
      e.preventDefault();
      addReferenceFiles(e.dataTransfer.files);
    },
    [addReferenceFiles],
  );

  const handleGenerate = useCallback(async () => {
    if (!canGenerate) return;
    if (!isApiHealthy) {
      setError(t('threeView.apiError'));
      return;
    }

    setError('');
    clearResults();
    setLoading(true);

    const sessionId = crypto.randomUUID();
    try {
      const images = await compressImagesForUpload(referenceImages.map(({ file }) => file));

      await runWorkflowJob(
        'garment-three-view',
        {
          session_id: sessionId,
          images,
          aspect_ratio: aspectRatio,
          user_requirement: userRequirement.trim(),
        },
        handleWorkflowEvent,
      );
    } catch {
      setLoading(false);
      setError(t('threeView.unknownError'));
    }
  }, [aspectRatio, canGenerate, clearResults, handleWorkflowEvent, isApiHealthy, referenceImages, runWorkflowJob, t, userRequirement]);

  const handleReset = useCallback(() => {
    setLoading(false);
    referenceImages.forEach(({ previewUrl }) => URL.revokeObjectURL(previewUrl));
    setReferenceImages([]);
    setAspectRatio(DEFAULT_ASPECT_RATIO);
    setUserRequirement('');
    setArtifacts([]);
    setError('');
  }, [referenceImages]);

  return (
    <div className="mx-auto max-w-3xl space-y-8">
      <header className="space-y-2">
        <p className="text-xs font-medium uppercase tracking-[0.2em] text-primary">{t('threeView.eyebrow')}</p>
        <h1 className="font-serif text-4xl font-semibold">{t('threeView.title')}</h1>
        <p className="text-muted-foreground">{t('threeView.subtitle')}</p>
      </header>

      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <ImageIcon className="h-5 w-5 text-primary" />
            <CardTitle>{t('threeView.section')}</CardTitle>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          {error && (
            <Alert variant="destructive">
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          )}

          <div
            role="button"
            tabIndex={0}
            onDrop={handleDrop}
            onDragOver={(e) => e.preventDefault()}
            onClick={() => !loading && referenceImages.length < MAX_REFERENCE_IMAGES && fileInputRef.current?.click()}
            onKeyDown={(e) =>
              e.key === 'Enter'
              && !loading
              && referenceImages.length < MAX_REFERENCE_IMAGES
              && fileInputRef.current?.click()
            }
            className={cn(
              'rounded-xl border-2 border-dashed border-border bg-muted/30 p-8 text-center transition-colors',
              loading || referenceImages.length >= MAX_REFERENCE_IMAGES
                ? 'cursor-default'
                : 'cursor-pointer hover:border-primary/50 hover:bg-muted/50',
            )}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept="image/*"
              hidden
              onChange={(e) => {
                addReferenceFiles(e.target.files);
                e.target.value = '';
              }}
            />
            {loading ? (
              <div className="flex flex-col items-center gap-3">
                <Loader2 className="h-8 w-8 animate-spin text-primary" />
                <p className="text-sm text-muted-foreground">{t('threeView.generating')}</p>
              </div>
            ) : (
              <div className="flex flex-col items-center gap-3">
                <CloudUpload className="h-10 w-10 text-muted-foreground" />
                <p className="font-medium">{t('threeView.uploadTitle')}</p>
                <p className="text-sm text-muted-foreground">{t('threeView.uploadHint')}</p>
              </div>
            )}
          </div>

          {referenceImages.length > 0 && (
            <div className="grid grid-cols-1 gap-3 sm:max-w-xs">
              {referenceImages.map(({ id, previewUrl }) => (
                <div key={id} className="relative overflow-hidden rounded-lg border bg-background">
                  <img
                    src={previewUrl}
                    alt=""
                    className="aspect-[3/4] w-full object-contain"
                  />
                  {!loading && (
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      className="absolute right-2 top-2 h-7 w-7 bg-black/50 text-white hover:bg-black/70 hover:text-white"
                      onClick={(e) => {
                        e.stopPropagation();
                        removeReferenceImage(id);
                      }}
                    >
                      <X className="h-4 w-4" />
                    </Button>
                  )}
                </div>
              ))}
            </div>
          )}

          <TextareaField
            id="three-view-requirement"
            label={t('threeView.requirementLabel')}
            hint={t('threeView.requirementHint')}
            rows={2}
            className="min-h-12 resize-y"
            value={userRequirement}
            maxLength={USER_REQUIREMENT_MAX_LENGTH}
            showCount
            placeholder={t('threeView.requirementPlaceholder')}
            onChange={(e) => setUserRequirement(e.target.value)}
            disabled={loading}
          />

          <div className="space-y-2">
            <Label>{t('threeView.aspectRatioLabel')}</Label>
            <p className="text-xs text-muted-foreground">{t('threeView.aspectRatioHint')}</p>
            <RadioGroup
              className="flex flex-wrap gap-3"
              value={aspectRatio}
              onValueChange={setAspectRatio}
              disabled={loading}
            >
              {ASPECT_RATIO_OPTIONS.map((ratio) => (
                <div key={ratio} className="flex items-center gap-2">
                  <RadioGroupItem value={ratio} id={`ratio-${ratio}`} />
                  <Label htmlFor={`ratio-${ratio}`} className="font-normal">
                    {ratio}
                  </Label>
                </div>
              ))}
            </RadioGroup>
          </div>

          <Button
            className="w-full sm:w-auto"
            onClick={handleGenerate}
            disabled={!canGenerate || !isApiHealthy}
          >
            {loading ? (
              <>
                <Loader2 className="animate-spin" />
                {t('threeView.generating')}
              </>
            ) : (
              <>
                <Sparkles />
                {t('threeView.generate')}
              </>
            )}
          </Button>

          {hasResults && <AgentArtifactGallery artifacts={artifacts} layout="row" />}
        </CardContent>
      </Card>

      {(hasResults || referenceImages.length > 0 || userRequirement.trim()) && (
        <Button variant="outline" onClick={handleReset}>
          {t('common.reset')}
        </Button>
      )}
    </div>
  );
}
