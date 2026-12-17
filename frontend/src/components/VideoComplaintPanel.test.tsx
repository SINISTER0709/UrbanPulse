import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, act } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import Submit from '../pages/Submit';
import { api } from '../api/client';

vi.mock('./MapView', () => ({
  LocationPicker: ({ pos, readOnly }: any) => (
    <div data-testid="location-picker" data-readonly={String(Boolean(readOnly))} data-lat={pos[0]} data-lng={pos[1]} />
  ),
}));

vi.mock('./LocationSearch', () => ({
  default: () => <div data-testid="location-search" />,
}));

vi.mock('../api/client', () => ({
  api: {
    analyzeCategory: vi.fn(),
    analyzeEvidence: vi.fn(),
    submit: vi.fn(),
    submitVideo: vi.fn(),
  },
}));

describe('10-Second Live Video Complaint UI Tab', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    globalThis.fetch = vi.fn().mockResolvedValue({
      json: async () => ({ display_name: 'Knowledge Park II, Greater Noida' }),
    } as any);
    globalThis.URL.createObjectURL = vi.fn(() => 'blob:mock-video-url');
    globalThis.URL.revokeObjectURL = vi.fn();
    HTMLMediaElement.prototype.play = vi.fn().mockResolvedValue(undefined);

    Object.defineProperty(navigator, 'geolocation', {
      configurable: true,
      value: {
        getCurrentPosition: (ok: any) => ok({ coords: { latitude: 28.4506, longitude: 77.5842 } }),
      },
    });

    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: {
        getUserMedia: vi.fn().mockResolvedValue({
          getTracks: () => [{ stop: vi.fn() }],
        }),
      },
    });

    class FakeMediaRecorder {
      state = 'inactive';
      mimeType = 'video/webm';
      ondataavailable: ((e: any) => void) | null = null;
      onstop: (() => void) | null = null;
      static isTypeSupported = () => true;
      start() {
        this.state = 'recording';
        setTimeout(() => {
          this.ondataavailable?.({ data: new Blob(['mock-webm-bytes'], { type: 'video/webm' }) });
        }, 5);
      }
      stop() {
        this.state = 'inactive';
        this.onstop?.();
      }
    }
    (globalThis as any).MediaRecorder = FakeMediaRecorder;
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('shows only Open Camera initially, locks live GPS (readOnly), handles rerecord_required, and submits valid clip cleanly', async () => {
    (api.submitVideo as any)
      .mockResolvedValueOnce({
        status: 'rerecord_required',
        category: 'other',
        reasoning: 'Dark scene with no clear municipal issue.',
        message: 'No supported civic infrastructure issue was clearly detected. Please re-record.',
      })
      .mockResolvedValueOnce({
        status: 'triaged',
        report_id: 'rpt_vid_001',
        incident_id: 'inc_vid_001',
        category: 'road_damage',
        severity: 'High',
        generated_description: 'Deep pothole spanning the eastbound commuter lane.',
      });

    render(
      <MemoryRouter>
        <Submit />
      </MemoryRouter>
    );

    // Switch to Record 10s Video tab
    fireEvent.click(screen.getByRole('tab', { name: /Record 10s Video/i }));
    expect(screen.queryByPlaceholderText(/Large pothole outside ABC School/i)).not.toBeInTheDocument();

    // Only Open Camera is shown initially (no "Start 10s Recording" before opening camera)
    expect(screen.getByRole('button', { name: /Open Camera/i })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Start 10s Recording/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Start Recording/i })).not.toBeInTheDocument();

    // Location is strictly fixed via live GPS (readOnly=true, no LocationSearch)
    expect(screen.queryByTestId('location-search')).not.toBeInTheDocument();
    const mapPicker = screen.getByTestId('location-picker');
    expect(mapPicker.getAttribute('data-readonly')).toBe('true');

    // User opens camera first, then manually starts recording
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /Open Camera/i }));
    });
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /^Start Recording$/i })).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /^Start Recording$/i }));
    });
    await waitFor(() => {
      expect(screen.getByTestId('video-countdown')).toBeInTheDocument();
    });

    await act(async () => {
      await new Promise((r) => setTimeout(r, 20));
      fireEvent.click(screen.getByRole('button', { name: /Stop Recording/i }));
    });

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Submit Video Complaint/i })).toBeInTheDocument();
    });

    // Accept DPDP consent and submit first clip -> triggers rerecord_required alert
    fireEvent.click(screen.getByRole('checkbox'));
    fireEvent.click(screen.getByRole('button', { name: /Submit Video Complaint/i }));

    await waitFor(() => {
      expect(screen.getByText(/Re-record required/i)).toBeInTheDocument();
    });

    // Re-record opens live camera -> manually start & stop -> submit 201 summary screen
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /Re-record Video/i }));
    });
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /^Start Recording$/i })).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /^Start Recording$/i }));
    });
    await waitFor(() => {
      expect(screen.getByTestId('video-countdown')).toBeInTheDocument();
    });

    await act(async () => {
      await new Promise((r) => setTimeout(r, 20));
      fireEvent.click(screen.getByRole('button', { name: /Stop Recording/i }));
    });

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Submit Video Complaint/i })).toBeEnabled();
    });

    fireEvent.click(screen.getByRole('button', { name: /Submit Video Complaint/i }));

    await waitFor(() => {
      expect(screen.getByText('rpt_vid_001')).toBeInTheDocument();
    });
    expect(screen.getByText(/Road & Pavement Damage/i)).toBeInTheDocument();
    expect(screen.getByText(/Severity: High/i)).toBeInTheDocument();
    expect(screen.getByText(/Deep pothole spanning the eastbound commuter lane/i)).toBeInTheDocument();
  });
});
