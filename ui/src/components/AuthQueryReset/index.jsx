import { useEffect, useRef } from 'react';
import { useQueryClient } from '@tanstack/react-query';

import { useAuth } from '@/contexts/AuthContext/index.jsx';
import { clearLibraryMediaCache } from '@/lib/libraryMedia.js';

/** Drop cached API data when the signed-in user changes (logout / account switch). */
export default function AuthQueryReset() {
  const queryClient = useQueryClient();
  const { profile, loading } = useAuth();
  const prevUidRef = useRef(undefined);

  useEffect(() => {
    if (loading) return;
    const uid = profile?.uid ?? null;
    if (prevUidRef.current !== undefined && prevUidRef.current !== uid) {
      queryClient.clear();
      clearLibraryMediaCache();
    }
    prevUidRef.current = uid;
  }, [profile?.uid, loading, queryClient]);

  return null;
}
