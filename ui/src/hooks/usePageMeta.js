import { useEffect } from 'react';

import { SITE_NAME, SITE_URL } from '@/config/site.js';

const MANAGED = 'data-page-meta';

function upsertMeta(name, content, { property = false } = {}) {
  const attr = property ? 'property' : 'name';
  const selector = property ? `meta[property="${name}"]` : `meta[name="${name}"]`;
  let el = document.head.querySelector(`${selector}[${MANAGED}]`);
  if (!el) {
    el = document.head.querySelector(selector);
  }
  if (!el) {
    el = document.createElement('meta');
    el.setAttribute(attr, name);
    el.setAttribute(MANAGED, 'true');
    document.head.appendChild(el);
  }
  el.setAttribute('content', content);
}

function upsertLink(rel, href) {
  let el = document.head.querySelector(`link[rel="${rel}"][${MANAGED}]`);
  if (!el) {
    el = document.head.querySelector(`link[rel="${rel}"]`);
  }
  if (!el) {
    el = document.createElement('link');
    el.setAttribute('rel', rel);
    el.setAttribute(MANAGED, 'true');
    document.head.appendChild(el);
  }
  el.setAttribute('href', href);
}

/**
 * Updates document title, meta description, Open Graph / Twitter tags, canonical URL,
 * and optional JSON-LD for the current route.
 */
export function usePageMeta({ title, description, path = '', keywords, jsonLd, image }) {
  useEffect(() => {
    const url = `${SITE_URL}${path}`;
    const imageUrl = image?.startsWith('http') ? image : image ? `${SITE_URL}${image}` : null;

    document.title = title;
    upsertMeta('description', description);
    upsertMeta('robots', 'index, follow');
    if (keywords) {
      upsertMeta('keywords', keywords);
    }

    upsertMeta('og:title', title, { property: true });
    upsertMeta('og:description', description, { property: true });
    upsertMeta('og:url', url, { property: true });
    upsertMeta('og:type', 'website', { property: true });
    upsertMeta('og:site_name', SITE_NAME, { property: true });
    upsertMeta('og:locale', document.documentElement.lang === 'zh-CN' ? 'zh_CN' : 'en_US', {
      property: true,
    });
    if (imageUrl) {
      upsertMeta('og:image', imageUrl, { property: true });
    }

    upsertMeta('twitter:card', imageUrl ? 'summary_large_image' : 'summary');
    upsertMeta('twitter:title', title);
    upsertMeta('twitter:description', description);
    if (imageUrl) {
      upsertMeta('twitter:image', imageUrl);
    }

    upsertLink('canonical', url);

    let scriptEl = document.head.querySelector(`script[type="application/ld+json"][${MANAGED}]`);
    if (jsonLd) {
      if (!scriptEl) {
        scriptEl = document.createElement('script');
        scriptEl.type = 'application/ld+json';
        scriptEl.setAttribute(MANAGED, 'true');
        document.head.appendChild(scriptEl);
      }
      scriptEl.textContent = JSON.stringify(jsonLd);
    } else if (scriptEl) {
      scriptEl.remove();
    }
  }, [title, description, path, keywords, jsonLd, image]);
}
