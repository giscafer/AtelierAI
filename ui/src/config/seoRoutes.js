/** Per-route SEO for studio layout pages (landing handles its own meta). */
export const SEO_ROUTES = {
  '/design-studio': { i18nKey: 'designStudio', canonicalPath: '/design-studio' },
  '/panorama-weaver': { i18nKey: 'panoramaWeaver', canonicalPath: '/panorama-weaver' },
  '/garment-three-view': { i18nKey: 'garmentThreeView', canonicalPath: '/garment-three-view' },
  '/library': { i18nKey: 'library', canonicalPath: '/library' },
  '/about': { i18nKey: 'about', canonicalPath: '/about' },
  '/account': { i18nKey: 'account', canonicalPath: '/account' },
  '/feedback': { i18nKey: 'feedback', canonicalPath: '/feedback' },
};

export const DEFAULT_SEO_ROUTE = SEO_ROUTES['/design-studio'];

export function resolveSeoRoute(pathname) {
  return SEO_ROUTES[pathname] ?? DEFAULT_SEO_ROUTE;
}
