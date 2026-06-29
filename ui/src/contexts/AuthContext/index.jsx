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
  auth,
  authDisabled,
  completeMagicLinkSignIn,
  firebaseConfigured,
  firebaseSignOut,
  sendMagicLink,
  signInWithGoogle,
} from '@/lib/firebase.js';
import { onAuthStateChanged } from 'firebase/auth';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [profile, setProfile] = useState(null);
  const [loading, setLoading] = useState(true);

  const refreshProfile = useCallback(async () => {
    if (authDisabled) {
      const me = await apiJson('/api/auth/me');
      setProfile(me);
      setUser({ uid: me.uid, email: me.email, displayName: me.display_name });
      return me;
    }
    const me = await apiJson('/api/auth/me');
    setProfile(me);
    return me;
  }, []);

  useEffect(() => {
    if (authDisabled) {
      refreshProfile()
        .catch(() => setProfile(null))
        .finally(() => setLoading(false));
      return undefined;
    }

    if (!firebaseConfigured || !auth) {
      setUser(null);
      setProfile(null);
      setLoading(false);
      return undefined;
    }

    let cancelled = false;

    completeMagicLinkSignIn().catch(() => {});

    const unsub = onAuthStateChanged(auth, async (firebaseUser) => {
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

  const signOut = useCallback(async () => {
    await firebaseSignOut();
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
      firebaseConfigured,
      signInGoogle,
      signInEmailLink,
      signOut,
      refreshProfile,
    }),
    [user, profile, loading, signInGoogle, signInEmailLink, signOut, refreshProfile],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}
