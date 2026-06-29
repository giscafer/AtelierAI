/** Auth client mode: sdk | proxy | hybrid (proxy email/password + Firebase OAuth). */

const mode = import.meta.env.VITE_AUTH_CLIENT_MODE?.trim().toLowerCase();

export const authClientMode =
  mode === 'proxy' ? 'proxy' : mode === 'hybrid' ? 'hybrid' : 'sdk';

/** Email/password via backend REST + HttpOnly cookies. */
export const useCookieAuth = authClientMode === 'proxy' || authClientMode === 'hybrid';

/** @deprecated Use useCookieAuth — true only in strict proxy mode. */
export const useProxyAuth = authClientMode === 'proxy';

export const useSdkAuth = authClientMode === 'sdk';

export const useHybridAuth = authClientMode === 'hybrid';

/** Google (and Magic Link in sdk mode) via Firebase Web SDK in the browser. */
export const useFirebaseOAuth = authClientMode === 'sdk' || authClientMode === 'hybrid';
