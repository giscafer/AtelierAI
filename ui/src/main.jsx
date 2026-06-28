import { StrictMode, Suspense } from 'react';
import { createRoot } from 'react-dom/client';
import { createBrowserRouter, RouterProvider } from 'react-router';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

import './i18n/index.js';
import './index.css';
import App from './App.jsx';
import Layout from './layouts/Default/index.jsx';
import LandingPage from './pages/Landing/index.jsx';
import DesignStudioPage from './pages/DesignStudio/index.jsx';
import GarmentThreeViewPage from './pages/GarmentThreeView/index.jsx';
import PanoramaWeaverPage from './pages/PanoramaWeaver/index.jsx';
import LibraryPage from './pages/LibraryPage/index.jsx';
import ProjectOverviewPage from './pages/ProjectOverviewPage/index.jsx';
import { AgentStreamProvider } from './contexts/AgentStreamContext/index.jsx';

const queryClient = new QueryClient();

const router = createBrowserRouter([
  {
    Component: App,
    children: [
      { index: true, Component: LandingPage },
      {
        Component: Layout,
        children: [
          { path: 'design-studio', Component: DesignStudioPage },
          { path: 'panorama-weaver', Component: PanoramaWeaverPage },
          { path: 'garment-three-view', Component: GarmentThreeViewPage },
          { path: 'library', Component: LibraryPage },
          { path: 'about', Component: ProjectOverviewPage },
        ],
      },
    ],
  },
]);

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <AgentStreamProvider>
        <Suspense fallback={null}>
          <RouterProvider router={router} />
        </Suspense>
      </AgentStreamProvider>
    </QueryClientProvider>
  </StrictMode>,
);
