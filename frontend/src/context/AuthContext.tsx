import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import api from '../api/client';

export interface AuthUser {
  id: number;
  username: string;
  role: string;
  is_active: boolean;
}

interface AuthContextValue {
  user: AuthUser | null;
  isAdmin: boolean;
  loading: boolean;
  refreshAuth: () => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue>({
  user: null,
  isAdmin: false,
  loading: false,
  refreshAuth: async () => {},
  logout: () => {},
});

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState<boolean>(
    () => Boolean(localStorage.getItem('firewall_auth_token'))
  );

  const refreshAuth = useCallback(async () => {
    const token = localStorage.getItem('firewall_auth_token');
    if (!token) {
      setUser(null);
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const res = await api.get<{ success: boolean; data: AuthUser }>('/auth/me');
      setUser(res.data.data);
      localStorage.setItem('firewall_user', res.data.data.username);
    } catch {
      localStorage.removeItem('firewall_auth_token');
      localStorage.removeItem('firewall_user');
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshAuth();
  }, [refreshAuth]);

  const logout = useCallback(() => {
    localStorage.removeItem('firewall_auth_token');
    localStorage.removeItem('firewall_user');
    setUser(null);
  }, []);

  const isAdmin = Boolean(user && user.is_active && user.role === 'admin');

  return (
    <AuthContext.Provider value={{ user, isAdmin, loading, refreshAuth, logout }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => useContext(AuthContext);
