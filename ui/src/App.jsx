import { Outlet } from 'react-router';

import GoogleAnalytics from '@/components/GoogleAnalytics/index.jsx';

export default function App() {
  return (
    <>
      <GoogleAnalytics />
      <Outlet />
    </>
  );
}
