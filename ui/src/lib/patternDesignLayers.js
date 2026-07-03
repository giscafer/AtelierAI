export const PATTERN_LAYER_KEYS = ['lock', 'replace', 'preserve', 'prohibitions'];

export const PATTERN_LAYER_MAX_LENGTH = 300;

export function getDefaultPatternLayers(t) {
  return {
    lock: t('panoramaWeaver.patternLayerLockDefault'),
    replace: t('panoramaWeaver.patternLayerReplaceDefault'),
    preserve: t('panoramaWeaver.patternLayerPreserveDefault'),
    prohibitions: t('panoramaWeaver.patternLayerProhibitionsDefault'),
  };
}

export function hasPatternDesignContent(layers) {
  if (!layers) return false;
  return PATTERN_LAYER_KEYS.some((key) => layers[key]?.trim());
}

export function assemblePatternDesignDirection(layers, labels) {
  if (!layers) return '';
  return PATTERN_LAYER_KEYS
    .filter((key) => layers[key]?.trim())
    .map((key) => `${labels[key]}：${layers[key].trim()}`)
    .join('\n');
}

export const PATTERN_LAYER_I18N = {
  lock: {
    label: 'panoramaWeaver.patternLayerLockLabel',
    defaultValue: 'panoramaWeaver.patternLayerLockDefault',
  },
  replace: {
    label: 'panoramaWeaver.patternLayerReplaceLabel',
    defaultValue: 'panoramaWeaver.patternLayerReplaceDefault',
  },
  preserve: {
    label: 'panoramaWeaver.patternLayerPreserveLabel',
    defaultValue: 'panoramaWeaver.patternLayerPreserveDefault',
  },
  prohibitions: {
    label: 'panoramaWeaver.patternLayerProhibitionsLabel',
    defaultValue: 'panoramaWeaver.patternLayerProhibitionsDefault',
  },
};
