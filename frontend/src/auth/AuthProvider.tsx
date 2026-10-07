import {
  createContext,
  type PropsWithChildren,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from 'react';
import type { LoginInput, RegisterInput, User } from '../domain/auth';
import type { AuthService } from '../services/AuthService';
import { apiClient, authService } from '../services/runtime';
import { isMockMode } from '../config/environment';

type AuthStatus = 'loading' | 'authenticated' | 'anonymous';

interface AuthContextValue {
  status: AuthStatus;
  user: User | null;
  isMockMode: boolean;
  login(input: LoginInput): Promise<void>;
  register(input: RegisterInput): Promise<void>;
  logout(): Promise<void>;
}

const mockUser: User = { id: 'mock-user', email: 'group5@ntu.edu.sg', name: 'Group 5' };
const AuthContext = createContext<AuthContextValue | null>(null);

interface AuthProviderProps extends PropsWithChildren {
  service?: AuthService;
}

export function AuthProvider({ children, service = authService }: AuthProviderProps) {
  const [status, setStatus] = useState<AuthStatus>(isMockMode ? 'authenticated' : 'loading');
  const [user, setUser] = useState<User | null>(isMockMode ? mockUser : null);

  const clearSession = useCallback(() => {
    setUser(null);
    setStatus('anonymous');
  }, []);

  useEffect(() => {
    if (isMockMode) return;
    let active = true;
    const unsubscribeLost = apiClient.onAuthLost(clearSession);
    const unsubscribeSession = apiClient.onSession((session) => {
      setUser(session.user);
      setStatus('authenticated');
    });

    service.refresh()
      .then((session) => {
        if (!active) return;
        setUser(session.user);
        setStatus('authenticated');
      })
      .catch((error) => {
        if (active && !(error instanceof DOMException && error.name === 'AbortError')) clearSession();
      });

    return () => {
      active = false;
      unsubscribeLost();
      unsubscribeSession();
    };
  }, [clearSession, service]);

  const value = useMemo<AuthContextValue>(() => ({
    status,
    user,
    isMockMode,
    login: async (input) => {
      if (isMockMode) {
        setUser({ ...mockUser, email: input.email.trim() || mockUser.email });
        setStatus('authenticated');
        return;
      }
      const session = await service.login(input);
      setUser(session.user);
      setStatus('authenticated');
    },
    register: async (input) => {
      if (isMockMode) {
        setUser({ ...mockUser, email: input.email.trim() || mockUser.email, name: input.name.trim() || mockUser.name });
        setStatus('authenticated');
        return;
      }
      const session = await service.register(input);
      setUser(session.user);
      setStatus('authenticated');
    },
    logout: async () => {
      if (!isMockMode) await service.logout();
      else clearSession();
    },
  }), [clearSession, service, status, user]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error('useAuth must be used inside AuthProvider.');
  return value;
}
