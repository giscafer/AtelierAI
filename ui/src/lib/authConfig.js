/** Auth client mode: sdk (Firebase Web SDK) | proxy (backend REST + cookies). */

export const authClientMode = import.meta.env.VITE_AUTH_CLIENT_MODE === 'proxy' ? 'proxy' : 'sdk';

export const useProxyAuth = authClientMode === 'proxy';

export const useSdkAuth = authClientMode === 'sdk';
