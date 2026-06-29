import { useProxyAuth } from '@/lib/authConfig.js';

const firebaseConfig = {
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY,
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN,
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID,
  appId: import.meta.env.VITE_FIREBASE_APP_ID,
  storageBucket: import.meta.env.VITE_FIREBASE_STORAGE_BUCKET,
  messagingSenderId: import.meta.env.VITE_FIREBASE_MESSAGING_SENDER_ID,
  measurementId: import.meta.env.VITE_FIREBASE_MEASUREMENT_ID,
};

/** Explicit dev bypass only — never infer from missing Firebase config. */
export const authDisabled = import.meta.env.VITE_AUTH_DISABLED === '1';

export const firebaseConfigured =
  !useProxyAuth && Boolean(firebaseConfig.apiKey && firebaseConfig.projectId);

let app = null;
let auth = null;

async function ensureFirebaseAuth() {
  if (useProxyAuth || !firebaseConfigured) return null;
  if (auth) return auth;
  const { initializeApp } = await import('firebase/app');
  const { getAuth } = await import('firebase/auth');
  app = initializeApp(firebaseConfig);
  auth = getAuth(app);
  return auth;
}

export async function getAuthInstance() {
  return ensureFirebaseAuth();
}

export async function signInWithGoogle() {
  const instance = await ensureFirebaseAuth();
  if (!instance) throw new Error('Firebase Auth not configured');
  const { GoogleAuthProvider, signInWithPopup } = await import('firebase/auth');
  const provider = new GoogleAuthProvider();
  return signInWithPopup(instance, provider);
}

export async function sendMagicLink(email) {
  const instance = await ensureFirebaseAuth();
  if (!instance) throw new Error('Firebase Auth not configured');
  const { sendSignInLinkToEmail } = await import('firebase/auth');
  const { firebaseLocale } = await import('@/lib/firebaseLocale.js');
  instance.languageCode = firebaseLocale();
  const actionCodeSettings = {
    url: `${window.location.origin}/login`,
    handleCodeInApp: true,
  };
  await sendSignInLinkToEmail(instance, email, actionCodeSettings);
  window.localStorage.setItem('emailForSignIn', email);
}

export async function completeMagicLinkSignIn() {
  const instance = await ensureFirebaseAuth();
  if (!instance) return null;
  const { isSignInWithEmailLink, signInWithEmailLink } = await import('firebase/auth');
  if (!isSignInWithEmailLink(instance, window.location.href)) return null;
  let email = window.localStorage.getItem('emailForSignIn');
  if (!email) {
    email = window.prompt('请输入登录邮箱');
  }
  if (!email) throw new Error('Email required');
  const result = await signInWithEmailLink(instance, email, window.location.href);
  window.localStorage.removeItem('emailForSignIn');
  return result;
}

export async function firebaseSignOut() {
  const instance = await ensureFirebaseAuth();
  if (instance) {
    const { signOut } = await import('firebase/auth');
    await signOut(instance);
  }
}

export async function getIdToken(forceRefresh = false) {
  if (authDisabled || useProxyAuth) return null;
  const instance = await ensureFirebaseAuth();
  if (!instance?.currentUser) return null;
  return instance.currentUser.getIdToken(forceRefresh);
}

export async function subscribeAuthState(callback) {
  if (useProxyAuth || !firebaseConfigured) {
    callback(null);
    return () => {};
  }
  const instance = await ensureFirebaseAuth();
  if (!instance) {
    callback(null);
    return () => {};
  }
  const { onAuthStateChanged } = await import('firebase/auth');
  return onAuthStateChanged(instance, callback);
}
