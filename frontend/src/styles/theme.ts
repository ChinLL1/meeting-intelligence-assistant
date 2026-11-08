export type Theme = 'light' | 'dark';

const STORAGE_KEY = 'theme';

/** Sets `data-theme` on <html> before the first render: the saved choice, else light. */
export function applyInitialTheme(): void {
  let saved: string | null = null;
  try {
    saved = localStorage.getItem(STORAGE_KEY);
  } catch {
    // storage can be blocked; fall back to light
  }
  // Light is the default: the glass reads best on a bright page. Dark is one click away.
  document.documentElement.dataset.theme = saved === 'dark' ? 'dark' : 'light';
}

export function currentTheme(): Theme {
  return document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light';
}

export function setTheme(theme: Theme): void {
  document.documentElement.dataset.theme = theme;
  try {
    localStorage.setItem(STORAGE_KEY, theme);
  } catch {
    // the choice then lasts for this page load only
  }
}
