import { useState } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import { ShieldCheck, ArrowLeft, User, Shield } from 'lucide-react';
import { useAuth, homeOf } from '../context/Auth';
import { api } from '../api/client';
import { isMockMode } from '../utils/mockSync';
import { Logo } from '../components/Logo';

export default function Login() {
  const { user, login } = useAuth();
  const nav = useNavigate();
  const [admin, setAdmin] = useState(false);
  const [e, setE] = useState('');
  const [p, setP] = useState('');
  const [reg, setReg] = useState(false);
  const [name, setName] = useState('');
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);
  const demoMode = isMockMode();

  if (user) return <Navigate to={homeOf(user.role)} />;

  const go = async () => {
    setErr('');
    setBusy(true);
    try {
      if (reg && !admin) await api.register({ email: e, password: p, full_name: name, role: 'Citizen' });
      const u = await login(e, p, admin ? 'Admin' : 'Citizen');
      nav(homeOf(u.role));
    } catch (x: any) {
      setErr(
        x?.message === 'role'
          ? admin
            ? 'This account is not an administrator account.'
            : 'Administrators must use "Login as admin".'
          : reg
            ? 'Could not register. Try a different email.'
            : 'Sign-in failed. Check your email and password.'
      );
    }
    setBusy(false);
  };

  const quickEnter = async (targetRole: 'Citizen' | 'Admin') => {
    setErr('');
    setBusy(true);
    try {
      const email = targetRole === 'Admin' ? 'admin@urbanpulse.local' : 'citizen@urbanpulse.local';
      const u = await login(email, 'demo', targetRole);
      nav(homeOf(u.role));
    } catch {
      setErr('Quick demo sign-in failed.');
    }
    setBusy(false);
  };

  const sw = (a: boolean) => {
    setAdmin(a);
    setReg(false);
    setErr('');
  };

  return (
    <div className="min-h-screen grid place-items-center bg-gradient-to-br from-navy via-navy to-brand-dark p-4">
      <div className="card w-full max-w-sm p-6 space-y-3 anim-pop">
        <div className="flex items-center gap-3">
          <Logo size={44} />
          <div>
            <p className="font-bold text-lg leading-tight">UrbanPulse AI</p>
            <p className="text-xs text-slate-500">
              {admin ? 'Administrator sign-in' : reg ? 'Create your account' : 'Sign in to report and track issues'}
            </p>
          </div>
        </div>
        <div key={String(admin) + reg} className="space-y-3 anim-fade">
          {reg && !admin && (
            <input
              className="inp"
              aria-label="Full name"
              placeholder="Full name"
              value={name}
              onChange={(x) => setName(x.target.value)}
            />
          )}
          <input
            className="inp"
            aria-label="Email"
            placeholder={admin ? 'admin@urbanpulse.local' : 'Email'}
            value={e}
            onChange={(x) => setE(x.target.value)}
          />
          <input
            className="inp"
            type="password"
            aria-label="Password"
            placeholder="Password"
            value={p}
            onChange={(x) => setP(x.target.value)}
            onKeyDown={(x) => x.key === 'Enter' && go()}
          />
        </div>
        {err && (
          <p role="alert" className="text-sm text-red-600 anim-fade">
            {err}
          </p>
        )}
        <button className="btn-p w-full" disabled={busy} onClick={go}>
          {busy ? 'Please wait…' : admin ? 'Sign in as admin' : reg ? 'Register' : 'Sign in'}
        </button>
        {!admin && (
          <button
            className="text-sm text-brand w-full"
            onClick={() => {
              setReg(!reg);
              setErr('');
            }}
          >
            {reg ? 'Have an account? Sign in' : 'New user? Register'}
          </button>
        )}
        <div className="border-t pt-3">
          {admin ? (
            <button className="btn-s w-full" onClick={() => sw(false)}>
              <ArrowLeft size={14} />
              Back to citizen login
            </button>
          ) : (
            <button className="btn-s w-full" onClick={() => sw(true)}>
              <ShieldCheck size={15} />
              Login as admin
            </button>
          )}
        </div>
        {demoMode && (
          <div className="border-t pt-3 space-y-2">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 text-center">
              Quick Portal Access (Shared Browser Sync)
            </p>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => quickEnter('Citizen')}
                className="btn-s !py-1.5 text-xs flex items-center justify-center gap-1.5"
              >
                <User size={13} /> Citizen Portal
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => quickEnter('Admin')}
                className="btn-s !py-1.5 text-xs flex items-center justify-center gap-1.5"
              >
                <Shield size={13} /> Admin Portal
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
