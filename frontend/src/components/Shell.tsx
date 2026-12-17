import { useEffect, useState } from 'react';
import { NavLink, Outlet, useNavigate, useLocation } from 'react-router-dom';
import {
  LayoutDashboard,
  ListChecks,
  BarChart3,
  Map as MapIcon,
  Bell,
  ChevronDown,
  Search,
  FilePlus2,
  LogOut,
  PanelLeftClose,
  PanelLeftOpen,
  Menu,
  X,
  ArrowLeftRight,
  Coins,
} from 'lucide-react';
import { useAuth } from '../context/Auth';
import { api } from '../api/client';
import { isMockMode, subscribeStoreUpdated } from '../utils/mockSync';
import { Logo } from './Logo';

const ADMIN: any[] = [
  ['WORKSPACE', [['Overview', LayoutDashboard, '/admin']]],
  [
    'OPERATIONS',
    [
      ['Map', MapIcon, '/admin/map'],
      ['Reports', ListChecks, '/admin/queue'],
      ['Alerts', Bell, '/admin/alerts'],
    ],
  ],
  ['MANAGEMENT', [['Analytics', BarChart3, '/admin/analytics']]],
];
const CITIZEN: any[] = [
  [
    'MENU',
    [
      ['Report a problem', FilePlus2, '/'],
      ['Track complaint', Search, '/track'],
      ['Rewards', Coins, '/rewards'],
    ],
  ],
];

function Sidebar({ sections, subtitle }: any) {
  const { user, logout, switchPortal } = useAuth();
  const nav = useNavigate();
  const showPortalSwitch = isMockMode() && typeof switchPortal === 'function';
  const targetRole: 'Citizen' | 'Admin' = user.role === 'Citizen' ? 'Admin' : 'Citizen';
  const switchLabel = targetRole === 'Admin' ? 'Switch to Admin' : 'Switch to Citizen';
  const handleSwitchPortal = async () => {
    if (!switchPortal) return;
    await switchPortal(targetRole);
    setMenu(false);
    setMobileOpen(false);
    nav(targetRole === 'Admin' ? '/admin' : '/');
  };
  const [col, setCol] = useState(() => {
    try {
      return typeof localStorage !== 'undefined' && typeof localStorage.getItem === 'function'
        ? localStorage.getItem('up_sb') === '1'
        : false;
    } catch {
      return false;
    }
  });
  const [menu, setMenu] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [coinPoints, setCoinPoints] = useState<number | null>(null);
  const { pathname } = useLocation();

  useEffect(() => {
    if (user?.role !== 'Citizen' || typeof (api as any)?.citizenCoins !== 'function') {
      setCoinPoints(null);
      return;
    }
    let active = true;
    const refreshCoins = () => {
      (api as any)
        .citizenCoins()
        .then((res: any) => {
          if (active && typeof res?.total_points === 'number') {
            setCoinPoints(res.total_points);
          }
        })
        .catch(() => {});
    };
    refreshCoins();
    const unsub = subscribeStoreUpdated(refreshCoins);
    return () => {
      active = false;
      unsub();
    };
  }, [user?.role, pathname]);

  const toggle = () => {
    try {
      if (typeof localStorage !== 'undefined' && typeof localStorage.setItem === 'function') {
        localStorage.setItem('up_sb', col ? '0' : '1');
      }
    } catch {}
    setCol(!col);
  };

  const ini = (user.full_name || 'U')
    .split(/[\s._-]+/)
    .map((x: string) => x[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();

  const lk = ({ isActive }: any) =>
    `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium whitespace-nowrap transition-colors ${
      isActive ? 'bg-brand-light text-brand' : 'text-slate-600 hover:bg-slate-100'
    }`;

  return (
    <aside
      className={`shrink-0 bg-white border-b md:border-r md:border-b-0 border-slate-200 sticky top-0 z-[1700] md:h-screen flex flex-col transition-all duration-300 ease-in-out ${
        col ? 'md:w-[4.5rem]' : 'md:w-60'
      }`}
    >
      {/* Mobile Top Header Bar (< md) */}
      <div className="flex md:hidden items-center justify-between px-3 h-14 gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <Logo size={32} />
          <div className="min-w-0 truncate">
            <p className="font-bold text-sm leading-tight truncate">UrbanPulse AI</p>
            <p className="text-[11px] text-slate-500 truncate">{subtitle}</p>
          </div>
        </div>
        <div className="flex items-center gap-1.5 shrink-0">
          {user?.role === 'Citizen' && coinPoints !== null && (
            <NavLink
              to="/rewards"
              className="inline-flex items-center gap-1 px-2 py-1 rounded-full text-xs font-bold bg-amber-100 text-amber-800 border border-amber-200"
              title="Citizen Coins balance"
            >
              <Coins size={12} />
              <span>{coinPoints} pts</span>
            </NavLink>
          )}
          <div className="relative">
            <button
              className="flex items-center gap-1.5 p-1 rounded-lg hover:bg-slate-100"
              aria-expanded={menu}
              aria-label="Account menu"
              onClick={() => {
                setMenu(!menu);
                setMobileOpen(false);
              }}
            >
              <span className="w-8 h-8 rounded-full bg-brand text-white grid place-items-center text-xs font-bold">
                {ini}
              </span>
              <ChevronDown size={14} className={`text-slate-500 transition-transform ${menu ? 'rotate-180' : ''}`} />
            </button>
            {menu && (
              <div className="absolute top-full right-0 mt-1 card px-3 py-2 z-[2100] anim-pop min-w-[10rem] space-y-1">
                <div className="border-b pb-1.5 mb-1">
                  <p className="text-xs font-bold truncate">{user.full_name}</p>
                  <p className="text-[11px] text-slate-500">{user.role === 'Admin' ? 'Administrator' : user.role}</p>
                </div>
                {showPortalSwitch && (
                  <button
                    type="button"
                    className="w-full text-left text-sm flex items-center gap-2 py-1.5 text-brand hover:bg-brand-light rounded px-1.5"
                    onClick={handleSwitchPortal}
                  >
                    <ArrowLeftRight size={14} /> {switchLabel}
                  </button>
                )}
                <button
                  className="w-full text-left text-sm flex items-center gap-2 py-1.5 text-red-600 hover:bg-red-50 rounded px-1.5"
                  onClick={() => {
                    logout();
                    nav('/login');
                  }}
                >
                  <LogOut size={14} /> Sign out
                </button>
              </div>
            )}
          </div>

          <button
            type="button"
            aria-label={mobileOpen ? 'Close navigation menu' : 'Open navigation menu'}
            aria-expanded={mobileOpen}
            onClick={() => {
              setMobileOpen(!mobileOpen);
              setMenu(false);
            }}
            className="p-2 rounded-lg text-slate-600 hover:bg-slate-100"
          >
            {mobileOpen ? <X size={20} /> : <Menu size={20} />}
          </button>
        </div>
      </div>

      {/* Mobile Expandable Drawer (< md) */}
      {mobileOpen && (
        <nav className="md:hidden border-t border-slate-100 bg-white px-3 py-2 space-y-2 shadow-lg max-h-[calc(100vh-3.5rem)] overflow-y-auto anim-fade">
          {sections.map(([h, items]: any) => (
            <div key={h} className="space-y-0.5">
              <p className="text-[11px] font-semibold tracking-wider text-slate-400 px-3 pt-1">{h}</p>
              {items.map(([l, I, to]: any) =>
                to ? (
                  <NavLink
                    key={l}
                    to={to}
                    end={to === '/' || to === '/admin'}
                    onClick={() => setMobileOpen(false)}
                    className={lk}
                  >
                    <I size={18} className="shrink-0" />
                    <span>{l}</span>
                    {to === '/rewards' && coinPoints !== null && (
                      <span className="ml-auto inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-bold bg-amber-100 text-amber-800 border border-amber-200">
                        {coinPoints} pts
                      </span>
                    )}
                  </NavLink>
                ) : null
              )}
            </div>
          ))}
        </nav>
      )}

      {/* Desktop Sidebar (>= md) */}
      <div className="hidden md:flex md:flex-col h-full p-3 gap-1 overflow-x-hidden">
        <div className="flex items-center gap-2.5 p-1 mb-1">
          <Logo size={36} />
          {!col && (
            <div className="anim-fade min-w-0 truncate">
              <p className="font-bold leading-tight">UrbanPulse AI</p>
              <p className="text-xs text-slate-500">{subtitle}</p>
            </div>
          )}
        </div>
        <button
          onClick={toggle}
          aria-label={col ? 'Expand sidebar' : 'Collapse sidebar'}
          title={col ? 'Expand sidebar' : 'Collapse sidebar'}
          className="flex items-center gap-3 px-3 py-2 rounded-lg text-slate-500 hover:bg-slate-100 text-sm"
        >
          {col ? (
            <PanelLeftOpen size={18} />
          ) : (
            <>
              <PanelLeftClose size={18} />
              Collapse
            </>
          )}
        </button>

        {sections.map(([h, items]: any) => (
          <div key={h} className="block">
            {col ? (
              <hr className="my-2" />
            ) : (
              <p className="text-[11px] font-semibold tracking-wider text-slate-400 px-3 pt-3 pb-1">{h}</p>
            )}
            {items.map(([l, I, to]: any) =>
              to ? (
                <NavLink key={l} to={to} end={to === '/' || to === '/admin'} title={col ? l : undefined} className={lk}>
                  <I size={18} className="shrink-0" />
                  <span className={col ? 'hidden' : ''}>{l}</span>
                  {!col && to === '/rewards' && coinPoints !== null && (
                    <span className="ml-auto inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-bold bg-amber-100 text-amber-800 border border-amber-200">
                      {coinPoints} pts
                    </span>
                  )}
                </NavLink>
              ) : null
            )}
          </div>
        ))}

        <div className="mt-auto relative border-t pt-2">
          {showPortalSwitch && !col && (
            <button
              type="button"
              onClick={handleSwitchPortal}
              className="w-full mb-1.5 btn-s !py-1.5 text-xs flex items-center justify-center gap-1.5 text-brand border-brand/30"
            >
              <ArrowLeftRight size={13} />
              <span>{switchLabel}</span>
            </button>
          )}
          <button
            className="flex items-center gap-2 p-2 w-full text-left rounded-lg hover:bg-slate-50"
            aria-expanded={menu}
            aria-label="Account menu"
            onClick={() => setMenu(!menu)}
          >
            <span className="w-9 h-9 rounded-full bg-brand text-white grid place-items-center text-sm font-bold shrink-0">
              {ini}
            </span>
            {!col && (
              <>
                <span className="flex-1 text-sm min-w-0">
                  <b className="block leading-tight truncate">{user.full_name}</b>
                  <span className="text-xs text-slate-500">
                    {user.role === 'Admin' ? 'Administrator' : user.role}
                  </span>
                </span>
                <ChevronDown
                  size={16}
                  className={`text-slate-500 transition-transform ${menu ? 'rotate-180' : ''}`}
                />
              </>
            )}
          </button>
          {menu && (
            <button
              className="absolute bottom-full left-0 mb-1 card px-4 py-2 text-sm flex items-center gap-2 z-50 anim-pop whitespace-nowrap"
              onClick={() => {
                logout();
                nav('/login');
              }}
            >
              <LogOut size={14} />
              Sign out
            </button>
          )}
        </div>
      </div>
    </aside>
  );
}

function Shell({ sections, subtitle, full, narrow }: any) {
  const { pathname } = useLocation();
  const k = /^\/admin\/(map|incidents)/.test(pathname) ? 'map' : pathname;
  return (
    <div className="md:flex min-h-screen bg-slate-50">
      <Sidebar sections={sections} subtitle={subtitle} />
      <main
        className={
          full
            ? 'flex-1 min-w-0 h-[calc(100vh-3.5rem)] md:h-screen'
            : 'flex-1 min-w-0 p-3 sm:p-4 md:p-6 transition-all duration-300 ease-in-out'
        }
      >
        <div
          key={k}
          className={`w-full transition-all duration-300 ease-in-out ${full ? 'h-full' : ''} ${
            narrow ? 'max-w-3xl mx-auto' : 'max-w-7xl mx-auto'
          }`}
        >
          <Outlet />
        </div>
      </main>
    </div>
  );
}

export function AdminShell() {
  const { pathname } = useLocation();
  return <Shell sections={ADMIN} subtitle="City Dashboard" full={/^\/admin\/(map|incidents)/.test(pathname)} />;
}

export const CitizenShell = () => <Shell sections={CITIZEN} subtitle="Citizen Portal" narrow />;
