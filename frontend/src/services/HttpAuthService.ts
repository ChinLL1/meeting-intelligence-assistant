import type { AuthResponse, LoginInput, RegisterInput, User } from '../domain/auth';
import type { AuthService } from './AuthService';
import { ApiClient } from './ApiClient';

export class HttpAuthService implements AuthService {
  constructor(private readonly client: ApiClient) {}

  async register(input: RegisterInput, signal?: AbortSignal): Promise<AuthResponse> {
    const session = await this.client.request<AuthResponse>('/api/auth/register', {
      method: 'POST',
      credentials: 'include',
      authenticated: false,
      retryAfterRefresh: false,
      body: JSON.stringify(input),
      signal,
    });
    this.client.setAccessToken(session.accessToken);
    return session;
  }

  async login(input: LoginInput, signal?: AbortSignal): Promise<AuthResponse> {
    const session = await this.client.request<AuthResponse>('/api/auth/login', {
      method: 'POST',
      credentials: 'include',
      authenticated: false,
      retryAfterRefresh: false,
      body: JSON.stringify(input),
      signal,
    });
    this.client.setAccessToken(session.accessToken);
    return session;
  }

  refresh(signal?: AbortSignal): Promise<AuthResponse> {
    return this.client.refresh(signal);
  }

  async logout(signal?: AbortSignal): Promise<void> {
    try {
      await this.client.request<void>('/api/auth/logout', {
        method: 'POST',
        credentials: 'include',
        authenticated: false,
        retryAfterRefresh: false,
        signal,
      });
    } finally {
      this.client.clearAuthentication();
    }
  }

  getCurrentUser(signal?: AbortSignal): Promise<User> {
    return this.client.request<User>('/api/auth/me', { signal });
  }
}
