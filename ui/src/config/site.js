/** Public site URL used for canonical links and Open Graph metadata. */
export const SITE_URL = import.meta.env.VITE_SITE_URL?.trim() || 'https://example.com';

export const SITE_NAME = 'Atelier AI';

/** Default share image for the marketing landing page. */
export const LANDING_OG_IMAGE = '/images/weaver_grid_image.png';

/** Operations / sales contact (footer dialog & about page). */
export const SALES_CONTACT_EMAIL =
  import.meta.env.VITE_AUTH_EMAIL_REPLY_TO?.trim() || 'support@example.com';

/** Technical support contact (footer dialog). */
export const TECH_CONTACT_EMAIL =
  import.meta.env.VITE_SUPPORT_EMAIL?.trim() || 'support@example.com';

/** @deprecated Use SALES_CONTACT_EMAIL */
export const AUTH_EMAIL_REPLY_TO = SALES_CONTACT_EMAIL;
