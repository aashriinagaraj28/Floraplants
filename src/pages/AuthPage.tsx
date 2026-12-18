import React, { useState } from 'react';
import { Leaf, Lock, Mail, User } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { AlertBox, Card } from '../components/UI';

export const AuthPage: React.FC = () => {
  const { login, register } = useAuth();
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [identifier, setIdentifier] = useState('');
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [fullName, setFullName] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      if (mode === 'login') {
        await login(identifier, password);
      } else {
        await register(username, email, password, fullName);
      }
    } catch (err: any) {
      setError(err.message || 'Authentication failed.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 20 }}>
      <Card style={{ maxWidth: 440, width: '100%', padding: 28 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 20 }}>
          <div className="circular-icon">
            <Leaf size={22} />
          </div>
          <div>
            <h1 style={{ margin: 0, fontSize: '1.35rem' }}>Flora</h1>
            <div style={{ color: 'var(--text-muted)', fontSize: '0.85rem' }}>
              Verified Botanical Identification & Smart Care
            </div>
          </div>
        </div>

        <div className="pill-tabs" style={{ marginBottom: 20 }}>
          <button
            type="button"
            className={`pill-tab ${mode === 'login' ? 'active' : ''}`}
            onClick={() => {
              setMode('login');
              setError('');
            }}
          >
            Sign In
          </button>
          <button
            type="button"
            className={`pill-tab ${mode === 'register' ? 'active' : ''}`}
            onClick={() => {
              setMode('register');
              setError('');
            }}
          >
            Create Account
          </button>
        </div>

        {error && (
          <div style={{ marginBottom: 14 }}>
            <AlertBox variant="danger">{error}</AlertBox>
          </div>
        )}

        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          {mode === 'login' ? (
            <div>
              <label style={{ display: 'block', fontSize: '0.84rem', marginBottom: 6, color: 'var(--text-secondary)' }}>
                Email or Username
              </label>
              <div style={{ position: 'relative' }}>
                <input
                  className="field-input"
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  placeholder="botanist@example.com"
                  required
                />
              </div>
            </div>
          ) : (
            <>
              <div>
                <label style={{ display: 'block', fontSize: '0.84rem', marginBottom: 6, color: 'var(--text-secondary)' }}>
                  Username
                </label>
                <input
                  className="field-input"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder="plant_keeper"
                  required
                />
              </div>
              <div>
                <label style={{ display: 'block', fontSize: '0.84rem', marginBottom: 6, color: 'var(--text-secondary)' }}>
                  Full Name
                </label>
                <input
                  className="field-input"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Optional display name"
                />
              </div>
              <div>
                <label style={{ display: 'block', fontSize: '0.84rem', marginBottom: 6, color: 'var(--text-secondary)' }}>
                  Email Address
                </label>
                <input
                  type="email"
                  className="field-input"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  required
                />
              </div>
            </>
          )}

          <div>
            <label style={{ display: 'block', fontSize: '0.84rem', marginBottom: 6, color: 'var(--text-secondary)' }}>
              Password {mode === 'register' && '(minimum 8 characters)'}
            </label>
            <input
              type="password"
              className="field-input"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              required
              minLength={mode === 'register' ? 8 : 1}
            />
          </div>

          <button type="submit" className="btn btn-primary" disabled={submitting} style={{ marginTop: 6 }}>
            {mode === 'login' ? <Lock size={16} /> : <User size={16} />}
            {submitting ? 'Please wait...' : mode === 'login' ? 'Sign In' : 'Create Account'}
          </button>
        </form>

        <div style={{ marginTop: 18, fontSize: '0.8rem', color: 'var(--text-muted)', display: 'flex', gap: 6, alignItems: 'center' }}>
          <Mail size={14} />
          <span>New accounts start with a clean botanical workspace—no fake sample plants.</span>
        </div>
      </Card>
    </div>
  );
};
