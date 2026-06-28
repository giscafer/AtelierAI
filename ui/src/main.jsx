import { StrictMode, Suspense } from 'react';
import { createRoot } from 'react-dom/client';
import { createBrowserRouter, RouterProvider } from 'react-router';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

import './i18n/index.js';
import './index.css';
import App from './App.jsx';
import Layout from './layouts/Default/index.jsx';
import HomePage from './pages/Home/index.jsx';
import GarmentThreeViewPage from './pages/GarmentThreeView/index.jsx';
import LaceVisualPage from './pages/LaceVisual/index.jsx';
import LibraryPage from './pages/LibraryPage/index.jsx';
import ProjectOverviewPage from './pages/ProjectOverviewPage/index.jsx';
import { WebSocketProvider } from './contexts/WebSocketContext/index.jsx';

const queryClient = new QueryClient();

const router = createBrowserRouter([
  {
    Component: App,
    children: [
      {
        path: '/',
        Component: Layout,
        children: [
          { path: '', Component: HomePage },
          { path: 'lace-visual', Component: LaceVisualPage },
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
      <WebSocketProvider>
        <Suspense fallback={null}>
          <RouterProvider router={router} />
        </Suspense>
      </WebSocketProvider>
    </QueryClientProvider>
  </StrictMode>,
);
