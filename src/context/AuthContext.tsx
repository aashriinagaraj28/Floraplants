import React, { createContext, useContext, useEffect, useState } from 'react';
import { api } from '../services/api';
import { ThemeMode, useTheme } from './ThemeContext';

export interface UserProfile {
  id: number;
  username: string;
  email: string;
  full_name: string;
  bio: string;
  role: string;
  expert_verified: number;
  expert_credentials: string;
  expert_specialization: string;
  theme: ThemeMode;
  notifications_enabled: number;
  reminder_email_enabled: number;
  profile_public: number;
  share_photos_community: number;
}

interface AuthContextValue {
  user: UserProfile | null;
  loading: boolean;
  login: (identifier: string, password: string) => Promise<void>;
  register: (username: string, email: string, password: string, fullName: string) => Promise<void>;
  logout: () => void;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue>({
  user: null,
  loading: true,
  login: async () => {},
  register: async () => {},
  logout: () => {},
  refreshUser: async () => {},
});

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const { setTheme } = useTheme();

  const refreshUser = async () => {
    const token = localStorage.getItem('floraguard_token');
    if (!token) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const res = await api.get<{ user: UserProfile }>('/api/auth/me');
      setUser(res.user);
      if (res.user.theme) setTheme(res.user.theme);
    } catch {
      localStorage.removeItem('floraguard_token');
      setUser(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    refreshUser();
  }, []);

  const login = async (identifier: string, password: string) => {
    const res = await api.post<{ token: string; user: UserProfile }>('/api/auth/login', {
      identifier,
      password,
    });
    localStorage.setItem('floraguard_token', res.token);
    setUser(res.user);
    if (res.user.theme) setTheme(res.user.theme);
  };

  const register = async (username: string, email: string, password: string, fullName: string) => {
    const res = await api.post<{ token: string; user: UserProfile }>('/api/auth/register', {
      username,
      email,
      password,
      full_name: fullName,
    });
    localStorage.setItem('floraguard_token', res.token);
    setUser(res.user);
    if (res.user.theme) setTheme(res.user.theme);
  };

  const logout = () => {
    localStorage.removeItem('floraguard_token');
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, loading, login, register, logout, refreshUser }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => useContext(AuthContext);
