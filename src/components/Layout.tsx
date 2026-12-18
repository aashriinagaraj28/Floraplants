import React, { useEffect, useState } from 'react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import {
  Bell,
  MessageCircle,
  Search,
  Droplet,
  Camera,
  Home,
  Leaf,
  Sprout,
  User,
  Users,
} from 'lucide-react';

export type NavSection =
  | 'home'
  | 'scanner'
  | 'my-plants'
  | 'plant-care'
  | 'community'
  | 'ai-botanist'
  | 'profile';

interface LayoutProps {
  active: NavSection;
  onNavigate: (section: NavSection) => void;
  children: React.ReactNode;
}

const NAV_ITEMS: { id: NavSection; label: string; icon: React.ReactNode }[] = [
  { id: 'home', label: 'Home', icon: <Home size={19} /> },
  { id: 'scanner', label: 'Plant Scanner', icon: <Camera size={19} /> },
  { id: 'my-plants', label: 'My Plants', icon: <Sprout size={19} /> },
  { id: 'plant-care', label: 'Plant Care', icon: <Droplet size={19} /> },
  { id: 'community', label: 'Community', icon: <Users size={19} /> },
  { id: 'ai-botanist', label: 'AI Botanist', icon: <MessageCircle size={19} /> },
  { id: 'profile', label: 'Profile', icon: <User size={19} /> },
];

const MOBILE: NavSection[] = ['home', 'scanner', 'my-plants', 'community', 'profile'];

export const Layout: React.FC<LayoutProps> = ({ active, onNavigate, children }) => {
  const { user } = useAuth();
  const [query, setQuery] = useState('');
  const [plants, setPlants] = useState<any[]>([]);
  const [pending, setPending] = useState(0);

  useEffect(() => {
    api.get<any>('/api/dashboard').then((d) => {
      setPlants(d.all_plants || []);
      setPending(d.stats.pending_reminders);
    }).catch(() => {});
  }, [active]);

  const q = query.trim().toLowerCase();
  const matches = q
    ? plants.filter((p) => `${p.nickname} ${p.common_name} ${p.scientific_name}`.toLowerCase().includes(q)).slice(0, 6)
    : [];
  const go = (s: NavSection) => { setQuery(''); onNavigate(s); };

  return (
    <div className="app-shell">
      <aside className="desktop-sidebar" aria-label="Main navigation">
        <div className="gg-brand"><Leaf size={44} /><strong>Flora</strong></div>
        <nav style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          {NAV_ITEMS.map((item) => (
            <button key={item.id} type="button" className={`nav-item ${active === item.id ? 'active' : ''}`} onClick={() => go(item.id)}>
              {item.icon}<span>{item.label}</span>
            </button>
          ))}
        </nav>
        <div className="gg-plant" />
        <button type="button" className="gg-promo" onClick={() => go('plant-care')}>Grow Green<br />Live Better →</button>
      </aside>

      <main className="main-content">
        <div className="gg-top">
          <div className="gg-search">
            <Search size={20} />
            <input aria-label="Search plants" placeholder="Search plants..." value={query} onChange={(e) => setQuery(e.target.value)} />
            {q && (
              <div className="gg-results">
                {matches.length === 0 && <div>No saved plants match.</div>}
                {matches.map((p) => (
                  <button type="button" key={p.id} onClick={() => go('my-plants')}>
                    {p.nickname || p.common_name} <em>{p.scientific_name}</em>
                  </button>
                ))}
              </div>
            )}
          </div>
          <button type="button" className="gg-bell" aria-label={`${pending} pending tasks`} onClick={() => go('plant-care')}>
            <Bell size={24} />{pending > 0 && <i />}
          </button>
          <button type="button" className="gg-avatar" aria-label="Profile" onClick={() => go('profile')}>
            {(user?.full_name || user?.username || '?')[0].toUpperCase()}
          </button>
        </div>
        {children}
      </main>

      <nav className="mobile-bottom-nav" aria-label="Mobile navigation">
        {NAV_ITEMS.filter((i) => MOBILE.includes(i.id)).map((item) => (
          <button key={item.id} type="button" className={`mobile-nav-btn ${active === item.id ? 'active' : ''}`} onClick={() => go(item.id)}>
            {item.icon}<span>{item.label.replace('Plant ', '')}</span>
          </button>
        ))}
      </nav>
    </div>
  );
};
