export type ApiMode = 'mock' | 'http';

const configuredMode = import.meta.env.VITE_API_MODE?.trim().toLowerCase();

export const environment = {
  apiMode: configuredMode === 'http' ? 'http' : 'mock' as ApiMode,
  backendBaseUrl: (import.meta.env.VITE_BACKEND_BASE_URL ?? 'http://localhost:8000')
    .replace(/\/$/, ''),
  pollingIntervalMs: 2_000,
};

export const isMockMode = environment.apiMode === 'mock';
