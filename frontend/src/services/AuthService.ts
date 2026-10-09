import type { AuthResponse, LoginInput, RegisterInput, User } from '../domain/auth';

export interface AuthService {
  register(input: RegisterInput, signal?: AbortSignal): Promise<AuthResponse>;
  login(input: LoginInput, signal?: AbortSignal): Promise<AuthResponse>;
  refresh(signal?: AbortSignal): Promise<AuthResponse>;
  logout(signal?: AbortSignal): Promise<void>;
  getCurrentUser(signal?: AbortSignal): Promise<User>;
}
