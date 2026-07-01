import { StrictMode, Suspense } from 'react';
import { createRoot } from 'react-dom/client';
import { createBrowserRouter, RouterProvider } from 'react-router';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

import './i18n/index.js';
import './index.css';
import App from './App.jsx';
import AdminRoute from '@/components/AdminRoute.jsx';
import ProtectedRoute from '@/components/ProtectedRoute.jsx';
import Layout from './layouts/Default/index.jsx';
import LandingPage from './pages/Landing/index.jsx';
import DesignStudioPage from './pages/DesignStudio/index.jsx';
import GarmentThreeViewPage from './pages/GarmentThreeView/index.jsx';
import PanoramaWeaverPage from './pages/PanoramaWeaver/index.jsx';
import LibraryPage from './pages/LibraryPage/index.jsx';
import ProjectOverviewPage from './pages/ProjectOverviewPage/index.jsx';
import LoginPage from './pages/Login/index.jsx';
import ResetPasswordPage from './pages/ResetPassword/index.jsx';
import VerifyEmailPage from './pages/VerifyEmail/index.jsx';
import NotFoundPage from './pages/NotFound/index.jsx';
import RouteError from '@/components/RouteError/index.jsx';
import FeedbackPage from './pages/FeedbackPage/index.jsx';
import AdminPage from './pages/Admin/index.jsx';
import AccountPage from './pages/Account/index.jsx';
import { AgentStreamProvider } from './contexts/AgentStreamContext/index.jsx';
import { AuthProvider } from './contexts/AuthContext/index.jsx';
import AuthQueryReset from '@/components/AuthQueryReset/index.jsx';

const queryClient = new QueryClient();

const router = createBrowserRouter([
  {
    Component: App,
    errorElement: <RouteError />,
    children: [
      { index: true, Component: LandingPage },
      { path: 'login', Component: LoginPage },
      { path: 'reset-password', Component: ResetPasswordPage },
      { path: 'verify-email', Component: VerifyEmailPage },
      {
        Component: Layout,
        children: [
          {
            path: 'design-studio',
            element: (
              <ProtectedRoute>
                <DesignStudioPage />
              </ProtectedRoute>
            ),
          },
          {
            path: 'panorama-weaver',
            element: (
              <ProtectedRoute>
                <PanoramaWeaverPage />
              </ProtectedRoute>
            ),
          },
          {
            path: 'garment-three-view',
            element: (
              <ProtectedRoute>
                <GarmentThreeViewPage />
              </ProtectedRoute>
            ),
          },
          {
            path: 'library',
            element: (
              <ProtectedRoute>
                <LibraryPage />
              </ProtectedRoute>
            ),
          },
          { path: 'about', Component: ProjectOverviewPage },
          {
            path: 'feedback',
            element: (
              <ProtectedRoute>
                <FeedbackPage />
              </ProtectedRoute>
            ),
          },
          {
            path: 'account',
            element: (
              <ProtectedRoute>
                <AccountPage />
              </ProtectedRoute>
            ),
          },
          {
            path: 'admin',
            element: (
              <ProtectedRoute>
                <AdminRoute>
                  <AdminPage />
                </AdminRoute>
              </ProtectedRoute>
            ),
          },
        ],
      },
      { path: '*', Component: NotFoundPage },
    ],
  },
]);

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <AuthQueryReset />
        <AgentStreamProvider>
          <Suspense fallback={null}>
            <RouterProvider router={router} />
          </Suspense>
        </AgentStreamProvider>
      </AuthProvider>
    </QueryClientProvider>
  </StrictMode>,
);
