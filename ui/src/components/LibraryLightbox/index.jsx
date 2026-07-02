import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import Lightbox from 'yet-another-react-lightbox';
import Captions from 'yet-another-react-lightbox/plugins/captions';
import Counter from 'yet-another-react-lightbox/plugins/counter';
import Download from 'yet-another-react-lightbox/plugins/download';
import Zoom from 'yet-another-react-lightbox/plugins/zoom';
import 'yet-another-react-lightbox/styles.css';
import 'yet-another-react-lightbox/plugins/captions.css';
import 'yet-another-react-lightbox/plugins/counter.css';

import {
  downloadLibraryItem,
  downloadLibraryItemSync,
  isDirectMediaUrl,
  loadLibraryMediaObjectUrl,
  peekCachedObjectUrl,
  resolveArtifactMediaSrc,
  resolveLibraryDownloadUrl,
} from '@/lib/libraryMedia.js';

async function resolveSlideSrc(item) {
  const inline = resolveArtifactMediaSrc(item);
  if (inline.startsWith('data:')) return inline;

  let src = resolveLibraryDownloadUrl(item);
  if (item?.url && !isDirectMediaUrl(item.url) && !peekCachedObjectUrl(item.id)) {
    src = await loadLibraryMediaObjectUrl(item.id, item.url);
  }
  return src || item?.url || '';
}

export default function LibraryLightbox({ open, index, items, onClose, getSlideTitle }) {
  const { t } = useTranslation();
  const [slides, setSlides] = useState([]);

  useEffect(() => {
    if (!open || !items?.length) {
      setSlides([]);
      return undefined;
    }

    let cancelled = false;
    Promise.all(
      items.map(async (item) => {
        const src = await resolveSlideSrc(item);
        const title = getSlideTitle(item);
        return {
          src,
          title,
          description: item.caption?.trim() || undefined,
          download: { url: src, filename: item.filename || 'image.png' },
          libraryItem: item,
        };
      }),
    ).then((resolved) => {
      if (!cancelled) {
        setSlides(resolved.filter((slide) => slide.src));
      }
    });

    return () => {
      cancelled = true;
    };
  }, [open, items, getSlideTitle]);

  return (
    <Lightbox
      open={open}
      close={onClose}
      index={index}
      slides={slides}
      plugins={[Zoom, Captions, Download, Counter]}
      carousel={{ finite: items.length <= 1 }}
      captions={{ showToggle: items.some((item) => item.caption?.trim()) }}
      counter={{ container: { style: { top: 0, bottom: 'unset' } } }}
      zoom={{ maxZoomPixelRatio: 4, scrollToZoom: true }}
      download={{
        download: ({ slide }) => {
          const item = slide.libraryItem;
          if (!item) return;
          const inline = resolveArtifactMediaSrc(item);
          if (inline.startsWith('data:')) {
            const link = document.createElement('a');
            link.href = inline;
            link.download = item.filename || 'image.png';
            link.rel = 'noopener';
            document.body.appendChild(link);
            link.click();
            link.remove();
            return;
          }
          if (!downloadLibraryItemSync(item)) {
            void downloadLibraryItem(item);
          }
        },
      }}
      labels={{
        Close: t('common.close'),
        Download: t('common.download'),
        Next: t('library.lightboxNext'),
        Previous: t('library.lightboxPrevious'),
      }}
      controller={{ closeOnBackdropClick: true }}
      styles={{
        root: { zIndex: 10000 },
        container: { backgroundColor: 'rgba(0, 0, 0, 0.94)' },
      }}
    />
  );
}
