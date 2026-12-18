import React, { useEffect, useState } from 'react';
import { Bell, BookOpen, Camera, CalendarDays, Leaf, MessageCircle, Star, Users } from 'lucide-react';
import { api } from '../services/api';
import { AlertBox, LoadingState } from '../components/UI';
import { NavSection } from '../components/Layout';

interface DashboardData {
  stats: {
    saved_plants: number;
    total_scans: number;
    pending_reminders: number;
    journal_entries: number;
    disease_diagnoses: number;
    community_members: number;
    healthy_percent: number | null;
  };
  upcoming_reminders: any[];
  recent_plants: any[];
  ai_status: {
    gemini_configured: boolean;
    plantnet_configured: boolean;
    any_configured: boolean;
  };
}

export const HomePage: React.FC<{ onNavigate: (s: NavSection) => void }> = ({ onNavigate }) => {
  const [slide, setSlide] = useState(0);
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    api
      .get<DashboardData>('/api/dashboard')
      .then(setData)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <LoadingState label="Loading your botanical dashboard..." />;

  const stats = data?.stats;
  const health = stats?.healthy_percent ?? null;
  const healthText = health === null ? '—' : `${health}%`;
  const slides = [
    ['Discover. Care. Grow.', 'Your smart companion for plant identification, care and a greener life.'],
    ['Check Plant Health.', 'Save a verified plant, then photograph its leaves to look for visible problems.'],
    ['Never Miss Care.', 'Set reminders for watering, fertilising, pruning and repotting.'],
  ];
  const cards: [React.ReactNode, React.ReactNode, string][] = [
    [<Leaf />, stats?.saved_plants ?? 0, 'My Plants'],
    [<CalendarDays />, stats?.pending_reminders ?? 0, 'Upcoming Tasks'],
    [<Users />, stats?.community_members ?? 0, 'Community Members'],
    [<Star />, healthText, 'No Issues Flagged'],
  ];
  const actions: [React.ReactNode, string, NavSection][] = [
    [<Camera />, 'Scan Plant', 'scanner'],
    [<BookOpen />, 'Care Guide', 'plant-care'],
    [<Bell />, 'Set Reminder', 'plant-care'],
    [<MessageCircle />, 'Ask AI', 'ai-botanist'],
  ];
  const endOfDay = new Date().setHours(23, 59, 59, 999);
  const today = (data?.upcoming_reminders ?? []).filter((r) => new Date(String(r.due_at).replace(' ', 'T')).getTime() <= endOfDay);
  const complete = async (id: number) => {
    try {
      await api.post(`/api/reminders/${id}/complete`);
      setData(await api.get<DashboardData>('/api/dashboard'));
    } catch (e: any) {
      setError(e.message);
    }
  };
  const header = (title: string, to: NavSection) => (
    <div className="gg-head"><h2>{title}</h2><button type="button" onClick={() => onNavigate(to)}>View All →</button></div>
  );

  return (
    <div>
      {error && <AlertBox variant="danger">{error}</AlertBox>}
      <section className="gg-hero">
        <h1>{slides[slide][0]}</h1>
        <p>{slides[slide][1]}</p>
        <button type="button" className="btn btn-primary" onClick={() => onNavigate('scanner')}><Camera size={18} /> Scan Plant</button>
        <div className="gg-dots">
          {slides.map((_, i) => <button type="button" key={i} aria-label={`Slide ${i + 1}`} className={i === slide ? 'on' : ''} onClick={() => setSlide(i)} />)}
        </div>
      </section>

      <div className="gg-stats">
        {cards.map(([icon, value, label]) => (
          <div className="gg-card gg-stat" key={label}><span className="gg-icon">{icon}</span><div><b>{value}</b><small>{label}</small></div></div>
        ))}
      </div>

      <div className="gg-grid">
        <div>
          <section className="gg-card">
            {header('Quick Actions', 'plant-care')}
            <div className="gg-actions">
              {actions.map(([icon, label, to]) => <button type="button" key={label} onClick={() => onNavigate(to)}>{icon}<span>{label}</span></button>)}
            </div>
          </section>
          <section className="gg-card">
            {header('Featured Plants', 'my-plants')}
            {!data?.recent_plants.length && <p>Your plant journal is empty. Scan your first real plant to get started.</p>}
            {data?.recent_plants.map((p) => (
              <button type="button" className="gg-row" key={p.saved_plant_id} onClick={() => onNavigate('my-plants')}>
                <img src={p.image_path} alt={p.common_name} />
                <span><b>{p.nickname || p.common_name}</b><em>{p.scientific_name}</em><small className="tag-pill">{p.usda_verified ? 'USDA Verified' : 'No USDA match'}</small></span>
              </button>
            ))}
          </section>
        </div>
        <div>
          <section className="gg-card gg-health">
            <h2>Plant Health</h2>
            <div className="gg-ring" style={{ background: `conic-gradient(var(--ring) ${health ?? 0}%, var(--accent-soft) 0)` }}>
              <div><Leaf /><b>{healthText}</b></div>
            </div>
            <p>{health === null ? 'No health checks yet.' : 'Share of checked plants with no issue flagged in the latest photo.'}</p>
          </section>
          <section className="gg-card">
            {header('Today’s Tasks', 'plant-care')}
            {!today.length && <p>No tasks due today.</p>}
            {today.map((r) => (
              <label className="gg-task" key={r.id}><input type="checkbox" onChange={() => complete(r.id)} /> {r.title}</label>
            ))}
          </section>
        </div>
      </div>
    </div>
  );
};
