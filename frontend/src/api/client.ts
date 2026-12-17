import axios from 'axios';
import { CATEGORY_DEPARTMENTS, dist } from '../types/urbanpulse';
import { MOCK_STORE_KEY, getAuthItem, isMockMode, notifyStoreUpdated, setAuthItem } from '../utils/mockSync';

export const MOCK = isMockMode();

const http = axios.create({ baseURL: import.meta.env.VITE_API_URL || '/api' });
http.interceptors.request.use((c) => {
  const t = getAuthItem('up_token');
  if (t) c.headers.Authorization = 'Bearer ' + t;
  return c;
});

const STORAGE_KEY = MOCK_STORE_KEY;
const wait = (v: any) => new Promise<any>((r) => setTimeout(() => r(v), 150));
const iso = (h: number) => new Date(Date.now() - h * 36e5).toISOString();

const mk = (
  id: string,
  category: string,
  severity: string,
  score: number,
  urgent: boolean,
  status: string,
  summary: string,
  lat: number,
  lng: number,
  h: number,
  b: any,
  reports: any[] = [],
  dept?: string,
  address?: string
) => ({
  id,
  category,
  severity,
  priority: severity.toLowerCase(),
  priority_score: score,
  urgent_review_flag: urgent,
  score_breakdown: b,
  status,
  summary_text: summary,
  address: address || 'Greater Noida, Uttar Pradesh, India',
  photos: [] as string[],
  location: { latitude: lat, longitude: lng },
  created_at: iso(h),
  updated_at: iso(h),
  reports: [
    {
      id: 'rpt_' + id.slice(-3),
      description: summary,
      category,
      latitude: lat,
      longitude: lng,
      address: address || 'Greater Noida, Uttar Pradesh, India',
      photos: [] as string[],
      status,
      created_at: iso(h),
    },
    ...reports,
  ],
  assignments: dept ? [{ id: 'asgn_' + id, department_name: dept, status: 'pending', created_at: iso(h) }] : [],
  admin_reviews: [] as any[],
});

const DEFAULT_INCIDENTS = () => [
  mk(
    'inc_a2333ca716',
    'road_damage',
    'Critical',
    75,
    true,
    'open',
    'Large pothole outside ABC School causing traffic problems.',
    28.4506,
    77.5842,
    3,
    { S: 40, R: 20, T: 0, L: 15, E: 0 },
    [
      {
        id: 'rpt_105',
        description: 'Big hole on the road in front of ABC school',
        category: 'road_damage',
        latitude: 28.4509,
        longitude: 77.5844,
        address: 'ABC School Road, Knowledge Park II, Greater Noida',
        photos: [],
        status: 'duplicate_pending_review',
        created_at: iso(2),
      },
    ],
    undefined,
    'ABC School Road, Knowledge Park II, Greater Noida'
  ),
  mk(
    'inc_b1',
    'streetlight_electrical',
    'Critical',
    71,
    true,
    'in_progress',
    'Exposed live wire hanging near the bus stop.',
    28.447,
    77.575,
    9,
    { S: 40, R: 10, T: 8, L: 13, E: 0 },
    [],
    'Electricity Board',
    'Sector Alpha Bus Stand, Greater Noida'
  ),
  mk(
    'inc_b2',
    'water_supply',
    'High',
    49,
    false,
    'open',
    'No water supply for two days in Sector 12.',
    28.46,
    77.57,
    30,
    { S: 30, R: 12, T: 12, L: 3, E: 0 },
    [],
    undefined,
    'Sector 12 Main Block, Greater Noida'
  ),
  mk(
    'inc_b3',
    'garbage_sanitation',
    'Medium',
    38.5,
    false,
    'assigned',
    'Garbage not collected for a week near the market.',
    28.452,
    77.59,
    50,
    { S: 20, R: 12, T: 6, L: 0.5, E: 0 },
    [],
    'Sanitation & Waste Management',
    'Pari Chowk Market Lane, Greater Noida'
  ),
  mk(
    'inc_b4',
    'drainage_flooding',
    'Medium',
    34,
    false,
    'resolved',
    'Drain overflowing onto the road after rain.',
    28.455,
    77.58,
    75,
    { S: 20, R: 10, T: 4, L: 0, E: 0 },
    [],
    'Stormwater Drainage Department',
    'Beta II Main Drain, Greater Noida'
  ),
  mk(
    'inc_b5',
    'streetlight_electrical',
    'Low',
    18,
    false,
    'open',
    'Streetlight flickering on park road.',
    28.449,
    77.583,
    20,
    { S: 10, R: 5, T: 3, L: 0, E: 0 },
    [],
    undefined,
    'Central Park Road, Knowledge Park, Greater Noida'
  ),
];

function loadStore(): { incidents: any[]; seq: number } {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed?.incidents)) {
        return { incidents: parsed.incidents, seq: parsed.seq || 200 };
      }
    }
  } catch {
    // ignore storage read error
  }
  return { incidents: DEFAULT_INCIDENTS(), seq: 200 };
}

function saveStore(store: { incidents: any[]; seq: number }) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(store));
  } catch {
    // fallback if photo data URLs exceed localStorage quota: strip base64 photos from oldest items
    try {
      const slim = {
        ...store,
        incidents: store.incidents.map((inc) => ({
          ...inc,
          photos: [],
          reports: (inc.reports || []).map((r: any) => ({ ...r, photos: [] })),
        })),
      };
      localStorage.setItem(STORAGE_KEY, JSON.stringify(slim));
    } catch {
      // ignore
    }
  }
  notifyStoreUpdated();
}

let store = loadStore();

function fileToDataUrl(file: File): Promise<string> {
  return new Promise((resolve) => {
    const reader = new FileReader();
    reader.onload = () => {
      const raw = typeof reader.result === 'string' ? reader.result : '';
      if (!raw || typeof document === 'undefined' || typeof Image === 'undefined') {
        resolve(raw);
        return;
      }
      const img = new Image();
      img.onload = () => {
        try {
          const maxDim = 640;
          const scale = Math.min(1, maxDim / Math.max(img.width || 1, img.height || 1));
          const canvas = document.createElement('canvas');
          canvas.width = Math.max(1, Math.round((img.width || maxDim) * scale));
          canvas.height = Math.max(1, Math.round((img.height || maxDim) * scale));
          const ctx = canvas.getContext('2d');
          if (!ctx) {
            resolve(raw);
            return;
          }
          ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
          resolve(canvas.toDataURL('image/jpeg', 0.72) || raw);
        } catch {
          resolve(raw);
        }
      };
      img.onerror = () => resolve(raw);
      img.src = raw;
    };
    reader.onerror = () => resolve('');
    reader.readAsDataURL(file);
  });
}

function classifyText(text: string): { category: string; severity: string } {
  const t = text.toLowerCase();
  let category = 'other';
  if (/(pothole|road|crack|pavement|asphalt|highway|street)/.test(t)) category = 'road_damage';
  else if (/(garbage|trash|waste|litter|dump|smell|sanitation|bin|food|rotten|stink|breath|filth|rubbish|debris|stench|dirty|spillage)/.test(t)) category = 'garbage_sanitation';
  else if (/(light|lamp|pole|wire|shock|spark|electric|power|transformer)/.test(t)) category = 'streetlight_electrical';
  else if (/(water|pipe|leak|tap|supply|drinking|burst)/.test(t)) category = 'water_supply';
  else if (/(drain|flood|sewer|clog|waterlogging|overflow|rain)/.test(t)) category = 'drainage_flooding';

  let severity = 'Medium';
  if (/(critical|fatal|death|spark|fire|live wire|collapse|accident|emergency|hospital|school)/.test(t)) severity = 'Critical';
  else if (/(large|deep|blocked|major|broken|burst|overflow|flood|hazard|urgent|serious)/.test(t)) severity = 'High';
  else if (/(minor|small|flicker|slow)/.test(t)) severity = 'Low';

  return { category, severity };
}

const SEV_RAW: Record<string, number> = { Low: 20, Medium: 45, High: 75, Critical: 100 };

function computeTimeContribution(createdAt: string, tWeight = 0.15): number {
  const days = Math.max(0, (Date.now() - +new Date(createdAt)) / 864e5);
  const rawT = days <= 0.999 ? 0 : days <= 2.999 ? 25 : days <= 5.999 ? 50 : days <= 10 ? 75 : 100;
  return Math.round(tWeight * rawT * 10) / 10;
}

function refreshMockTimeFactors(incidents: any[]): boolean {
  let changed = false;
  for (const inc of incidents) {
    if (['resolved', 'closed'].includes(inc.status) || !inc.created_at) continue;
    const isLive = inc.score_breakdown?.I !== undefined;
    const newT = computeTimeContribution(inc.created_at, isLive ? 0.13 : 0.15);
    const b = { ...(inc.score_breakdown || { S: 0, R: 0, T: 0, L: 0, E: 0 }), T: newT };
    const newScore =
      Math.round(
        (Number(b.S || 0) + Number(b.R || 0) + newT + Number(b.L || 0) + Number(b.E || 0) + Number(b.I || 0)) * 10
      ) / 10;
    if (newT !== (inc.score_breakdown?.T ?? 0) || newScore !== inc.priority_score) {
      inc.score_breakdown = b;
      inc.priority_score = newScore;
      changed = true;
    }
  }
  return changed;
}

function computePriority(inc: any) {
  const isLive = inc.presence_mode === 'present' || inc.score_breakdown?.I !== undefined;
  const rawS = SEV_RAW[inc.severity] ?? 45;
  const S = Math.round((isLive ? 0.39 : 0.4) * rawS * 10) / 10;
  const count = (inc.reports || []).length || 1;
  const rawR = count >= 16 ? 100 : count >= 8 ? 75 : count >= 4 ? 50 : count >= 2 ? 30 : 10;
  const R = Math.round(0.2 * rawR * 10) / 10;
  const T = inc.created_at ? computeTimeContribution(inc.created_at, isLive ? 0.13 : 0.15) : (inc.score_breakdown?.T ?? 0);
  const L = inc.score_breakdown?.L ?? (isLive ? 2.6 : 3);
  const E = inc.score_breakdown?.E ?? 0;
  if (isLive) {
    const I = inc.score_breakdown?.I ?? ((inc.photos || []).length > 0 ? 5 : 0);
    inc.score_breakdown = { S, R, T, L, E, I };
    inc.priority_score = Math.round((S + R + T + L + E + I) * 10) / 10;
  } else {
    inc.score_breakdown = { S, R, T, L, E };
    inc.priority_score = Math.round((S + R + T + L + E) * 10) / 10;
  }
  inc.priority = inc.severity.toLowerCase();
  if (['open', 'triaged'].includes(inc.status)) {
    inc.urgent_review_flag = inc.severity === 'Critical' || (inc.severity === 'High' && L >= (isLive ? 13 : 15));
  } else {
    inc.urgent_review_flag = false;
  }
}

function normIncident(i: any) {
  if (!i) return i;
  const lat = i.location?.latitude ?? i.latitude ?? 28.4506;
  const lng = i.location?.longitude ?? i.longitude ?? 77.5842;
  const p = (i.priority?.value || i.priority || 'medium').toLowerCase();
  return {
    ...i,
    priority: p,
    location: { latitude: lat, longitude: lng },
    photos: Array.isArray(i.photos) ? i.photos : [],
    videos: Array.isArray(i.videos) ? i.videos : [],
    reports: i.reports || i.linked_reports || [],
    assignments: i.assignments || [],
    admin_reviews: i.admin_reviews || [],
  };
}

export const api = {
  async login(email: string, password: string) {
    if (MOCK) {
      const clean = email.trim().toLowerCase();
      const role = clean.startsWith('admin') ? 'Admin' : clean.startsWith('dep') ? 'Department' : 'Citizen';
      setAuthItem('up_token', 'mock');
      return wait({ email: clean || 'citizen@urbanpulse.local', full_name: (clean || 'citizen').split('@')[0], role });
    }
    const { data } = await http.post('/auth/login', { email, password });
    setAuthItem('up_token', data.access_token);
    return (await http.get('/auth/me')).data;
  },

  async register(b: any) {
    if (!MOCK) await http.post('/auth/register', b);
  },

  async submit(fd: FormData) {
    if (MOCK) {
      store = loadStore();
      const id = 'rpt_' + (++store.seq);
      const description = String(fd.get('description') || '').trim();
      const lat = parseFloat(String(fd.get('lat') || '28.4506'));
      const lng = parseFloat(String(fd.get('lng') || '77.5842'));
      const address = String(fd.get('address') || `${lat.toFixed(4)}, ${lng.toFixed(4)}`);
      const now = new Date().toISOString();

      const photoFiles = fd.getAll('photos').filter((f): f is File => f instanceof File && f.size > 0);
      const single = fd.get('photo');
      if (photoFiles.length === 0 && single instanceof File && single.size > 0) {
        photoFiles.push(single);
      }
      const photoUrls = (await Promise.all(photoFiles.slice(0, 3).map(fileToDataUrl))).filter(Boolean);

      const { category, severity } = classifyText(description);
      const isPresent = String(fd.get('presence_mode') || '').trim().toLowerCase() === 'present';
      const nearSensitive = /(school|hospital|college|university|metro|station|market)/.test(
        (description + ' ' + address).toLowerCase()
      );
      const L = isPresent ? (nearSensitive ? 13 : 2.6) : nearSensitive ? 15 : 3;

      const newReport = {
        id,
        description,
        category,
        latitude: lat,
        longitude: lng,
        address,
        photos: photoUrls,
        status: 'triaged',
        created_at: now,
      };

      // Check duplicate candidate within 120m and same category in active incidents
      const dupMatch = store.incidents.find(
        (inc) =>
          !['resolved', 'closed'].includes(inc.status) &&
          inc.category === category &&
          dist(inc.location || inc, { latitude: lat, longitude: lng }) <= 120
      );

      if (dupMatch) {
        newReport.status = 'duplicate_pending_review';
        dupMatch.reports = dupMatch.reports || [];
        dupMatch.reports.push(newReport);
        dupMatch.photos = [...(dupMatch.photos || []), ...photoUrls];
        dupMatch.updated_at = now;
        computePriority(dupMatch);
      } else {
        const incId = 'inc_' + Math.random().toString(36).slice(2, 10);
        const newInc = {
          id: incId,
          category,
          severity,
          priority: severity.toLowerCase(),
          priority_score: 0,
          urgent_review_flag: false,
          presence_mode: isPresent ? 'present' : 'absent',
          score_breakdown: isPresent
            ? { S: 0, R: 2, T: 0, L, E: 0, I: photoUrls.length > 0 ? 5 : 0 }
            : { S: 0, R: 2, T: 0, L, E: 0 },
          status: 'open',
          summary_text: description,
          address,
          photos: photoUrls,
          location: { latitude: lat, longitude: lng },
          created_at: now,
          updated_at: now,
          reports: [newReport],
          assignments: [],
          admin_reviews: [],
        };
        computePriority(newInc);
        store.incidents.unshift(newInc);
      }

      saveStore(store);
      return wait({ report_id: id, status: 'received_pending_ai', created_at: now });
    }
    try {
      return (await http.post('/complaints', fd)).data;
    } catch (e: any) {
      const st = e?.response?.status;
      if (
        st === 400 ||
        st === 401 ||
        st === 413 ||
        st === 422 ||
        fd.get('presence_mode') === 'present' ||
        !fd.has('photo')
      ) {
        throw e;
      }
      fd.delete('photo');
      return (await http.post('/complaints', fd)).data;
    }
  },

  async submitVideo(fd: FormData) {
    if (MOCK) {
      store = loadStore();
      const id = 'rpt_' + Math.random().toString(36).slice(2, 8);
      const now = new Date().toISOString();
      const lat = +(fd.get('lat') || 28.45);
      const lng = +(fd.get('lng') || 77.58);
      const address = ((fd.get('address') as string) || '').trim() || undefined;
      const generated_description = 'Road pothole hazard captured via 10-second live citizen video.';
      const category = 'road_damage';
      const severity = 'High';
      const rawVideo = fd.get('video');
      const mockVideos =
        rawVideo instanceof Blob && typeof URL !== 'undefined' && typeof URL.createObjectURL === 'function'
          ? [URL.createObjectURL(rawVideo)]
          : ([] as string[]);
      const newReport = {
        id,
        description: generated_description,
        category,
        latitude: lat,
        longitude: lng,
        address,
        presence_mode: 'present',
        photos: [] as string[],
        videos: mockVideos,
        status: 'triaged',
        created_at: now,
      };
      const newInc = {
        id: 'inc_' + Math.random().toString(36).slice(2, 8),
        category,
        severity,
        priority: 'high',
        priority_score: 72,
        urgent_review_flag: false,
        score_breakdown: { S: 29.3, R: 10, T: 0, L: 3, E: 0, I: 5 },
        status: 'open',
        summary_text: generated_description,
        address,
        photos: [] as string[],
        videos: mockVideos,
        image_verdict: 'Visual Match',
        location: { latitude: lat, longitude: lng },
        created_at: now,
        updated_at: now,
        reports: [newReport],
        assignments: [
          {
            id: 'asgn_' + Date.now(),
            department_name: CATEGORY_DEPARTMENTS[category],
            status: 'assigned',
            assigned_at: now,
          },
        ],
        admin_reviews: [],
      };
      computePriority(newInc);
      store.incidents.unshift(newInc);
      saveStore(store);
      return wait({
        status: 'triaged',
        report_id: id,
        incident_id: newInc.id,
        category,
        severity,
        generated_description,
        reasoning: 'Mock multimodal inspection detected dominant asphalt damage.',
        confidence: 0.92,
        frames_analyzed: 6,
        data_source: 'user_submitted',
        created_at: now,
      });
    }
    return (await http.post('/complaints/video', fd)).data;
  },

  async track(id: string) {
    if (MOCK) {
      store = loadStore();
      const targetId = id.trim().toLowerCase();
      for (const inc of store.incidents) {
        const rep = (inc.reports || []).find((r: any) => String(r.id || '').toLowerCase() === targetId);
        if (rep) {
          return wait({
            ...rep,
            category: inc.category,
            incident_id: inc.id,
            incident_status: inc.status,
            status: rep.status === 'duplicate_pending_review' ? rep.status : inc.status,
            photos: rep.photos?.length ? rep.photos : inc.photos || [],
            videos: rep.videos?.length ? rep.videos : inc.videos || [],
          });
        }
      }
      throw new Error('nf');
    }
    return (await http.get('/complaints/' + id)).data;
  },

  async myComplaints(q?: string) {
    if (MOCK) {
      store = loadStore();
      let all = store.incidents.flatMap((inc) =>
        (inc.reports || []).map((r: any) => ({
          ...r,
          category: inc.category,
          incident_id: inc.id,
          incident_status: inc.status,
          status: r.status === 'duplicate_pending_review' ? r.status : inc.status,
          photos: r.photos?.length ? r.photos : inc.photos || [],
          videos: r.videos?.length ? r.videos : inc.videos || [],
        }))
      );
      if (q && q.trim()) {
        const term = q.trim().toLowerCase();
        all = all.filter((item) =>
          `${item.id} ${item.description || ''} ${item.address || ''} ${item.category || ''}`
            .toLowerCase()
            .includes(term)
        );
      }
      return wait(all.sort((a, b) => +new Date(b.created_at) - +new Date(a.created_at)));
    }
    const res = (await http.get('/complaints', { params: q && q.trim() ? { q: q.trim() } : undefined })).data;
    return res?.items || [];
  },

  async incidents(p: any = {}) {
    if (MOCK) {
      store = loadStore();
      if (refreshMockTimeFactors(store.incidents)) saveStore(store);
      return wait(
        store.incidents
          .filter(
            (i) =>
              (!p.category || i.category === p.category) &&
              (!p.priority || i.priority === p.priority) &&
              (!p.status || i.status === p.status) &&
              (!p.urgent_only || (i.urgent_review_flag && ['open', 'triaged'].includes(i.status)))
          )
          .sort((a, b) => b.priority_score - a.priority_score)
      );
    }
    const q: any = {};
    Object.entries(p).forEach(([k, v]) => v && (q[k] = v));
    const res = (await http.get('/incidents', { params: q })).data;
    return (Array.isArray(res) ? res : []).map(normIncident);
  },

  async incident(id: string) {
    if (MOCK) {
      store = loadStore();
      if (refreshMockTimeFactors(store.incidents)) saveStore(store);
      return wait(structuredClone(store.incidents.find((i) => i.id === id)));
    }
    const res = (await http.get('/incidents/' + id)).data;
    return normIncident(res);
  },

  async override(id: string, b: any) {
    if (MOCK) {
      store = loadStore();
      const i = store.incidents.find((x) => x.id === id);
      if (i) {
        i.severity = b.severity || i.severity;
        i.category = b.category || i.category;
        i.updated_at = new Date().toISOString();
        i.admin_reviews = i.admin_reviews || [];
        i.admin_reviews.push({ id: 'rev_' + Date.now(), decision: 'override', notes: b.reason });
        (i.reports || []).forEach((r: any) => {
          r.category = i.category;
        });
        computePriority(i);

        if (b.category) {
          const match = store.incidents.find(
            (cand) =>
              cand.id !== i.id &&
              cand.category === i.category &&
              !['resolved', 'closed'].includes(cand.status) &&
              dist(cand.location || cand, i.location || i) <= 250
          );
          if (match) {
            const moved = (i.reports || []).map((r: any) => ({ ...r, status: 'duplicate_pending_review' }));
            match.reports = [...(match.reports || []), ...moved];
            match.photos = [...(match.photos || []), ...(i.photos || [])];
            match.admin_reviews = [...(match.admin_reviews || []), ...(i.admin_reviews || [])];
            match.updated_at = i.updated_at;
            computePriority(match);
            store.incidents = store.incidents.filter((x) => x.id !== i.id);
            saveStore(store);
            return wait(structuredClone(match));
          }
        }
        saveStore(store);
      }
      return wait(structuredClone(i));
    }
    return normIncident((await http.patch(`/incidents/${id}/override`, b)).data);
  },

  async setStatus(id: string, b: any) {
    if (MOCK) {
      store = loadStore();
      const i = store.incidents.find((x) => x.id === id);
      if (i) {
        i.status = b.status;
        i.updated_at = new Date().toISOString();
        if (!['open', 'triaged'].includes(b.status)) {
          i.urgent_review_flag = false;
        }
        if (['resolved', 'closed'].includes(b.status)) {
          i.resolved_at = i.updated_at;
        }
        if (b.notes) {
          i.admin_reviews = i.admin_reviews || [];
          i.admin_reviews.push({ id: 'rev_' + Date.now(), decision: `status:${b.status}`, notes: b.notes });
        }
        (i.reports || []).forEach((r: any) => {
          r.status = b.status;
        });
        saveStore(store);
      }
      return wait(1);
    }
    return http.patch(`/incidents/${id}/status`, b);
  },

  async addNote(id: string, notes: string) {
    if (MOCK) {
      store = loadStore();
      const i = store.incidents.find((x) => x.id === id);
      if (i) {
        const now = new Date().toISOString();
        i.admin_reviews = i.admin_reviews || [];
        i.admin_reviews.push({
          id: 'rev_' + Date.now(),
          decision: 'admin_note',
          notes,
          reviewer_user_id: 'admin-local',
          reviewed_at: now,
        });
        i.updated_at = now;
        saveStore(store);
      }
      return wait(structuredClone(i));
    }
    return normIncident((await http.post(`/incidents/${id}/notes`, { notes })).data);
  },

  async assign(id: string, b: any) {
    if (MOCK) {
      store = loadStore();
      const i = store.incidents.find((x) => x.id === id);
      if (i) {
        const now = new Date().toISOString();
        i.assignments = [{ id: 'asgn_' + Date.now(), department_name: b.department_name, status: 'pending', assigned_at: now }];
        if (i.status === 'open' || i.status === 'triaged') {
          i.status = 'assigned';
          i.urgent_review_flag = false;
          (i.reports || []).forEach((r: any) => {
            r.status = 'assigned';
          });
        } else {
          i.urgent_review_flag = false;
        }
        i.updated_at = now;
        saveStore(store);
      }
      return wait(1);
    }
    return http.post(`/incidents/${id}/assign`, b);
  },

  async duplicate(id: string, b: any) {
    if (MOCK) {
      store = loadStore();
      const i = store.incidents.find((x) => x.id === id);
      if (i) {
        const idx = (i.reports || []).findIndex((r: any) => r.id === b.report_id);
        if (idx !== -1) {
          const rep = i.reports[idx];
          if (b.is_duplicate) {
            rep.status = 'duplicate_confirmed';
          } else {
            // Split out into its own standalone incident
            i.reports.splice(idx, 1);
            rep.status = 'open';
            const splitClass = classifyText(rep.description || '');
            const nearSensitive = /(school|hospital|college|university|metro|station|market)/.test(
              ((rep.description || '') + ' ' + (rep.address || i.address || '')).toLowerCase()
            );
            const newInc = {
              id: 'inc_' + Math.random().toString(36).slice(2, 10),
              category: rep.category || i.category,
              severity: splitClass.severity,
              priority: splitClass.severity.toLowerCase(),
              priority_score: 21,
              urgent_review_flag: false,
              score_breakdown: { S: 18, R: 2, T: 0, L: nearSensitive ? 15 : 3, E: 0 },
              status: 'open',
              summary_text: rep.description,
              address: rep.address || i.address,
              photos: rep.photos || [],
              location: { latitude: rep.latitude, longitude: rep.longitude },
              created_at: rep.created_at,
              updated_at: new Date().toISOString(),
              reports: [rep],
              assignments: [],
              admin_reviews: [],
            };
            computePriority(newInc);
            store.incidents.unshift(newInc);
          }
          computePriority(i);
          saveStore(store);
        }
      }
      return wait(1);
    }
    return http.post(`/incidents/${id}/duplicate`, b);
  },

  async brief(id: string) {
    if (MOCK) {
      store = loadStore();
      const inc = store.incidents.find((x) => x.id === id);
      const briefs: Record<string, any> = {
        road_damage: {
          brief: 'Deploy safety barricades and warning cones immediately. Dispatch Public Works cold-mix asphalt crew within 24 hours.',
          sources: [{ doc: 'road_sop.pdf', excerpt: 'Section 4.2: High-severity school/arterial potholes require barricading within 2h and repair within 24h.' }],
        },
        streetlight_electrical: {
          brief: 'Isolate feeder power circuit immediately to prevent electrocution hazard. Dispatch Electrical safety van with insulated boom.',
          sources: [{ doc: 'electrical_sop.pdf', excerpt: 'Section 2.1: Exposed live wires or sparking transformers require emergency power cutoff within 60 minutes.' }],
        },
        water_supply: {
          brief: 'Dispatch Water Board valve inspection crew to isolate leak and arrange emergency water tanker support if outage exceeds 12h.',
          sources: [{ doc: 'water_sop.pdf', excerpt: 'Section 3.4: Distribution main leaks require pressure isolation and pipe clamp repair within 24h.' }],
        },
        garbage_sanitation: {
          brief: 'Schedule high-capacity compactor clearance and sanitize immediate perimeter with disinfectant spray.',
          sources: [{ doc: 'sanitation_sop.pdf', excerpt: 'Section 5.1: Market and residential overflow zones must be cleared within 24h of reporting.' }],
        },
        drainage_flooding: {
          brief: 'Deploy vacuum desilting unit to clear blocked stormwater grate and inspect downstream culvert flow.',
          sources: [{ doc: 'drainage_sop.pdf', excerpt: 'Section 6.3: Surface waterlogging on commuter roads requires mechanical suction clearance.' }],
        },
        other: {
          brief: 'Dispatch General Administration field supervisor to inspect the site and coordinate municipal remediation within 24 hours.',
          sources: [{ doc: 'general_sop.pdf', excerpt: 'Section 1.2: General municipal hazards require on-site verification and departmental routing within 24h.' }],
        },
      };
      const picked = briefs[inc?.category || 'road_damage'] || briefs.other;
      return wait({
        ...picked,
        disclaimer: 'Advisory only, not municipal policy.',
      });
    }
    return (await http.post(`/incidents/${id}/action-brief`)).data;
  },

  async analyzeCategory(text: string) {
    if (MOCK) {
      const { category } = classifyText(text);
      const department =
        CATEGORY_DEPARTMENTS[category as keyof typeof CATEGORY_DEPARTMENTS] || 'General Administration';
      return wait({ category, department, fallback_used: false });
    }
    return (await http.post('/analyze/category', { text })).data;
  },

  async analyzeEvidence(
    file: File,
    reportedCategory: string,
    options?: { strict?: boolean; presenceMode?: string; submittedAt?: string }
  ) {
    if (MOCK) {
      const verdict = reportedCategory === 'other' ? 'Inconclusive' : 'Visual Match';
      const isPresent = options?.presenceMode === 'present';
      return wait({
        action: isPresent || verdict === 'Visual Match' ? 'Accept' : 'Flag',
        verdict,
        detections: [],
        reasons: [],
        gates: {
          authenticity: { passed: true, flags: [], metrics: {} },
          quality: { passed: true, issues: [], metrics: {} },
          integrity: { passed: true, flags: [] },
        },
        scoring_weight: isPresent ? 0.05 : 0.0,
        detected_category: reportedCategory,
      });
    }
    const fd = new FormData();
    fd.append('reported_category', reportedCategory);
    fd.append('strict', options?.strict ? 'true' : 'false');
    if (options?.presenceMode) fd.append('presence_mode', options.presenceMode);
    if (options?.submittedAt) fd.append('submitted_at', options.submittedAt);
    fd.append('image', file);
    return (await http.post('/evidence/analyze', fd)).data;
  },

  async citizenCoins() {
    if (MOCK) {
      store = loadStore();
      const txList: any[] = [];
      const seenReportIds = new Set<string>();
      for (const inc of store.incidents || []) {
        const assignments = inc.assignments || [];
        const latestAssignment = assignments[assignments.length - 1];
        if (!latestAssignment) continue;
        for (const r of inc.reports || []) {
          if (!r?.id || seenReportIds.has(r.id)) continue;
          seenReportIds.add(r.id);
          txList.push({
            id: `coin_${r.id}`,
            report_id: r.id,
            incident_id: inc.id,
            points: 20,
            department_name: latestAssignment.department_name || 'Assigned Department',
            created_at: latestAssignment.assigned_at || inc.updated_at || inc.created_at,
          });
        }
      }
      const total_points = txList.reduce((acc, tx) => acc + (tx.points || 0), 0);
      return wait({
        total_points,
        rupee_value: Number((total_points / 5).toFixed(2)),
        min_redeem_points: 100,
        min_redeem_rupees: 20,
        points_per_report: 20,
        conversion_rate: '5 points = ₹1',
        can_redeem: total_points >= 100,
        transactions: txList,
      });
    }
    return (await http.get('/citizen/coins')).data;
  },
};
