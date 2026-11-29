import axios from 'axios';
import { dist } from '../types/urbanpulse';

export const MOCK =
  import.meta.env.VITE_USE_MOCK === 'true' ||
  (typeof window !== 'undefined' && window.location.hostname.includes('github.io'));

const http = axios.create({ baseURL: import.meta.env.VITE_API_URL || '/api' });
http.interceptors.request.use((c) => {
  const t = localStorage.getItem('up_token');
  if (t) c.headers.Authorization = 'Bearer ' + t;
  return c;
});

const STORAGE_KEY = 'up_mock_store_v1';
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
}

let store = loadStore();

function fileToDataUrl(file: File): Promise<string> {
  return new Promise((resolve) => {
    const reader = new FileReader();
    reader.onload = () => resolve(typeof reader.result === 'string' ? reader.result : '');
    reader.onerror = () => resolve('');
    reader.readAsDataURL(file);
  });
}

function classifyText(text: string): { category: string; severity: string } {
  const t = text.toLowerCase();
  let category = 'other';
  if (/(pothole|road|crack|pavement|asphalt|highway|street)/.test(t)) category = 'road_damage';
  else if (/(garbage|trash|waste|litter|dump|smell|sanitation|bin)/.test(t)) category = 'garbage_sanitation';
  else if (/(light|lamp|pole|wire|shock|spark|electric|power|transformer)/.test(t)) category = 'streetlight_electrical';
  else if (/(water|pipe|leak|tap|supply|drinking|burst)/.test(t)) category = 'water_supply';
  else if (/(drain|flood|sewer|clog|waterlogging|overflow|rain)/.test(t)) category = 'drainage_flooding';

  let severity = 'Medium';
  if (/(critical|fatal|death|spark|fire|live wire|collapse|accident|emergency|hospital|school)/.test(t)) severity = 'Critical';
  else if (/(large|deep|blocked|major|broken|burst|overflow|flood|hazard|urgent|serious)/.test(t)) severity = 'High';
  else if (/(minor|small|flicker|slow)/.test(t)) severity = 'Low';

  return { category, severity };
}

const SEV_WEIGHT: Record<string, number> = { Low: 8, Medium: 18, High: 30, Critical: 40 };

function computePriority(inc: any) {
  const S = SEV_WEIGHT[inc.severity] ?? 18;
  const count = (inc.reports || []).length || 1;
  const R = count >= 16 ? 20 : count >= 8 ? 15 : count >= 4 ? 10 : count >= 2 ? 6 : 2;
  const T = inc.score_breakdown?.T ?? 0;
  const L = inc.score_breakdown?.L ?? 3;
  const E = inc.score_breakdown?.E ?? 0;
  inc.score_breakdown = { S, R, T, L, E };
  inc.priority_score = Math.round((S + R + T + L + E) * 10) / 10;
  inc.priority = inc.severity.toLowerCase();
  if (!['resolved', 'closed'].includes(inc.status)) {
    inc.urgent_review_flag = inc.severity === 'Critical' || (inc.severity === 'High' && L >= 15);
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
    reports: i.reports || i.linked_reports || [],
    assignments: i.assignments || [],
    admin_reviews: i.admin_reviews || [],
  };
}

export const api = {
  async login(email: string, password: string) {
    if (MOCK) {
      const role = email.startsWith('admin') ? 'Admin' : email.startsWith('dep') ? 'Department' : 'Citizen';
      localStorage.setItem('up_token', 'mock');
      return wait({ email, full_name: email.split('@')[0], role });
    }
    const { data } = await http.post('/auth/login', { email, password });
    localStorage.setItem('up_token', data.access_token);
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
      const nearSensitive = /(school|hospital|college|university|metro|station|market)/.test(
        (description + ' ' + address).toLowerCase()
      );
      const L = nearSensitive ? 15 : 3;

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
          score_breakdown: { S: 0, R: 2, T: 0, L, E: 0 },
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
      if (e?.response?.status === 401 || !fd.has('photo')) throw e;
      fd.delete('photo');
      return (await http.post('/complaints', fd)).data;
    }
  },

  async track(id: string) {
    if (MOCK) {
      store = loadStore();
      for (const inc of store.incidents) {
        const rep = (inc.reports || []).find((r: any) => r.id === id);
        if (rep) {
          return wait({
            ...rep,
            category: inc.category,
            incident_id: inc.id,
            incident_status: inc.status,
            status: rep.status === 'duplicate_pending_review' ? rep.status : inc.status,
            photos: rep.photos?.length ? rep.photos : inc.photos || [],
          });
        }
      }
      throw new Error('nf');
    }
    return (await http.get('/complaints/' + id)).data;
  },

  async myComplaints() {
    if (MOCK) {
      store = loadStore();
      const all = store.incidents.flatMap((inc) =>
        (inc.reports || []).map((r: any) => ({
          ...r,
          category: inc.category,
          incident_id: inc.id,
          incident_status: inc.status,
          status: r.status === 'duplicate_pending_review' ? r.status : inc.status,
        }))
      );
      return wait(all.sort((a, b) => +new Date(b.created_at) - +new Date(a.created_at)));
    }
    const res = (await http.get('/complaints')).data;
    return res?.items || [];
  },

  async incidents(p: any = {}) {
    if (MOCK) {
      store = loadStore();
      return wait(
        store.incidents
          .filter(
            (i) =>
              (!p.category || i.category === p.category) &&
              (!p.priority || i.priority === p.priority) &&
              (!p.status || i.status === p.status) &&
              (!p.urgent_only || i.urgent_review_flag)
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
        i.severity = b.severity;
        i.category = b.category;
        i.updated_at = new Date().toISOString();
        i.admin_reviews = i.admin_reviews || [];
        i.admin_reviews.push({ id: 'rev_' + Date.now(), decision: 'override', notes: b.reason });
        (i.reports || []).forEach((r: any) => {
          r.category = b.category;
        });
        computePriority(i);
        saveStore(store);
      }
      return wait(1);
    }
    return http.patch(`/incidents/${id}/override`, b);
  },

  async setStatus(id: string, b: any) {
    if (MOCK) {
      store = loadStore();
      const i = store.incidents.find((x) => x.id === id);
      if (i) {
        i.status = b.status;
        i.updated_at = new Date().toISOString();
        if (['resolved', 'closed'].includes(b.status)) {
          i.urgent_review_flag = false;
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

  async assign(id: string, b: any) {
    if (MOCK) {
      store = loadStore();
      const i = store.incidents.find((x) => x.id === id);
      if (i) {
        const now = new Date().toISOString();
        i.assignments = [{ id: 'asgn_' + Date.now(), department_name: b.department_name, status: 'pending', assigned_at: now }];
        if (i.status === 'open' || i.status === 'triaged') {
          i.status = 'assigned';
          (i.reports || []).forEach((r: any) => {
            r.status = 'assigned';
          });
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
            const newInc = {
              id: 'inc_' + Math.random().toString(36).slice(2, 10),
              category: rep.category || i.category,
              severity: 'Medium',
              priority: 'medium',
              priority_score: 21,
              urgent_review_flag: false,
              score_breakdown: { S: 18, R: 2, T: 0, L: 1, E: 0 },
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
      };
      const picked = briefs[inc?.category || 'road_damage'] || briefs.road_damage;
      return wait({
        ...picked,
        disclaimer: 'Advisory only, not municipal policy.',
      });
    }
    return (await http.post(`/incidents/${id}/action-brief`)).data;
  },
};
