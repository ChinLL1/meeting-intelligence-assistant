import type { AuthResponse } from '../domain/auth';
import { ApiError, type ValidationIssue } from './ApiError';

interface RequestOptions extends RequestInit {
  authenticated?: boolean;
  retryAfterRefresh?: boolean;
}

type AuthLostListener = () => void;
type SessionListener = (session: AuthResponse) => void;

export class ApiClient {
  private accessToken: string | null = null;
  private refreshPromise: Promise<AuthResponse> | null = null;
  private authLostListeners = new Set<AuthLostListener>();
  private sessionListeners = new Set<SessionListener>();

  constructor(private readonly baseUrl: string) {}

  setAccessToken(token: string | null): void {
    this.accessToken = token;
  }

  onAuthLost(listener: AuthLostListener): () => void {
    this.authLostListeners.add(listener);
    return () => this.authLostListeners.delete(listener);
  }

  onSession(listener: SessionListener): () => void {
    this.sessionListeners.add(listener);
    return () => this.sessionListeners.delete(listener);
  }

  async refresh(signal?: AbortSignal): Promise<AuthResponse> {
    if (!this.refreshPromise) {
      this.refreshPromise = this.request<AuthResponse>('/api/auth/refresh', {
        method: 'POST',
        credentials: 'include',
        authenticated: false,
        retryAfterRefresh: false,
        signal,
      }).then((session) => {
        this.setAccessToken(session.accessToken);
        this.sessionListeners.forEach((listener) => listener(session));
        return session;
      }).catch((error) => {
        this.clearAuthentication();
        throw error;
      }).finally(() => {
        this.refreshPromise = null;
      });
    }
    return this.refreshPromise;
  }

  clearAuthentication(): void {
    this.accessToken = null;
    this.authLostListeners.forEach((listener) => listener());
  }

  async request<T>(path: string, options: RequestOptions = {}): Promise<T> {
    const {
      authenticated = true,
      retryAfterRefresh = true,
      headers: suppliedHeaders,
      ...requestInit
    } = options;
    const headers = new Headers(suppliedHeaders);
    if (authenticated && this.accessToken) {
      headers.set('Authorization', `Bearer ${this.accessToken}`);
    }
    if (requestInit.body && !(requestInit.body instanceof FormData) && !headers.has('Content-Type')) {
      headers.set('Content-Type', 'application/json');
    }

    const response = await fetch(`${this.baseUrl}${path}`, {
      ...requestInit,
      headers,
    });

    if (response.status === 401 && authenticated && retryAfterRefresh) {
      try {
        await this.refresh();
      } catch {
        throw await this.toError(response);
      }
      return this.request<T>(path, { ...options, retryAfterRefresh: false });
    }

    if (response.status === 401 && authenticated) this.clearAuthentication();

    if (!response.ok) throw await this.toError(response);
    if (response.status === 204) return undefined as T;
    return response.json() as Promise<T>;
  }

  async requestBlob(path: string, options: RequestOptions = {}): Promise<Response> {
    const headers = new Headers(options.headers);
    if (this.accessToken) headers.set('Authorization', `Bearer ${this.accessToken}`);
    const response = await fetch(`${this.baseUrl}${path}`, { ...options, headers });
    if (response.status === 401 && options.retryAfterRefresh !== false) {
      await this.refresh();
      return this.requestBlob(path, { ...options, retryAfterRefresh: false });
    }
    if (response.status === 401) this.clearAuthentication();
    if (!response.ok) throw await this.toError(response);
    return response;
  }

  private async toError(response: Response): Promise<ApiError> {
    let message = response.statusText || `Request failed with status ${response.status}`;
    let issues: ValidationIssue[] = [];
    try {
      const body = await response.clone().json() as { detail?: unknown };
      if (typeof body.detail === 'string') {
        message = body.detail;
      } else if (Array.isArray(body.detail)) {
        issues = body.detail.map((issue) => {
          const item = issue as { loc?: unknown; msg?: unknown; type?: unknown };
          return {
            location: Array.isArray(item.loc) ? item.loc as Array<string | number> : [],
            message: typeof item.msg === 'string' ? item.msg : 'Invalid value',
            type: typeof item.type === 'string' ? item.type : undefined,
          };
        });
        message = issues.map((issue) => issue.message).join('. ') || 'The request was invalid.';
      }
    } catch {
      const text = await response.text().catch(() => '');
      if (text.trim()) message = text;
    }
    return new ApiError(message, response.status, issues);
  }
}
