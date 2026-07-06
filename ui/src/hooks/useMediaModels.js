import { useQuery } from '@tanstack/react-query';
import { apiJson } from '@/lib/apiClient.js';

export function useMediaModels() {
  return useQuery({
    queryKey: ['mediaModels'],
    queryFn: () => apiJson('/api/media-models'),
    staleTime: 5 * 60 * 1000,
  });
}

export function getStoredModelKey(storageKey, fallback) {
  if (typeof window === 'undefined') return fallback;
  try {
    return window.localStorage.getItem(storageKey) || fallback;
  } catch {
    return fallback;
  }
}

export function setStoredModelKey(storageKey, value) {
  if (typeof window === 'undefined') return;
  try {
    window.localStorage.setItem(storageKey, value);
  } catch {
    /* ignore quota errors */
  }
}

export const IMAGE_MODEL_STORAGE_KEY = 'atelier.imageModel';
export const VIDEO_MODEL_STORAGE_KEY = 'atelier.videoModel';
