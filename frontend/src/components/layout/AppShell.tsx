import { CalendarDays, GraduationCap, LayoutDashboard, LogOut, Plus, Settings, Sparkles } from 'lucide-react';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../../auth/AuthProvider';
import { ThemeToggle } from './ThemeToggle';

export function AppShell() {
  const { user, logout, isMockMode } = useAuth();
  const navigate = useNavigate();
  const { pathname } = useLocation();

  const signOut = async () => {
    try {
      await logout();
    } catch (error) {
      console.error('The backend logout request failed; the local session was cleared.', error);
    } finally {
      navigate('/login', { replace: true });
    }
  };

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand__mark"><Sparkles size={21} aria-hidden="true" /></span>
          <span>
            <strong>Meeting Intelligence</strong>
            <small>Assistant</small>
          </span>
        </div>

        <nav className="sidebar__nav" aria-label="Primary navigation">
          <span className="nav-label">Workspace</span>
          <NavLink to="/meetings" className={({ isActive }) => `nav-link${isActive && pathname !== '/meetings/new' ? ' nav-link--active' : ''}`}>
            <LayoutDashboard size={18} aria-hidden="true" />
            Meetings
          </NavLink>
          <NavLink to="/meetings/new" className={({ isActive }) => `nav-link${isActive ? ' nav-link--active' : ''}`}>
            <Plus size={18} aria-hidden="true" />
            New meeting
          </NavLink>
        </nav>

        <div className="sidebar__footer">
          <div className="project-card">
            <GraduationCap size={20} aria-hidden="true" />
            <span><strong>SC3099</strong><small>Group 5 Capstone</small></span>
          </div>
          {isMockMode ? <div className="environment-note"><Settings size={14} /> Phase 1 · Mock services</div> : null}
        </div>
      </aside>

      <div className="app-main">
        <header className="topbar">
          <div className="mobile-brand"><Sparkles size={19} /> Meeting Intelligence</div>
          <div className="topbar__context">
            <CalendarDays size={17} aria-hidden="true" />
            <span>Meeting Intelligence Assistant</span>
          </div>
          <ThemeToggle />
          <div className="topbar__user">
            <div><strong>{user?.name}</strong><small>{user?.email}</small></div>
            <div className="avatar" aria-hidden="true">{user?.name.slice(0, 2).toUpperCase()}</div>
            <button className="logout-button" onClick={signOut} type="button" aria-label="Sign out"><LogOut size={16} /></button>
          </div>
        </header>
        <main className="page-container">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
