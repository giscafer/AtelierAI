'use client';

import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from 'react';

import { apiJson } from '@/lib/apiClient.js';
import {
  authClientMode,
  useCookieAuth,
  useFirebaseOAuth,
  useHybridAuth,
  useProxyAuth,
} from '@/lib/authConfig.js';
import {
  proxyLogin,
  proxyLogout,
  proxyRefreshSession,
  proxyRegister,
} from '@/lib/authProxy.js';
import {
  authDisabled,
  completeMagicLinkSignIn,
  firebaseConfigured,
  firebaseSignOut,
  sendMagicLink,
  signInWithGoogle,
  subscribeAuthState,
} from '@/lib/firebase.js';

const AuthContext = createContext(null);

function profileToUser(profile) {
  if (!profile) return null;
  return {
    uid: profile.uid,
    email: profile.email,
    displayName: profile.display_name,
  };
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [profile, setProfile] = useState(null);
  const [loading, setLoading] = useState(true);

  const refreshProfile = useCallback(async (options = {}) => {
    const me = await apiJson('/api/auth/me', options);
    setProfile(me);
    setUser(profileToUser(me));
    return me;
  }, []);

  useEffect(() => {
    if (authDisabled) {
      refreshProfile()
        .catch(() => {
          setProfile(null);
          setUser(null);
        })
        .finally(() => setLoading(false));
      return undefined;
    }

    let cancelled = false;
    const silent = { skipUnauthorizedRedirect: true };

    async function restoreCookieSession() {
      if (!useCookieAuth) return false;
      try {
        await refreshProfile(silent);
        return true;
      } catch {
        try {
          const me = await proxyRefreshSession();
          if (!cancelled) {
            setProfile(me);
            setUser(profileToUser(me));
          }
          return true;
        } catch {
          return false;
        }
      }
    }

    let unsubFirebase = () => {};

    (async () => {
      const hasCookieSession = await restoreCookieSession();

      if (cancelled) return;

      if (useFirebaseOAuth && firebaseConfigured) {
        if (!useHybridAuth) {
          completeMagicLinkSignIn().catch(() => {});
        }

        unsubFirebase = await subscribeAuthState(async (firebaseUser) => {
          if (cancelled) return;
          if (firebaseUser) {
            setUser(firebaseUser);
            try {
              await refreshProfile(silent);
            } catch {
              if (!cancelled) setProfile(null);
            }
          } else if (!hasCookieSession) {
            setUser(null);
            setProfile(null);
          }
          if (!cancelled) setLoading(false);
        });
        return;
      }

      if (!cancelled) setLoading(false);
    })();

    return () => {
      cancelled = true;
      unsubFirebase();
    };
  }, [refreshProfile]);

  const signInGoogle = useCallback(async () => {
    await signInWithGoogle();
  }, []);

  const signInEmailLink = useCallback(async (email) => {
    await sendMagicLink(email);
  }, []);

  const signInEmailPassword = useCallback(async (email, password) => {
    const me = await proxyLogin(email, password);
    setProfile(me);
    setUser(profileToUser(me));
    return me;
  }, []);

  const registerEmailPassword = useCallback(async (email, password) => {
    const me = await proxyRegister(email, password);
    setProfile(me);
    setUser(profileToUser(me));
    return me;
  }, []);

  const signOut = useCallback(async () => {
    if (useCookieAuth) {
      await proxyLogout().catch(() => {});
    }
    if (useFirebaseOAuth) {
      await firebaseSignOut().catch(() => {});
    }
    setUser(null);
    setProfile(null);
  }, []);

  const value = useMemo(
    () => ({
      user,
      profile,
      loading,
      isAuthenticated: authDisabled ? Boolean(profile) : Boolean(user),
      isAdmin: profile?.role === 'admin' || profile?.role === 'super_admin',
      isSuperAdmin: profile?.role === 'super_admin',
      authDisabled,
      authClientMode,
      useProxyAuth,
      useCookieAuth,
      useHybridAuth,
      firebaseConfigured,
      signInGoogle,
      signInEmailLink,
      signInEmailPassword,
      registerEmailPassword,
      signOut,
      refreshProfile,
    }),
    [
      user,
      profile,
      loading,
      signInGoogle,
      signInEmailLink,
      signInEmailPassword,
      registerEmailPassword,
      signOut,
      refreshProfile,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}
