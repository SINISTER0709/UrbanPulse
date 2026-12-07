import { createContext, useContext, useState } from 'react';
import { api } from '../api/client';
import { getAuthItem, removeAuthItem, setAuthItem } from '../utils/mockSync';

const Ctx = createContext<any>(null);
export const useAuth = () => useContext(Ctx);
export const homeOf = (r: string) => (r === 'Admin' || r === 'Department' ? '/admin' : '/');

export function AuthProvider({ children }: any) {
  const [user, setUser] = useState<any>(() => {
    try {
      return JSON.parse(getAuthItem('up_user') || 'null');
    } catch {
      return null;
    }
  });

  const login = async (e: string, p: string, expect?: string) => {
    const u = await api.login(e, p);
    if (expect && u.role !== expect) {
      removeAuthItem('up_token');
      throw new Error('role');
    }
    setAuthItem('up_user', JSON.stringify(u));
    setUser(u);
    return u;
  };

  const switchPortal = async (targetRole: 'Citizen' | 'Admin') => {
    const email = targetRole === 'Admin' ? 'admin@urbanpulse.local' : 'citizen@urbanpulse.local';
    return login(email, 'demo', targetRole);
  };

  const logout = () => {
    removeAuthItem('up_token');
    removeAuthItem('up_user');
    setUser(null);
  };

  return <Ctx.Provider value={{ user, login, logout, switchPortal }}>{children}</Ctx.Provider>;
}
