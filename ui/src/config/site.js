/** Public site URL used for canonical links, Open Graph, and sitemap. */
export const SITE_URL = import.meta.env.VITE_SITE_URL ?? 'https://atelier.leekhub.com';

export const SITE_NAME = 'Atelier AI';

/** Default share image for the marketing landing page. */
export const LANDING_OG_IMAGE = '/images/weaver_grid_image.png';

/** Partnership / support contact shown in the landing footer (mailto). */
export const AUTH_EMAIL_REPLY_TO = import.meta.env.VITE_AUTH_EMAIL_REPLY_TO?.trim() ?? '';
