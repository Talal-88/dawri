import type { RouteObject } from 'react-router';
import { AppLayout } from './components/AppLayout';
import { AdminPage } from './pages/admin/AdminPage';
import { JoinPage } from './pages/customer/JoinPage';
import { TicketPage } from './pages/customer/TicketPage';
import { DisplayPage } from './pages/display/DisplayPage';
import { HomePage } from './pages/HomePage';
import { NotFoundPage } from './pages/NotFoundPage';
import { StaffPage } from './pages/staff/StaffPage';

export const routes: RouteObject[] = [
  {
    element: <AppLayout />,
    children: [
      { index: true, element: <HomePage /> },
      { path: 'b/:slug', element: <JoinPage /> },
      { path: 't/:ticketId', element: <TicketPage /> },
      { path: 'staff', element: <StaffPage /> },
      { path: 'admin', element: <AdminPage /> },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
  { path: 'display/:slug', element: <DisplayPage /> },
];
