/** In-memory cache so list / detail / lightbox share one fetch per library item. */

const objectUrlCache = new Map();
const inflight = new Map();

export function clearLibraryMediaCache() {
  for (const url of objectUrlCache.values()) {
    if (typeof url === 'string' && url.startsWith('blob:')) {
      URL.revokeObjectURL(url);
    }
  }
  objectUrlCache.clear();
  inflight.clear();
}

export function isDirectMediaUrl(url) {
  return Boolean(url) && !url.startsWith('/api/library/');
}

export function peekCachedObjectUrl(itemId) {
  if (!itemId) return null;
  return objectUrlCache.get(itemId) ?? null;
}

export function resolveLibraryDownloadUrl(item) {
  if (!item?.url) return '';
  if (isDirectMediaUrl(item.url)) return item.url;
  return peekCachedObjectUrl(item.id) || item.url;
}

/** Inline artifact (workflow SSE) or direct URL — shared by gallery thumbnails and lightbox. */
export function resolveArtifactMediaSrc(item) {
  if (item?.content && item?.mime_type) {
    return `data:${item.mime_type};base64,${item.content}`;
  }
  if (item?.url) return item.url;
  return '';
}

function triggerDownload(href, filename) {
  const link = document.createElement('a');
  link.href = href;
  link.download = filename || 'download';
  link.rel = 'noopener';
  document.body.appendChild(link);
  link.click();
  link.remove();
}

/** Immediate download when blob URL is already cached (preserves user gesture). */
export function downloadLibraryItemSync(item) {
  if (!item?.url) return false;
  let href = item.url;
  if (!isDirectMediaUrl(href)) {
    href = peekCachedObjectUrl(item.id);
    if (!href) return false;
  }
  triggerDownload(href, item.filename);
  return true;
}

export async function downloadLibraryItem(item) {
  if (downloadLibraryItemSync(item)) return;
  const href = await loadLibraryMediaObjectUrl(item.id, item.url);
  if (!href) return;
  triggerDownload(href, item.filename);
}

export async function loadLibraryMediaObjectUrl(itemId, url) {
  if (!url) return '';
  if (isDirectMediaUrl(url)) return url;

  const cached = peekCachedObjectUrl(itemId);
  if (cached) return cached;

  const pending = inflight.get(itemId);
  if (pending) return pending;

  const promise = fetch(url, { credentials: 'include' })
    .then((res) => {
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return res.blob();
    })
    .then((blob) => {
      const objectUrl = URL.createObjectURL(blob);
      objectUrlCache.set(itemId, objectUrl);
      inflight.delete(itemId);
      return objectUrl;
    })
    .catch((err) => {
      inflight.delete(itemId);
      throw err;
    });

  inflight.set(itemId, promise);
  return promise;
}
