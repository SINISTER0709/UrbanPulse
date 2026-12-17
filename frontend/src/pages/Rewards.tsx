import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Award,
  Building2,
  Clock,
  Coins,
  FileText,
  Info,
  RefreshCw,
  Sparkles,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import { subscribeStoreUpdated } from '../utils/mockSync';
import { fmt } from '../types/urbanpulse';

export interface CoinTransactionItem {
  id: string;
  report_id: string;
  incident_id: string;
  points: number;
  department_name: string;
  created_at: string;
}

export interface CitizenCoinsData {
  total_points: number;
  rupee_value: number;
  min_redeem_points: number;
  min_redeem_rupees: number;
  points_per_report: number;
  conversion_rate: string;
  can_redeem: boolean;
  transactions: CoinTransactionItem[];
}

const DEFAULT_COINS: CitizenCoinsData = {
  total_points: 0,
  rupee_value: 0,
  min_redeem_points: 100,
  min_redeem_rupees: 20,
  points_per_report: 20,
  conversion_rate: '5 points = ₹1',
  can_redeem: false,
  transactions: [],
};

function formatRupees(value: number): string {
  const num = Number(value || 0);
  return Number.isInteger(num) ? `₹${num}` : `₹${num.toFixed(2)}`;
}

export default function Rewards() {
  const [data, setData] = useState<CitizenCoinsData>(DEFAULT_COINS);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [redeemModalOpen, setRedeemModalOpen] = useState(false);

  const loadCoins = () => {
    setLoading(true);
    setError('');
    api
      .citizenCoins()
      .then((res) => {
        if (res && typeof res.total_points === 'number') {
          setData(res);
        }
      })
      .catch(() => {
        setError('Unable to load your coin balance right now. Please try refreshing.');
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadCoins();
    return subscribeStoreUpdated(loadCoins);
  }, []);

  const minPoints = data.min_redeem_points || 100;
  const remaining = Math.max(0, minPoints - data.total_points);
  const progressPct = Math.min(100, Math.round((data.total_points / minPoints) * 100));

  return (
    <div className="space-y-5">
      <div className="flex items-start justify-between gap-3 flex-wrap">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-slate-900">Citizen Coins & Rewards</h1>
          <p className="text-sm text-slate-500 mt-0.5">
            Earn points whenever an Admin verifies your complaint and assigns it to a municipal department.
          </p>
        </div>
        <button
          type="button"
          onClick={loadCoins}
          className="btn-s !py-1.5 !px-3 text-xs flex items-center gap-1.5"
          disabled={loading}
        >
          <RefreshCw size={13} className={loading ? 'animate-spin' : ''} />
          Refresh
        </button>
      </div>

      {error && (
        <div className="card p-3.5 border-amber-200 bg-amber-50 text-amber-800 text-sm flex items-center gap-2">
          <Info size={16} className="shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Balance & Value Summary Card */}
      <div className="card p-5 sm:p-6 bg-gradient-to-br from-white via-white to-amber-50/70 border-amber-200/80">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div className="flex items-center gap-4">
            <div className="w-14 h-14 rounded-2xl bg-amber-100 border border-amber-200 text-amber-600 grid place-items-center shrink-0">
              <Coins size={28} />
            </div>
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Available Coin Balance</p>
              <div className="flex items-baseline gap-3 mt-0.5 flex-wrap">
                <span className="text-3xl font-extrabold text-slate-900" data-testid="coin-balance">
                  {loading ? '...' : `${data.total_points} pts`}
                </span>
                <span
                  className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-sm font-bold bg-emerald-100 text-emerald-800 border border-emerald-200"
                  data-testid="rupee-value"
                >
                  {loading ? '...' : formatRupees(data.rupee_value)}
                </span>
              </div>
              <p className="text-xs text-slate-500 mt-1">
                Equivalent value calculated at <span className="font-semibold text-slate-700">{data.conversion_rate}</span>
              </p>
            </div>
          </div>

          <div className="flex flex-col sm:items-end gap-1.5">
            <button
              type="button"
              onClick={() => setRedeemModalOpen(true)}
              className="btn-p flex items-center justify-center gap-2"
            >
              <Sparkles size={16} />
              Redeem Coins
            </button>
            <span className="text-[11px] text-slate-500">
              Minimum required: {data.min_redeem_points} pts (₹{data.min_redeem_rupees})
            </span>
          </div>
        </div>

        {/* Threshold Progress Bar */}
        <div className="mt-5 pt-4 border-t border-slate-200/80 space-y-2">
          <div className="flex items-center justify-between text-xs font-medium">
            <span className="text-slate-700">Progress toward {minPoints}-point redemption threshold</span>
            <span className="font-bold text-slate-900">
              {data.total_points} / {minPoints} pts ({progressPct}%)
            </span>
          </div>
          <div className="w-full h-2.5 rounded-full bg-slate-200 overflow-hidden">
            <div
              className={`h-full rounded-full transition-all duration-300 ${
                data.can_redeem ? 'bg-emerald-500' : 'bg-amber-500'
              }`}
              style={{ width: `${progressPct}%` }}
            />
          </div>
          <p className="text-xs text-slate-600">
            {remaining > 0
              ? `${remaining} points remaining to unlock redemption (${minPoints} points / ₹${data.min_redeem_rupees}).`
              : `Threshold reached! You have unlocked the ${minPoints}-point (₹${data.min_redeem_rupees}) minimum requirement.`}
          </p>
        </div>
      </div>

      {/* Conversion Rule Card */}
      <div className="card p-4 sm:p-5 space-y-3">
        <div className="flex items-center gap-2">
          <Award size={18} className="text-brand shrink-0" />
          <h2 className="text-sm font-bold text-slate-900">How Citizen Coins Work</h2>
        </div>
        <div className="px-3.5 py-2.5 rounded-xl bg-brand-light/60 border border-brand/20 text-xs sm:text-sm font-semibold text-navy">
          1 assigned report = 20 points • 5 points = ₹1 • Minimum redemption: 100 points / ₹20
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 text-xs">
          <div className="p-3 rounded-xl bg-slate-50 border border-slate-200/80">
            <p className="text-slate-500 font-medium">Per Assigned Report</p>
            <p className="text-base font-bold text-slate-900 mt-0.5">+{data.points_per_report} points</p>
            <p className="text-slate-500 mt-0.5">Credited once upon department assignment</p>
          </div>
          <div className="p-3 rounded-xl bg-slate-50 border border-slate-200/80">
            <p className="text-slate-500 font-medium">Conversion Rate</p>
            <p className="text-base font-bold text-slate-900 mt-0.5">{data.conversion_rate}</p>
            <p className="text-slate-500 mt-0.5">20 points = ₹4 per assigned complaint</p>
          </div>
          <div className="p-3 rounded-xl bg-slate-50 border border-slate-200/80">
            <p className="text-slate-500 font-medium">Redemption Threshold</p>
            <p className="text-base font-bold text-slate-900 mt-0.5">
              {data.min_redeem_points} pts / ₹{data.min_redeem_rupees}
            </p>
            <p className="text-slate-500 mt-0.5">No duplicate credits on reassignments</p>
          </div>
        </div>
      </div>

      {/* Transaction History */}
      <div className="card p-4 sm:p-5 space-y-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <FileText size={18} className="text-slate-600 shrink-0" />
            <h2 className="text-sm font-bold text-slate-900">Coin Credit History</h2>
          </div>
          <span className="text-xs text-slate-500">{data.transactions.length} credits</span>
        </div>

        {loading ? (
          <p className="text-sm text-slate-500 py-4">Loading reward history…</p>
        ) : data.transactions.length === 0 ? (
          <div className="rounded-xl bg-slate-50 border border-slate-200/80 p-6 text-center space-y-1.5">
            <p className="text-sm font-semibold text-slate-700">No coins earned yet</p>
            <p className="text-xs text-slate-500 max-w-md mx-auto">
              Submitting a complaint starts at 0 points. You will automatically receive +20 points as soon as an Admin assigns your complaint to a department.
            </p>
            <div className="pt-2">
              <Link to="/" className="text-xs font-semibold text-brand hover:underline">
                Report a civic problem →
              </Link>
            </div>
          </div>
        ) : (
          <div className="divide-y divide-slate-100">
            {data.transactions.map((tx) => (
              <div
                key={tx.id}
                className="py-3 first:pt-1 last:pb-1 flex items-center justify-between gap-3 flex-wrap"
              >
                <div className="space-y-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <Link
                      to={`/track/${tx.report_id}`}
                      className="text-xs font-mono font-bold text-brand hover:underline"
                    >
                      {tx.report_id}
                    </Link>
                    <span className="inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 font-medium">
                      <Building2 size={12} className="shrink-0 text-slate-500" />
                      {tx.department_name}
                    </span>
                  </div>
                  <p className="text-[11px] text-slate-500 flex items-center gap-1.5">
                    <Clock size={11} className="shrink-0" />
                    <span>{fmt(tx.created_at)}</span>
                    <span>•</span>
                    <span>Incident: {tx.incident_id}</span>
                  </p>
                </div>
                <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-bold bg-amber-100 text-amber-800 border border-amber-200 shrink-0">
                  +{tx.points} pts
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Redeem Placeholder Modal */}
      {redeemModalOpen && (
        <div
          className="fixed inset-0 z-[2200] bg-slate-900/40 backdrop-blur-[1px] grid place-items-center p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="redeem-modal-title"
        >
          <div className="card max-w-sm w-full p-5 space-y-4 anim-pop">
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-2.5">
                <span className="w-9 h-9 rounded-xl bg-amber-100 text-amber-600 grid place-items-center shrink-0">
                  <Coins size={18} />
                </span>
                <div>
                  <h3 id="redeem-modal-title" className="text-base font-bold text-slate-900">
                    Redeem Citizen Coins
                  </h3>
                  <p className="text-xs text-slate-500">
                    Current balance: {data.total_points} pts ({formatRupees(data.rupee_value)})
                  </p>
                </div>
              </div>
              <button
                type="button"
                aria-label="Close modal"
                onClick={() => setRedeemModalOpen(false)}
                className="p-1 rounded-lg text-slate-400 hover:bg-slate-100 hover:text-slate-600"
              >
                <X size={16} />
              </button>
            </div>

            <div className="rounded-xl bg-slate-50 border border-slate-200 p-3.5 text-sm font-medium text-slate-800">
              This feature is yet to come.
            </div>

            <div className="flex justify-end">
              <button
                type="button"
                onClick={() => setRedeemModalOpen(false)}
                className="btn-p !py-2 !px-4 text-sm"
              >
                Got it
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
