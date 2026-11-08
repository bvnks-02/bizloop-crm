import { Suspense, useState } from 'react';
import { Outlet } from 'react-router-dom';
import { QuickAddProvider } from '../QuickAdd';
import { Loading } from '../ui';
import Sidebar from './Sidebar';
import Topbar from './Topbar';

export default function Layout() {
  const [open, setOpen] = useState(false);
  return (
    <QuickAddProvider>
      <div className="min-h-screen">
        <Sidebar open={open} onClose={() => setOpen(false)} />
        <div className="lg:ps-64">
          <Topbar onMenu={() => setOpen(true)} />
          <main className="mx-auto max-w-7xl px-4 py-6 lg:px-8 lg:py-8">
            <Suspense fallback={<Loading />}>
              <Outlet />
            </Suspense>
          </main>
        </div>
      </div>
    </QuickAddProvider>
  );
}
