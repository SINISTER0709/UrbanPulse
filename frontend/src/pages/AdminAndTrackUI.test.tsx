import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter, Routes, Route } from 'react-router-dom';
import Queue from './Queue';
import Analytics from './Analytics';
import Track from './Track';
import Alerts from './Alerts';
import Detail from './Detail';
import { AdminShell } from '../components/Shell';
import { ScoreBreakdown } from '../components/ui';
import { DuplicatesModal } from '../components/Actions';
import { api } from '../api/client';

const mockLogout = vi.fn();

vi.mock('../context/Auth', () => ({
  useAuth: () => ({
    user: { full_name: 'Chief Admin', email: 'admin@urbanpulse.local', role: 'Admin' },
    logout: mockLogout,
  }),
  homeOf: () => '/admin',
}));

vi.mock('../components/MapView', () => ({
  IncidentMap: ({ items }: any) => <div data-testid="incident-map" data-count={items?.length ?? 0} />,
}));

vi.mock('react-leaflet', () => ({
  MapContainer: ({ children }: any) => <div data-testid="leaflet-map">{children}</div>,
  TileLayer: () => <div />,
  CircleMarker: () => <div />,
  Popup: ({ children }: any) => <div>{children}</div>,
  ScaleControl: () => <div />,
  useMap: () => ({ getZoom: () => 13, setView: vi.fn(), zoomIn: vi.fn(), zoomOut: vi.fn() }),
}));

vi.mock('recharts', () => ({
  ResponsiveContainer: ({ children }: any) => <div data-testid="recharts-responsive">{children}</div>,
  BarChart: ({ data, children }: any) => (
    <div data-testid="bar-chart" data-names={JSON.stringify((data || []).map((d: any) => d.name))}>
      {children}
      <div data-testid="bar-ticks">
        {(data || []).map((d: any) => (
          <span key={d.name} data-testid={`bar-tick-${d.name}`}>
            {d.name}:{d.count}
          </span>
        ))}
      </div>
    </div>
  ),
  Bar: ({ dataKey }: any) => <div data-testid={`bar-series-${dataKey}`} />,
  XAxis: ({ dataKey, interval, angle }: any) => (
    <div
      data-testid={`xaxis-${dataKey}`}
      data-key={dataKey}
      data-interval={String(interval)}
      data-angle={String(angle ?? '')}
    />
  ),
  YAxis: () => <div data-testid="yaxis" />,
  Tooltip: () => <div data-testid="tooltip" />,
  PieChart: ({ children }: any) => <div data-testid="pie-chart">{children}</div>,
  Pie: ({ children }: any) => <div>{children}</div>,
  Cell: () => <div />,
  LineChart: ({ children }: any) => <div data-testid="line-chart">{children}</div>,
  Line: () => <div />,
  CartesianGrid: () => <div />,
}));

vi.mock('../api/client', () => ({
  api: {
    incidents: vi.fn(),
    myComplaints: vi.fn(),
    track: vi.fn(),
    incident: vi.fn(),
    addNote: vi.fn(),
    duplicate: vi.fn(),
  },
}));

const SAMPLE_INCIDENTS = [
  {
    id: 'inc_open_urgent',
    category: 'streetlight_electrical',
    severity: 'Critical',
    priority: 'critical',
    priority_score: 75,
    urgent_review_flag: true,
    status: 'open',
    summary_text: 'Sparking feeder pole near market entrance',
    address: 'Central Market',
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
    score_breakdown: { S: 40, R: 10, T: 0, L: 15, E: 10 },
    reports: [{ id: 'rpt_u1' }],
    assignments: [],
  },
  {
    id: 'inc_inprog_old',
    category: 'road_damage',
    severity: 'High',
    priority: 'high',
    priority_score: 47.5,
    urgent_review_flag: true, // Even if flag were stale in cache, UI only surfaces urgent review on open/triaged
    status: 'in_progress',
    summary_text: 'Big Cracks in roads infront of Saint John school',
    address: 'Saint John Road',
    created_at: new Date(Date.now() - 5 * 86400_000).toISOString(),
    updated_at: new Date().toISOString(),
    score_breakdown: { S: 30, R: 10, T: 7.5, L: 0, E: 0 },
    reports: [{ id: 'rpt_r1' }],
    assignments: [{ department_name: 'Public Works' }],
  },
];

describe('Admin & Citizen UI Fixes (Queue, Alerts, Analytics, Track, Shell)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    (api.incidents as any).mockResolvedValue(SAMPLE_INCIDENTS);
  });

  it('Item 1 & 2 (Admin Queue + Alerts): URGENT REVIEW shows only on open/triaged and breakdown reflects updated T-factor', async () => {
    render(
      <MemoryRouter>
        <Queue />
        <Alerts />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Sparking feeder pole near market entrance')).toBeInTheDocument();
    });

    // URGENT REVIEW badge appears ONLY once (for the open incident, NOT the in_progress one)
    const urgentBadges = screen.getAllByText('URGENT REVIEW');
    expect(urgentBadges).toHaveLength(1);

    // Alerts list shows "Urgent review required" only once for the open incident
    const urgentAlerts = screen.getAllByText('Urgent review required');
    expect(urgentAlerts).toHaveLength(1);
    expect(screen.getByText(/inc_open_urgent/)).toBeInTheDocument();

    // Expand score breakdown for the 5-day-old in_progress incident and verify T factor = 7.5
    const expandBtn = screen.getByRole('button', { name: /47\.5/i });
    fireEvent.click(expandBtn);
    await waitFor(() => {
      expect(screen.getByText('Time open (T)')).toBeInTheDocument();
      expect(screen.getByText('7.5')).toBeInTheDocument();
    });
  });

  it('Item 3 (Admin Analytics): Bar chart renders XAxis with interval=0 and includes Garbage label', async () => {
    render(
      <MemoryRouter>
        <Analytics />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByTestId('xaxis-name')).toBeInTheDocument();
    });

    const xaxis = screen.getByTestId('xaxis-name');
    expect(xaxis).toHaveAttribute('data-interval', '0');

    for (const label of ['Road', 'Garbage', 'Streetlight', 'Water', 'Drainage', 'Other']) {
      expect(screen.getByTestId(`bar-tick-${label}`)).toBeInTheDocument();
    }
  });

  it('Item 4 & 5 (Citizen Track): Separates Resolved History and supports keyword search + ID lookup', async () => {
    const mockComplaints = [
      {
        id: 'rpt_flood_1',
        description: 'flood drainage water logging near Bennett University',
        category: 'drainage_flooding',
        status: 'triaged',
        incident_status: 'open',
        address: 'Bennett University, Greater Noida',
        created_at: new Date().toISOString(),
        photos: [],
      },
      {
        id: 'rpt_res_2',
        description: 'damp breakage fixed near canal',
        category: 'drainage_flooding',
        status: 'resolved',
        incident_status: 'resolved',
        address: 'Parichha Canal',
        created_at: new Date(Date.now() - 2 * 86400_000).toISOString(),
        photos: [],
      },
    ];
    (api.myComplaints as any).mockResolvedValue(mockComplaints);
    (api.track as any).mockResolvedValue(mockComplaints[0]);

    render(
      <MemoryRouter initialEntries={['/track']}>
        <Routes>
          <Route path="/track" element={<Track />} />
          <Route path="/track/:id" element={<Track />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Your Active Complaints')).toBeInTheDocument();
      expect(screen.getByText('Resolved History (1)')).toBeInTheDocument();
    });

    // Collapsing Resolved History hides the resolved item; expanding shows it again
    fireEvent.click(screen.getByRole('button', { name: /Hide history/i }));
    expect(screen.queryByText('damp breakage fixed near canal')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Show history/i }));
    expect(screen.getByText('damp breakage fixed near canal')).toBeInTheDocument();

    // Keyword search filters without throwing "No report found with ID ..."
    const searchInput = screen.getByLabelText('Report ID or keywords');
    fireEvent.change(searchInput, { target: { value: 'flood' } });
    fireEvent.click(screen.getByRole('button', { name: /Track \/ Search/i }));

    expect(api.track).not.toHaveBeenCalled();
    expect(screen.getByText('Active Matches (1)')).toBeInTheDocument();
    expect(screen.getByText('flood drainage water logging near Bennett University')).toBeInTheDocument();
    expect(screen.queryByText(/No report found with ID/i)).not.toBeInTheDocument();

    // Clear search and test explicit Report ID lookup
    fireEvent.click(screen.getByRole('button', { name: /Clear search/i }));
    fireEvent.change(searchInput, { target: { value: 'rpt_flood_1' } });
    fireEvent.click(screen.getByRole('button', { name: /Track \/ Search/i }));

    await waitFor(() => {
      expect(api.track).toHaveBeenCalledWith('rpt_flood_1');
    });
  });

  it('Item 6 (Mobile Shell): Renders mobile menu drawer toggle and downward Sign out menu', async () => {
    render(
      <MemoryRouter initialEntries={['/admin']}>
        <Routes>
          <Route element={<AdminShell />}>
            <Route path="/admin" element={<div>Overview Page</div>} />
          </Route>
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Overview Page')).toBeInTheDocument();
    });

    const toggleBtn = screen.getByRole('button', { name: /Open navigation menu/i });
    fireEvent.click(toggleBtn);
    expect(screen.getByRole('button', { name: /Close navigation menu/i })).toBeInTheDocument();
    expect(screen.getAllByText('Analytics').length).toBeGreaterThanOrEqual(1);

    const accountButtons = screen.getAllByRole('button', { name: /Account menu/i });
    fireEvent.click(accountButtons[0]);
    const signOutButtons = screen.getAllByRole('button', { name: /Sign out/i });
    fireEvent.click(signOutButtons[0]);
    expect(mockLogout).toHaveBeenCalledTimes(1);
  });

  it('Live Weightage, Persisted Admin Notes & Duplicate Address: renders 6-factor breakdown, calls addNote, and shows candidate address', async () => {
    // 1. ScoreBreakdown dual formula display
    const { rerender } = render(
      <ScoreBreakdown
        i={{
          score_breakdown: { S: 29.2, R: 10, T: 6.5, L: 13, E: 0, I: 5 },
        }}
      />
    );
    expect(screen.getByText(/0\.39S \+ 0\.20R \+ 0\.13T \+ 0\.13L \+ 0\.10E \+ 0\.05I/)).toBeInTheDocument();
    expect(screen.getByText(/Live image evidence \(I\)/)).toBeInTheDocument();

    rerender(
      <ScoreBreakdown
        i={{
          score_breakdown: { S: 30, R: 10, T: 0, L: 15, E: 0 },
        }}
      />
    );
    expect(screen.getByText(/0\.40S \+ 0\.20R \+ 0\.15T \+ 0\.15L \+ 0\.10E/)).toBeInTheDocument();

    // 2. Detail internal admin note calls api.addNote and keeps note persisted in response
    const detailInc = {
      ...SAMPLE_INCIDENTS[0],
      admin_reviews: [],
      photos: [],
    };
    const updatedInc = {
      ...detailInc,
      admin_reviews: [
        {
          id: 'rev_note1',
          decision: 'admin_note',
          notes: 'Barricade Main Gate tomorrow morning',
          reviewer_user_id: 'admin-uuid-0001',
          reviewed_at: new Date().toISOString(),
        },
      ],
    };
    (api.incident as any).mockResolvedValue(detailInc);
    (api.addNote as any).mockResolvedValue(updatedInc);

    render(
      <MemoryRouter initialEntries={['/admin/map/inc_open_urgent']}>
        <Routes>
          <Route path="/admin/map/:id" element={<Detail />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByLabelText('Add comment')).toBeInTheDocument();
    });
    fireEvent.change(screen.getByLabelText('Add comment'), {
      target: { value: 'Barricade Main Gate tomorrow morning' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Add Comment' }));

    await waitFor(() => {
      expect(api.addNote).toHaveBeenCalledWith('inc_open_urgent', 'Barricade Main Gate tomorrow morning');
      expect(screen.getAllByText(/Barricade Main Gate tomorrow morning/).length).toBeGreaterThanOrEqual(1);
    });

    // 3. DuplicatesModal displays candidate address from linked_reports AND never compares incident with its own primary report
    (api.incident as any).mockResolvedValueOnce({
      ...detailInc,
      summary_text: 'Primary road damage',
      address: 'NH-91 Service Road outside Gate 1',
      reports: [],
      linked_reports: [
        {
          id: 'rpt_cand2',
          description: 'Similar damage reported behind hostel',
          address: 'Inside Campus Hostel Road',
          latitude: 28.451,
          longitude: 77.5845,
          status: 'duplicate_pending_review',
          created_at: new Date('2026-11-30T01:06:00Z').toISOString(),
        },
        {
          // Even if backend somehow sent primary report out of order at idx 1, UI must NOT compare against itself
          id: 'rpt_p1',
          description: 'Primary road damage',
          address: 'NH-91 Service Road outside Gate 1',
          latitude: 28.4506,
          longitude: 77.5842,
          status: 'triaged',
          created_at: new Date('2026-11-30T01:02:00Z').toISOString(),
        },
      ],
    });

    render(<DuplicatesModal inc={detailInc} onClose={vi.fn()} onDone={vi.fn()} />);
    await waitFor(() => {
      expect(screen.getByText(/Inside Campus Hostel Road/)).toBeInTheDocument();
      expect(screen.queryByText(/CANDIDATE rpt_p1/)).not.toBeInTheDocument();
    });
  });

  it('Admin Detail Evidence: renders full playable 10s uploaded video player alongside keyframe photos', async () => {
    const videoInc = {
      ...SAMPLE_INCIDENTS[0],
      id: 'inc_video_99',
      photos: ['/uploads/rpt_vid_keyframe.jpg'],
      videos: ['/uploads/rpt_vid_clip.webm'],
      admin_reviews: [],
    };
    (api.incident as any).mockResolvedValue(videoInc);

    render(
      <MemoryRouter initialEntries={['/admin/map/inc_video_99']}>
        <Routes>
          <Route path="/admin/map/:id" element={<Detail />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Recorded Video (1)')).toBeInTheDocument();
    });

    const player = screen.getByLabelText('Citizen video evidence 1') as HTMLVideoElement;
    expect(player.tagName).toBe('VIDEO');
    expect(player.getAttribute('src')).toBe('/uploads/rpt_vid_clip.webm');
    expect(player.hasAttribute('controls')).toBe(true);
    expect(screen.getByRole('link', { name: 'Open video' })).toHaveAttribute('href', '/uploads/rpt_vid_clip.webm');
    expect(screen.getByText('Photos (1)')).toBeInTheDocument();
  });

  it('Citizen Track Video: displays playable 10s uploaded video player alongside keyframe photos', async () => {
    const trackedVideoReport = {
      id: 'rpt_track_vid1',
      description: 'Large garbage dump blocking residential lane.',
      category: 'garbage_sanitation',
      status: 'assigned',
      incident_status: 'assigned',
      address: 'Khushipura, Jhansi',
      created_at: new Date().toISOString(),
      photos: ['/uploads/rpt_track_keyframe.jpg'],
      videos: ['/uploads/rpt_track_clip.webm'],
    };
    (api.myComplaints as any).mockResolvedValue([trackedVideoReport]);
    (api.track as any).mockResolvedValue(trackedVideoReport);

    render(
      <MemoryRouter initialEntries={['/track/rpt_track_vid1']}>
        <Routes>
          <Route path="/track/:id" element={<Track />} />
        </Routes>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Uploaded Video (1)')).toBeInTheDocument();
    });

    const player = screen.getByLabelText('Uploaded video 1') as HTMLVideoElement;
    expect(player.tagName).toBe('VIDEO');
    expect(player.getAttribute('src')).toBe('/uploads/rpt_track_clip.webm');
    expect(player.hasAttribute('controls')).toBe(true);
    expect(screen.getByRole('link', { name: 'Open video' })).toHaveAttribute('href', '/uploads/rpt_track_clip.webm');
    expect(screen.getByText('Uploaded Photos (1)')).toBeInTheDocument();
  });
});
