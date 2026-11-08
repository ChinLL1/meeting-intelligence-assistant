import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import App from './App';
import { AuthProvider } from './auth/AuthProvider';
import { ServiceProvider } from './services/ServiceProvider';
import './styles/index.css';
import { startLiquidGlass } from './styles/liquidGlass';
import { applyInitialTheme } from './styles/theme';

applyInitialTheme();
// The parts whose edges bend the page behind them. Chromium redraws this filter on the CPU
// whenever anything on screen moves: on every content panel, scrolling fell to about 20
// frames a second, so the content panels keep the CSS glass (same tint and rim) instead.
startLiquidGlass('.sidebar, .topbar__user, .theme-toggle, .auth-card');

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <BrowserRouter>
      <AuthProvider>
        <ServiceProvider>
          <App />
        </ServiceProvider>
      </AuthProvider>
    </BrowserRouter>
  </React.StrictMode>,
);
