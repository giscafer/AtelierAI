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
import { authClientMode, useProxyAuth } from '@/lib/authConfig.js';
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

    if (useProxyAuth) {
      let cancelled = false;
      const silent = { skipUnauthorizedRedirect: true };
      (async () => {
        try {
          await refreshProfile(silent);
        } catch {
          try {
            const me = await proxyRefreshSession();
            if (!cancelled) {
              setProfile(me);
              setUser(profileToUser(me));
            }
          } catch {
            if (!cancelled) {
              setProfile(null);
              setUser(null);
            }
          }
        } finally {
          if (!cancelled) setLoading(false);
        }
      })();
      return () => {
        cancelled = true;
      };
    }

    if (!firebaseConfigured) {
      setUser(null);
      setProfile(null);
      setLoading(false);
      return undefined;
    }

    let cancelled = false;

    completeMagicLinkSignIn().catch(() => {});

    let unsub = () => {};

    subscribeAuthState(async (firebaseUser) => {
      if (cancelled) return;
      setUser(firebaseUser);
      if (firebaseUser) {
        try {
          await refreshProfile();
        } catch {
          setProfile(null);
        }
      } else {
        setProfile(null);
      }
      setLoading(false);
    }).then((fn) => {
      unsub = fn;
    });

    return () => {
      cancelled = true;
      unsub();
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
    if (useProxyAuth) {
      await proxyLogout().catch(() => {});
    } else {
      await firebaseSignOut();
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
