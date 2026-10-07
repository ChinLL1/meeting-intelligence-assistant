import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { PageState } from '../components/ui/PageState';
import { useAuth } from './AuthProvider';

export function ProtectedRoute() {
  const { status } = useAuth();
  const location = useLocation();

  if (status === 'loading') {
    return <PageState kind="loading" title="Restoring your session" description="Checking your signed-in session…" />;
  }
  if (status === 'anonymous') {
    return <Navigate replace state={{ from: location.pathname }} to="/login" />;
  }
  return <Outlet />;
}

export function PublicOnlyRoute() {
  const { status } = useAuth();
  if (status === 'loading') {
    return <PageState kind="loading" title="Restoring your session" description="Checking your signed-in session…" />;
  }
  return status === 'authenticated' ? <Navigate replace to="/meetings" /> : <Outlet />;
}
