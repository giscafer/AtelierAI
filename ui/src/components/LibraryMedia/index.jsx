import { useEffect, useState } from 'react';

import { cn } from '@/lib/utils';
import {
  isDirectMediaUrl,
  loadLibraryMediaObjectUrl,
  peekCachedObjectUrl,
} from '@/lib/libraryMedia.js';

function useLibraryMediaSrc(item) {
  const itemId = item?.id;
  const itemUrl = item?.url;
  const initial = itemUrl && (isDirectMediaUrl(itemUrl) ? itemUrl : peekCachedObjectUrl(itemId));
  const [src, setSrc] = useState(initial || '');
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!itemUrl) {
      setSrc('');
      setFailed(false);
      return undefined;
    }

    if (isDirectMediaUrl(itemUrl)) {
      setSrc(itemUrl);
      setFailed(false);
      return undefined;
    }

    const cached = peekCachedObjectUrl(itemId);
    if (cached) {
      setSrc(cached);
      setFailed(false);
      return undefined;
    }

    let cancelled = false;
    setFailed(false);
    loadLibraryMediaObjectUrl(itemId, itemUrl)
      .then((url) => {
        if (!cancelled) setSrc(url);
      })
      .catch(() => {
        if (!cancelled) setFailed(true);
      });

    return () => {
      cancelled = true;
    };
  }, [itemId, itemUrl]);

  return { src, failed };
}

export function LibraryImage({ item, alt = '', className, ...props }) {
  const { src, failed } = useLibraryMediaSrc(item);

  if (failed || !src) {
    return <div className={cn('bg-muted', className)} aria-hidden={!alt} {...props} />;
  }

  return <img src={src} alt={alt} className={className} {...props} />;
}

export function LibraryVideo({ item, className, ...props }) {
  const { src, failed } = useLibraryMediaSrc(item);

  if (failed || !src) {
    return <div className={cn('bg-black', className)} {...props} />;
  }

  return <video src={src} className={className} {...props} />;
}
