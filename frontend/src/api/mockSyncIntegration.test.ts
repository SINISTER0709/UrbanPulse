import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';

function createMemoryStorage(): Storage {
  const map = new Map<string, string>();
  return {
    get length() {
      return map.size;
    },
    clear: () => map.clear(),
    getItem: (k: string) => (map.has(k) ? map.get(k)! : null),
    key: (i: number) => Array.from(map.keys())[i] ?? null,
    removeItem: (k: string) => {
      map.delete(k);
    },
    setItem: (k: string, v: string) => {
      map.set(k, String(v));
    },
  };
}

describe('GitHub Pages Connected Citizen <-> Admin Mock Sync', () => {
  beforeEach(() => {
    vi.resetModules();
    vi.stubEnv('VITE_USE_MOCK', 'true');
    vi.stubGlobal('localStorage', createMemoryStorage());
    vi.stubGlobal('sessionStorage', createMemoryStorage());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
  });

  it('syncs submitted Citizen complaint to Admin Queue and Admin resolution back to Citizen Tracker', async () => {
    const { api, MOCK } = await import('./client');
    const { subscribeStoreUpdated, getAuthItem, setAuthItem } = await import('../utils/mockSync');

    expect(MOCK).toBe(true);

    // Tab-isolated auth storage works independently of shared localStorage store
    setAuthItem('up_user', JSON.stringify({ email: 'citizen@urbanpulse.local', role: 'Citizen' }));
    expect(JSON.parse(getAuthItem('up_user') || '{}').role).toBe('Citizen');

    const syncListener = vi.fn();
    const unsubscribe = subscribeStoreUpdated(syncListener);

    // 1. Citizen submits complaint
    const cat = await api.analyzeCategory('food thrown near student hostel bad smell');
    expect(cat.category).toBe('garbage_sanitation');
    expect(cat.department).toBe('Sanitation & Waste Management');

    const ev = await api.analyzeEvidence(
      new File(['img'], 'trash.jpg', { type: 'image/jpeg' }),
      cat.category,
      { presenceMode: 'present' }
    );
    expect(ev.action).toBe('Accept');
    expect(ev.scoring_weight).toBe(0.05);

    const fd = new FormData();
    fd.append('description', 'food thrown near student hostel bad smell');
    fd.append('lat', '28.4506');
    fd.append('lng', '77.5842');
    fd.append('address', 'Bennett University Hostel Lane');
    fd.append('presence_mode', 'present');
    fd.append('consent', 'true');

    const created = await api.submit(fd);
    expect(created.report_id).toMatch(/^rpt_/);
    expect(syncListener).toHaveBeenCalledTimes(1);

    // 2. Admin sees the new Citizen complaint immediately in incidents list
    const adminIncidents = await api.incidents({});
    const matchedInc = adminIncidents.find((i: any) =>
      (i.reports || []).some((r: any) => r.id === created.report_id)
    );
    expect(matchedInc).toBeDefined();
    expect(matchedInc.category).toBe('garbage_sanitation');

    // 3. Admin assigns and resolves the incident -> triggers live sync back to Citizen view
    await api.assign(matchedInc.id, { department_name: 'Sanitation & Waste Management', notes: 'Dispatched' });
    await api.setStatus(matchedInc.id, { status: 'resolved', notes: 'Cleared and sanitized' });
    expect(syncListener.mock.calls.length).toBeGreaterThanOrEqual(3);

    // 4. Citizen tracker immediately reflects Admin's resolved status
    const tracked = await api.track(created.report_id);
    expect(tracked.incident_status).toBe('resolved');
    expect(tracked.status).toBe('resolved');

    const myList = await api.myComplaints();
    const myItem = myList.find((r: any) => r.id === created.report_id);
    expect(myItem).toBeDefined();
    expect(myItem.incident_status).toBe('resolved');

    unsubscribe();
  });
});
