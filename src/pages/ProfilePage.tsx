import React, { useState } from 'react';
import { LogOut, Moon, Palette, Shield, Sun, Monitor } from 'lucide-react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { ThemeMode, useTheme } from '../context/ThemeContext';
import { AlertBox, Card, Surface } from '../components/UI';
import { NavSection } from '../components/Layout';

export const ProfilePage: React.FC<{ onNavigate: (s: NavSection) => void }> = ({ onNavigate }) => {
  const { user, logout, refreshUser } = useAuth();
  const { theme, resolvedTheme, setTheme } = useTheme();

  const [fullName, setFullName] = useState(user?.full_name || '');
  const [bio, setBio] = useState(user?.bio || '');
  const [notifications, setNotifications] = useState(Boolean(user?.notifications_enabled ?? 1));
  const [profilePublic, setProfilePublic] = useState(Boolean(user?.profile_public ?? 1));
  const [shareCommunity, setShareCommunity] = useState(Boolean(user?.share_photos_community ?? 1));
  const [savedMsg, setSavedMsg] = useState('');

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    await api.put('/api/profile', { full_name: fullName, bio });
    await refreshUser();
    setSavedMsg('Profile updated.');
  };

  const handleThemeSelect = async (mode: ThemeMode) => {
    setTheme(mode);
    try {
      await api.put('/api/settings', { theme: mode });
      setSavedMsg(`Appearance switched to ${mode} mode.`);
    } catch {
      // local preference already applied immediately
    }
  };

  const handlePrivacySave = async () => {
    await api.put('/api/settings', {
      theme,
      notifications_enabled: notifications,
      profile_public: profilePublic,
      share_photos_community: shareCommunity,
    });
    await refreshUser();
    setSavedMsg('Notification & privacy preferences saved.');
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Profile & Settings</h1>
          <p className="page-subtitle">Manage your botanical account, appearance theme, notifications, and privacy.</p>
        </div>
        <button type="button" className="btn btn-danger" onClick={logout}>
          <LogOut size={16} /> Logout
        </button>
      </div>

      {savedMsg && (
        <div style={{ marginBottom: 16 }}>
          <AlertBox variant="success">{savedMsg}</AlertBox>
        </div>
      )}

      <div className="grid-2" style={{ alignItems: 'start' }}>
        <Card>
          <h2 style={{ margin: '0 0 12px', fontSize: '1.1rem' }}>Account Profile</h2>
          <form onSubmit={handleSaveProfile} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <Surface>
              <div style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>Username & Email</div>
              <div style={{ fontWeight: 600 }}>@{user?.username} • {user?.email}</div>
            </Surface>
            <div>
              <label style={{ fontSize: '0.84rem', color: 'var(--text-secondary)' }}>Full Name</label>
              <input className="field-input" value={fullName} onChange={(e) => setFullName(e.target.value)} />
            </div>
            <div>
              <label style={{ fontSize: '0.84rem', color: 'var(--text-secondary)' }}>Bio</label>
              <textarea className="field-textarea" rows={3} value={bio} onChange={(e) => setBio(e.target.value)} />
            </div>
            <button type="submit" className="btn btn-primary">Save Account Profile</button>
          </form>

          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 16 }}>
            <button type="button" className="pill-tab" onClick={() => onNavigate('my-plants')}>Saved Plants</button>
            <button type="button" className="pill-tab" onClick={() => onNavigate('plant-care')}>Plant Journal</button>
          </div>
        </Card>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <Card>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 10 }}>
              <Palette size={18} color="var(--accent-secondary)" />
              <h2 style={{ margin: 0, fontSize: '1.1rem' }}>Settings → Appearance</h2>
            </div>
            <p style={{ margin: '0 0 14px', fontSize: '0.86rem', color: 'var(--text-muted)' }}>
              Active resolved theme: <strong>{resolvedTheme}</strong>. Changes apply instantly across every screen.
            </p>

            <div className="pill-tabs">
              <button
                type="button"
                className={`pill-tab ${theme === 'light' ? 'active' : ''}`}
                onClick={() => handleThemeSelect('light')}
              >
                <Sun size={14} style={{ marginRight: 6, verticalAlign: 'middle' }} /> Light
              </button>
              <button
                type="button"
                className={`pill-tab ${theme === 'dark' ? 'active' : ''}`}
                onClick={() => handleThemeSelect('dark')}
              >
                <Moon size={14} style={{ marginRight: 6, verticalAlign: 'middle' }} /> Dark
              </button>
              <button
                type="button"
                className={`pill-tab ${theme === 'system' ? 'active' : ''}`}
                onClick={() => handleThemeSelect('system')}
              >
                <Monitor size={14} style={{ marginRight: 6, verticalAlign: 'middle' }} /> System Default
              </button>
            </div>
          </Card>

          <Card>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 12 }}>
              <Shield size={18} color="var(--accent-secondary)" />
              <h2 style={{ margin: 0, fontSize: '1.1rem' }}>Notifications & Privacy</h2>
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              <label style={{ display: 'flex', gap: 10, alignItems: 'center', fontSize: '0.9rem' }}>
                <input type="checkbox" checked={notifications} onChange={(e) => setNotifications(e.target.checked)} />
                Enable care reminder notifications
              </label>
              <label style={{ display: 'flex', gap: 10, alignItems: 'center', fontSize: '0.9rem' }}>
                <input type="checkbox" checked={profilePublic} onChange={(e) => setProfilePublic(e.target.checked)} />
                Allow community members to view my public profile
              </label>
              <label style={{ display: 'flex', gap: 10, alignItems: 'center', fontSize: '0.9rem' }}>
                <input type="checkbox" checked={shareCommunity} onChange={(e) => setShareCommunity(e.target.checked)} />
                Allow sharing verified plant photos in community posts
              </label>
              <button type="button" className="btn btn-outline" onClick={handlePrivacySave} style={{ marginTop: 6 }}>
                Save Privacy & Notification Settings
              </button>
            </div>
          </Card>

          <Card>
            <h2 style={{ margin: '0 0 10px', fontSize: '1.1rem' }}>Help & Support</h2>
            <details><summary>Why was my photo rejected?</summary><p>Use a sharp, well-lit photo of a real, living plant. Artificial, printed and on-screen plants are rejected.</p></details>
            <details><summary>Why is USDA verification unavailable?</summary><p>USDA PLANTS mainly covers the United States and its territories, so many plants from India and elsewhere may have no record.</p></details>
            <details><summary>How do I get reminder notifications?</summary><p>Allow browser notifications in Plant Care and keep the app open.</p></details>
            <details><summary>How do I ask a person for help?</summary><p>Send an expert request from AI Botanist. Replies come only from registered experts.</p></details>
          </Card>
        </div>
      </div>
    </div>
  );
};
