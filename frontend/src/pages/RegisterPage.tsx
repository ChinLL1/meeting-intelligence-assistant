import { ArrowRight, Sparkles } from 'lucide-react';
import { type FormEvent, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../auth/AuthProvider';

export function RegisterPage() {
  const { register, isMockMode } = useAuth();
  const navigate = useNavigate();
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!name.trim() || !email.trim() || !password) {
      setError('Complete all fields to create your account.');
      return;
    }
    if (password.length < 8) {
      setError('Password must be at least 8 characters.');
      return;
    }
    setError(null);
    setIsSubmitting(true);
    try {
      await register({ name: name.trim(), email: email.trim(), password });
      navigate('/meetings', { replace: true });
    } catch (registerError) {
      setError(registerError instanceof Error ? registerError.message : 'Account creation failed.');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <main className="auth-page">
      <section className="auth-card">
        <div className="auth-brand"><span><Sparkles size={23} /></span><strong>Meetwise</strong></div>
        <p className="eyebrow">Meeting Intelligence Assistant</p>
        <h1>Create your account</h1>
        <p className="auth-card__intro">Start turning meeting transcripts into clear, searchable outcomes.</p>
        {isMockMode ? <p className="auth-mode-note">Mock mode · registration stays in this browser session</p> : null}
        <form onSubmit={submit} className="auth-form">
          <label htmlFor="register-name">Name</label>
          <input id="register-name" autoComplete="name" maxLength={100} onChange={(event) => setName(event.target.value)} value={name} />
          <label htmlFor="register-email">Email address</label>
          <input id="register-email" autoComplete="email" maxLength={254} onChange={(event) => setEmail(event.target.value)} type="email" value={email} />
          <label htmlFor="register-password">Password</label>
          <input id="register-password" autoComplete="new-password" maxLength={128} minLength={8} onChange={(event) => setPassword(event.target.value)} type="password" value={password} />
          <small>Use at least 8 characters.</small>
          {error ? <p className="form-alert auth-alert" role="alert">{error}</p> : null}
          <button className="button button--primary button--full" disabled={isSubmitting} type="submit">
            {isSubmitting ? 'Creating account…' : 'Create account'} <ArrowRight size={17} />
          </button>
        </form>
        <p className="auth-switch">Already have an account? <Link to="/login">Sign in</Link></p>
      </section>
    </main>
  );
}
