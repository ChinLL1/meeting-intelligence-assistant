import { CalendarDays, GraduationCap, LayoutDashboard, Plus, Settings, Sparkles } from 'lucide-react';
import { NavLink, Outlet } from 'react-router-dom';

export function AppShell() {
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand__mark"><Sparkles size={21} aria-hidden="true" /></span>
          <span>
            <strong>Meetwise</strong>
            <small>Intelligence workspace</small>
          </span>
        </div>

        <nav className="sidebar__nav" aria-label="Primary navigation">
          <span className="nav-label">Workspace</span>
          <NavLink to="/meetings" className={({ isActive }) => `nav-link${isActive ? ' nav-link--active' : ''}`}>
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
          <div className="environment-note"><Settings size={14} /> Phase 1 · Mock services</div>
        </div>
      </aside>

      <div className="app-main">
        <header className="topbar">
          <div className="mobile-brand"><Sparkles size={19} /> Meetwise</div>
          <div className="topbar__context">
            <CalendarDays size={17} aria-hidden="true" />
            <span>Meeting Intelligence Assistant</span>
          </div>
          <div className="avatar" aria-label="Group 5 workspace">G5</div>
        </header>
        <main className="page-container">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
