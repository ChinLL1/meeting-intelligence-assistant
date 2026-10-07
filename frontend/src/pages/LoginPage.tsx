import { ArrowRight, Sparkles } from 'lucide-react';
import { type FormEvent, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../auth/AuthProvider';

export function LoginPage() {
  const { login, isMockMode } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!email.trim() || !password) {
      setError('Enter your email address and password.');
      return;
    }
    setError(null);
    setIsSubmitting(true);
    try {
      await login({ email: email.trim(), password });
      const destination = (location.state as { from?: string } | null)?.from ?? '/meetings';
      navigate(destination, { replace: true });
    } catch (loginError) {
      setError(loginError instanceof Error ? loginError.message : 'Sign in failed. Please try again.');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <main className="auth-page">
      <section className="auth-card">
        <div className="auth-brand"><span><Sparkles size={23} /></span><strong>Meetwise</strong></div>
        <p className="eyebrow">Meeting Intelligence Assistant</p>
        <h1>Welcome back</h1>
        <p className="auth-card__intro">Sign in to access your meeting transcripts and generated insights.</p>
        {isMockMode ? <p className="auth-mode-note">Mock mode · any non-empty credentials work</p> : null}
        <form onSubmit={submit} className="auth-form">
          <label htmlFor="login-email">Email address</label>
          <input id="login-email" autoComplete="email" onChange={(event) => setEmail(event.target.value)} type="email" value={email} />
          <label htmlFor="login-password">Password</label>
          <input id="login-password" autoComplete="current-password" onChange={(event) => setPassword(event.target.value)} type="password" value={password} />
          {error ? <p className="form-alert auth-alert" role="alert">{error}</p> : null}
          <button className="button button--primary button--full" disabled={isSubmitting} type="submit">
            {isSubmitting ? 'Signing in…' : 'Sign in'} <ArrowRight size={17} />
          </button>
        </form>
        <p className="auth-switch">New to Meetwise? <Link to="/register">Create an account</Link></p>
      </section>
    </main>
  );
}
