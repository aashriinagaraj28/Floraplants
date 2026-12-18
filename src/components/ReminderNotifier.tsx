import { useEffect } from 'react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';

/** Shows a browser notification once for each due reminder while the app is open. */
export function ReminderNotifier() {
  const { user } = useAuth();
  const enabled = Boolean(user?.notifications_enabled ?? 1);

  useEffect(() => {
    if (!user || !enabled || !('Notification' in window)) return;
    const shown = new Set<string>();
    const check = async () => {
      if (Notification.permission !== 'granted') return;
      try {
        const res = await api.get<{ reminders: any[] }>('/api/reminders');
        for (const r of res.reminders) {
          const key = `${r.id}:${r.due_at}`;
          const due = new Date(String(r.due_at).replace(' ', 'T')).getTime();
          if (r.status !== 'completed' && due <= Date.now() && !shown.has(key)) {
            shown.add(key);
            new Notification('Flora care reminder', { body: r.title });
          }
        }
      } catch {
        // retried on the next tick
      }
    };
    check();
    const timer = window.setInterval(check, 60000);
    return () => window.clearInterval(timer);
  }, [user, enabled]);

  return null;
}
