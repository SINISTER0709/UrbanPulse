import { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  Check,
  Clock,
  MapPin,
  ChevronRight,
  ChevronDown,
  AlertCircle,
  RefreshCw,
  Image,
  Video,
  FolderCheck,
  Search,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import { fallbackLocalMediaUrl, mediaUrl } from '../utils/media';
import { subscribeStoreUpdated } from '../utils/mockSync';
import { CatIcon, StatusPill } from '../components/ui';
import { CATEGORY_LABELS, fmt } from '../types/urbanpulse';

const STEPS = ['Received', 'Triaged & clustered', 'Department dispatched', 'Resolved'];
const IDX: Record<string, number> = {
  received_pending_ai: 0,
  processing: 0,
  open: 1,
  triaged: 1,
  duplicate_pending_review: 1,
  assigned: 2,
  in_progress: 2,
  resolved: 3,
  closed: 3,
};

function matchesKeywords(item: any, query: string): boolean {
  const trimmed = query.trim().toLowerCase();
  if (!trimmed) return true;
  const catLabel = CATEGORY_LABELS[item.category as keyof typeof CATEGORY_LABELS] || '';
  const haystack = `${item.id || ''} ${item.description || ''} ${item.address || ''} ${catLabel} ${item.category || ''} ${item.status || ''}`.toLowerCase();
  const tokens = trimmed.split(/\s+/).filter(Boolean);
  return tokens.every((tok) => haystack.includes(tok));
}

export default function Track() {
  const { id } = useParams();
  const nav = useNavigate();
  const [q, setQ] = useState(id || '');
  const [keywordFilter, setKeywordFilter] = useState('');
  const [r, setR] = useState<any>();
  const [myList, setMyList] = useState<any[]>([]);
  const [loadingList, setLoadingList] = useState(true);
  const [showHistory, setShowHistory] = useState(true);

  const fetchMyComplaints = (search?: string) => {
    setLoadingList(true);
    api
      .myComplaints(search)
      .then((items) => setMyList(items || []))
      .catch(() => setMyList([]))
      .finally(() => setLoadingList(false));
  };

  useEffect(() => {
    fetchMyComplaints();
  }, []);

  useEffect(() => {
    setR(undefined);
    if (id) {
      setQ(id);
      setKeywordFilter('');
      api
        .track(id)
        .then(setR)
        .catch(() => setR(null));
    }
  }, [id]);

  useEffect(() => {
    return subscribeStoreUpdated(() => {
      api
        .myComplaints()
        .then((items) => setMyList(items || []))
        .catch(() => {});
      if (id) {
        api
          .track(id)
          .then(setR)
          .catch(() => {});
      }
    });
  }, [id]);

  const handleSearch = () => {
    const trimmed = q.trim();
    if (!trimmed) {
      setKeywordFilter('');
      if (id) nav('/track');
      return;
    }

    // Check if query is a Report ID (explicit rpt_ prefix or exact match in loaded complaints)
    const exactItem = myList.find((item) => item.id?.toLowerCase() === trimmed.toLowerCase());
    if (exactItem || /^rpt_/i.test(trimmed)) {
      setKeywordFilter('');
      nav('/track/' + (exactItem?.id || trimmed));
      return;
    }

    // Keyword search across citizen's submitted complaints (do NOT navigate to broken /track/<word>)
    setKeywordFilter(trimmed);
    setR(undefined);
    if (id) nav('/track');
  };

  const clearSearch = () => {
    setQ('');
    setKeywordFilter('');
    setR(undefined);
    if (id) nav('/track');
  };

  const effectiveQuery = keywordFilter || (!id && q.trim() && !/^rpt_/i.test(q.trim()) ? q.trim() : '');
  const filteredList = effectiveQuery ? myList.filter((item) => matchesKeywords(item, effectiveQuery)) : myList;

  const isResolved = (item: any) =>
    ['resolved', 'closed'].includes((item.incident_status || item.status || '').toLowerCase());

  const activeComplaints = filteredList.filter((item) => !isResolved(item));
  const resolvedHistory = filteredList.filter((item) => isResolved(item));

  const effectiveStatus = r ? r.incident_status || r.status || 'open' : 'open';
  const i = IDX[effectiveStatus] ?? 0;

  const renderComplaintCard = (item: any, resolvedCard = false) => {
    const isSelected = r && (r.id === item.id || r.report_id === item.id);
    const cardStatus = item.incident_status || item.status;
    return (
      <div
        key={item.id}
        onClick={() => nav('/track/' + item.id)}
        className={`card p-4 cursor-pointer hover:border-brand/40 hover:shadow-sm transition flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
          isSelected
            ? 'ring-2 ring-brand border-transparent bg-brand-light/30'
            : resolvedCard
            ? 'bg-slate-50/70 border-slate-200'
            : ''
        }`}
      >
        <div className="flex items-start gap-3 min-w-0">
          <CatIcon c={item.category || 'other'} />
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="font-mono text-xs font-bold text-navy">{item.id}</span>
              <StatusPill v={cardStatus} />
            </div>
            <p className="text-sm font-medium text-slate-800 break-words sm:truncate mt-0.5">
              {item.description}
            </p>
            <div className="flex items-center gap-2 sm:gap-3 text-xs text-slate-400 mt-1 flex-wrap">
              <span>{CATEGORY_LABELS[item.category as keyof typeof CATEGORY_LABELS] || 'Civic Issue'}</span>
              <span>·</span>
              <span className="flex items-center gap-1">
                <Clock size={11} /> {fmt(item.created_at)}
              </span>
              {item.address && (
                <>
                  <span className="hidden sm:inline">·</span>
                  <span className="truncate max-w-full sm:max-w-xs flex items-center gap-1">
                    <MapPin size={11} className="shrink-0" /> {item.address}
                  </span>
                </>
              )}
            </div>
          </div>
        </div>
        <div className="shrink-0 flex items-center gap-1.5 self-end sm:self-center text-xs font-semibold text-brand">
          <span>{isSelected ? 'Viewing' : 'View progress'}</span>
          <ChevronRight size={14} />
        </div>
      </div>
    );
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold">Track complaints</h1>
        <span className="text-xs text-slate-500 bg-white border border-slate-200 px-3 py-1.5 rounded-lg shadow-sm">
          {activeComplaints.length} active · {resolvedHistory.length} resolved / closed
        </span>
      </div>

      {/* Search Bar (Supports BOTH Report ID and Descriptive Keywords) */}
      <div className="bg-white p-3 rounded-xl border border-slate-200 shadow-sm flex flex-col sm:flex-row gap-2">
        <div className="relative flex-1 min-w-0">
          <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            className="inp !pl-9 !pr-8"
            aria-label="Report ID or keywords"
            placeholder="Search by report ID (e.g. rpt_104) or keywords (e.g. flood, pothole)"
            value={q}
            onChange={(e) => {
              const val = e.target.value;
              setQ(val);
              if (!val.trim()) {
                setKeywordFilter('');
              }
            }}
            onKeyDown={(e) => e.key === 'Enter' && handleSearch()}
          />
          {q && (
            <button
              type="button"
              aria-label="Clear search"
              onClick={clearSearch}
              className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 p-0.5"
            >
              <X size={14} />
            </button>
          )}
        </div>
        <button type="button" className="btn-p w-full sm:w-auto" onClick={handleSearch}>
          Track / Search
        </button>
      </div>

      {r === null && (
        <div className="card p-4 text-center text-red-600 text-sm flex items-center justify-center gap-2">
          <AlertCircle size={16} /> No report found with ID "{id || q}".
        </div>
      )}

      {/* Progress Stepper Card */}
      {r && (
        <div className="card p-4 sm:p-5 space-y-4 border-2 border-brand/20 anim-fade">
          <div className="flex flex-wrap items-start justify-between gap-2 border-b pb-3">
            <div>
              <p className="font-mono font-bold text-navy text-lg">{r.id || r.report_id}</p>
              <p className="text-xs text-slate-500">Submitted on {fmt(r.created_at)}</p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs text-slate-500 bg-slate-100 px-2 py-0.5 rounded font-medium">
                {CATEGORY_LABELS[r.category as keyof typeof CATEGORY_LABELS] || 'Civic Issue'}
              </span>
              <StatusPill v={effectiveStatus} />
            </div>
          </div>
          {r.description && <p className="text-sm font-medium text-slate-800 break-words">{r.description}</p>}
          {r.address && (
            <p className="text-xs text-slate-500 flex items-start gap-1">
              <MapPin size={13} className="text-slate-400 shrink-0 mt-0.5" />
              <span className="break-words">{r.address}</span>
            </p>
          )}

          {/* Uploaded Video Section */}
          {r.videos && r.videos.length > 0 && (
            <div className="pt-2 border-t border-slate-100 space-y-2">
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider flex items-center gap-1">
                <Video size={13} /> Uploaded Video ({r.videos.length})
              </p>
              <div className="space-y-2">
                {r.videos.map((v: string, idx: number) => {
                  const resolved = mediaUrl(v);
                  return (
                    <div key={idx} className="rounded-lg overflow-hidden border border-slate-200 bg-black max-w-md">
                      <video
                        src={resolved}
                        controls
                        playsInline
                        preload="metadata"
                        aria-label={`Uploaded video ${idx + 1}`}
                        className="w-full max-h-60 object-contain"
                        onError={(e) => fallbackLocalMediaUrl(e.currentTarget, v)}
                      />
                      <div className="bg-slate-50 border-t border-slate-200 px-2.5 py-1.5 flex items-center justify-between text-xs text-slate-600">
                        <span>10s recorded video #{idx + 1}</span>
                        <a
                          href={resolved}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-brand font-semibold hover:underline"
                        >
                          Open video
                        </a>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* Uploaded Photos Section */}
          {r.photos && r.photos.length > 0 && (
            <div className="pt-2 border-t border-slate-100">
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-2 flex items-center gap-1">
                <Image size={13} /> Uploaded Photos ({r.photos.length})
              </p>
              <div className="flex flex-wrap gap-2">
                {r.photos.map((p: string, idx: number) => {
                  const resolved = mediaUrl(p);
                  return (
                    <a
                      key={idx}
                      href={resolved}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="block w-20 h-20 rounded-lg overflow-hidden border border-slate-200 bg-slate-50 hover:opacity-90 transition shadow-sm"
                    >
                      <img
                        src={resolved}
                        alt={`Photo ${idx + 1}`}
                        className="w-full h-full object-cover"
                        onError={(e) => fallbackLocalMediaUrl(e.currentTarget, p)}
                      />
                    </a>
                  );
                })}
              </div>
            </div>
          )}

          <div className="pt-2">
            <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-3">
              Resolution Progress
            </p>
            <ol className="grid grid-cols-2 md:grid-cols-4 gap-2.5 sm:gap-3">
              {STEPS.map((s, k) => (
                <li
                  key={s}
                  className={`p-3 rounded-lg border flex flex-col gap-1.5 transition ${
                    k <= i
                      ? 'bg-green-50 border-green-200 text-green-900'
                      : 'bg-slate-50 border-slate-200 text-slate-400'
                  }`}
                >
                  <div className="flex items-center gap-2">
                    <span
                      className={`w-6 h-6 rounded-full grid place-items-center text-xs font-bold shrink-0 ${
                        k <= i ? 'bg-green-600 text-white' : 'bg-slate-200 text-slate-500'
                      }`}
                    >
                      {k <= i ? <Check size={13} /> : k + 1}
                    </span>
                    <span className="text-xs font-bold">{k <= i ? 'Completed' : 'Pending'}</span>
                  </div>
                  <span className={`text-xs ${k <= i ? 'font-medium' : ''}`}>{s}</span>
                </li>
              ))}
            </ol>
          </div>
        </div>
      )}

      {/* Active Submitted Complaints Section */}
      <div className="space-y-3">
        <div className="flex items-center justify-between flex-wrap gap-2 pt-1">
          <h2 className="text-xs font-bold text-slate-500 uppercase tracking-wider">
            {effectiveQuery ? `Active Matches (${activeComplaints.length})` : 'Your Active Complaints'}
          </h2>
          <div className="flex items-center gap-2">
            {effectiveQuery && (
              <span className="text-xs bg-brand-light text-brand px-2.5 py-1 rounded-full font-medium flex items-center gap-1">
                Filter: "{effectiveQuery}"
                <button type="button" onClick={clearSearch} aria-label="Clear filter" className="hover:text-navy">
                  <X size={12} />
                </button>
              </span>
            )}
            <span className="text-xs text-slate-500">{activeComplaints.length} active</span>
            <button
              onClick={() => fetchMyComplaints()}
              className="p-1 rounded text-slate-400 hover:text-slate-600 transition"
              title="Refresh"
            >
              <RefreshCw size={13} className={loadingList ? 'animate-spin' : ''} />
            </button>
          </div>
        </div>

        {loadingList ? (
          <p className="text-sm text-slate-500 py-4">Loading your complaints…</p>
        ) : activeComplaints.length === 0 ? (
          <div className="card p-6 text-center text-slate-500 space-y-1">
            <p className="font-semibold text-sm">
              {effectiveQuery
                ? `No active complaints matching "${effectiveQuery}"`
                : 'No active complaints right now'}
            </p>
            <p className="text-xs">
              {effectiveQuery
                ? 'Check the Resolved History section below or try another keyword.'
                : 'Any active reports you submit will appear here.'}
            </p>
          </div>
        ) : (
          <div className="space-y-3 stagger">
            {activeComplaints.map((item) => renderComplaintCard(item, false))}
          </div>
        )}
      </div>

      {/* Separate Resolved History Section (matches Admin Reports layout) */}
      {!loadingList && (
        <div className="mt-8 pt-6 border-t border-slate-200 space-y-3">
          <div className="flex items-center justify-between bg-slate-100/80 px-4 py-2.5 rounded-xl border border-slate-200">
            <div className="flex items-center gap-2">
              <FolderCheck size={18} className="text-green-600 shrink-0" />
              <h2 className="text-xs font-bold text-slate-700 uppercase tracking-wider">
                Resolved History ({resolvedHistory.length})
              </h2>
            </div>
            {resolvedHistory.length > 0 && (
              <button
                type="button"
                onClick={() => setShowHistory(!showHistory)}
                className="text-xs font-semibold text-brand hover:underline flex items-center gap-1 cursor-pointer"
              >
                {showHistory ? 'Hide history' : 'Show history'}
                <ChevronDown
                  size={14}
                  className={`transition-transform duration-200 ${showHistory ? 'rotate-180' : ''}`}
                />
              </button>
            )}
          </div>

          {resolvedHistory.length === 0 ? (
            <div className="card p-5 text-center text-xs text-slate-400 bg-slate-50/50 border-dashed">
              {effectiveQuery
                ? `No resolved complaints matching "${effectiveQuery}".`
                : 'No resolved or closed complaints yet.'}
            </div>
          ) : (
            showHistory && (
              <div className="space-y-3 stagger">
                {resolvedHistory.map((item) => renderComplaintCard(item, true))}
              </div>
            )
          )}
        </div>
      )}
    </div>
  );
}
