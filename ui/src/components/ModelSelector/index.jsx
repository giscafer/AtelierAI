import { useEffect, useMemo } from 'react';
import { useTranslation } from 'react-i18next';

import { Label } from '@/components/ui/label';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import {
  getStoredModelKey,
  setStoredModelKey,
  useMediaModels,
  IMAGE_MODEL_STORAGE_KEY,
  VIDEO_MODEL_STORAGE_KEY,
} from '@/hooks/useMediaModels.js';

function modelLabel(model, lang) {
  if (!model) return '';
  return lang.startsWith('zh') ? model.label_zh : model.label_en;
}

function modelDescription(model, lang) {
  if (!model) return '';
  return lang.startsWith('zh') ? model.description_zh : model.description_en;
}

function isImageModelCompatible(model, { hasReference }) {
  if (hasReference) {
    if (model.requires_reference) return true;
    return model.supports_i2i;
  }
  if (model.requires_reference) return false;
  return model.supports_t2i;
}

export default function ModelSelector({
  type = 'image',
  value,
  onChange,
  hasReference = false,
  className = '',
  id,
}) {
  const { t, i18n } = useTranslation();
  const lang = i18n.resolvedLanguage || 'en';
  const { data, isLoading } = useMediaModels();

  const storageKey = type === 'video' ? VIDEO_MODEL_STORAGE_KEY : IMAGE_MODEL_STORAGE_KEY;
  const models = type === 'video' ? data?.video_models : data?.image_models;
  const defaultKey = type === 'video'
    ? data?.default_video_model
    : data?.default_image_model;

  const compatibleModels = useMemo(() => {
    if (!models?.length) return [];
    if (type === 'video') return models;
    return models.filter((model) => isImageModelCompatible(model, { hasReference }));
  }, [models, type, hasReference]);

  useEffect(() => {
    if (!defaultKey || value) return;
    const stored = getStoredModelKey(storageKey, defaultKey);
    const resolved = compatibleModels.some((m) => m.key === stored) ? stored : defaultKey;
    onChange?.(resolved);
  }, [compatibleModels, defaultKey, onChange, storageKey, value]);

  useEffect(() => {
    if (!value || !compatibleModels.length) return;
    if (!compatibleModels.some((model) => model.key === value)) {
      onChange?.(compatibleModels[0]?.key || defaultKey);
    }
  }, [compatibleModels, defaultKey, onChange, value]);

  const handleChange = (next) => {
    setStoredModelKey(storageKey, next);
    onChange?.(next);
  };

  const selected = compatibleModels.find((model) => model.key === value)
    || compatibleModels[0];

  return (
    <div className={`space-y-2 ${className}`.trim()}>
      <Label htmlFor={id}>
        {type === 'video' ? t('modelSelector.videoLabel') : t('modelSelector.imageLabel')}
      </Label>
      <Select
        value={selected?.key || ''}
        onValueChange={handleChange}
        disabled={isLoading || !compatibleModels.length}
      >
        <SelectTrigger id={id} className="w-full sm:max-w-md">
          <SelectValue placeholder={t('modelSelector.loading')} />
        </SelectTrigger>
        <SelectContent>
          {compatibleModels.map((model) => (
            <SelectItem key={model.key} value={model.key}>
              <span className="flex flex-col items-start gap-0.5">
                <span>{modelLabel(model, lang)}</span>
                {modelDescription(model, lang) ? (
                  <span className="text-xs text-muted-foreground">
                    {modelDescription(model, lang)}
                  </span>
                ) : null}
              </span>
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}
