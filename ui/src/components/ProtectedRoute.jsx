import { Navigate, useLocation } from 'react-router';

import { useAuth } from '@/contexts/AuthContext/index.jsx';

export default function ProtectedRoute({ children }) {
  const { isAuthenticated, loading, authDisabled } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="flex min-h-[40vh] items-center justify-center text-muted-foreground">
        …
      </div>
    );
  }

  if (!isAuthenticated && !authDisabled) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }

  return children;
}
