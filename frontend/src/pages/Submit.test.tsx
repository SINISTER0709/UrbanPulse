import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, act } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import Submit from './Submit';
import { api } from '../api/client';

// Mock LocationPicker & LocationSearch cleanly so we can assert readOnly props
vi.mock('../components/MapView', () => ({
  LocationPicker: ({ pos, readOnly }: any) => (
    <div data-testid="location-picker" data-readonly={String(Boolean(readOnly))} data-lat={pos[0]} data-lng={pos[1]} />
  ),
}));

vi.mock('../components/LocationSearch', () => ({
  default: ({ onPick }: any) => (
    <div data-testid="location-search">
      <button type="button" onClick={() => onPick([28.5, 77.5])}>Mock Pick</button>
    </div>
  ),
}));

vi.mock('../api/client', () => ({
  api: {
    analyzeCategory: vi.fn(),
    analyzeEvidence: vi.fn(),
    submit: vi.fn(),
  },
}));

describe('Submit Citizen Portal Workflows (Phase 1, Scenario A & Scenario B)', () => {
  let mockTrackStop: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    vi.clearAllMocks();
    mockTrackStop = vi.fn();

    // Mock fetch for Nominatim reverse-geocode
    globalThis.fetch = vi.fn().mockResolvedValue({
      json: async () => ({ display_name: 'ABC School Road, Knowledge Park, Greater Noida' }),
    } as any);

    // Mock URL.createObjectURL
    globalThis.URL.createObjectURL = vi.fn(() => 'blob:mock-preview-url');

    // Mock canvas context & toBlob for camera frame capture
    HTMLCanvasElement.prototype.getContext = vi.fn(() => ({
      drawImage: vi.fn(),
    })) as any;
    HTMLCanvasElement.prototype.toBlob = vi.fn((cb: any) => {
      cb(new Blob(['fake-jpeg-data'], { type: 'image/jpeg' }));
    }) as any;
    HTMLMediaElement.prototype.play = vi.fn().mockResolvedValue(undefined);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  const setupGeolocationSuccess = (lat = 28.4506, lng = 77.5842) => {
    Object.defineProperty(navigator, 'geolocation', {
      configurable: true,
      value: {
        getCurrentPosition: vi.fn((success: any) => {
          success({ coords: { latitude: lat, longitude: lng } });
        }),
      },
    });
  };

  const setupCameraSuccess = () => {
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: {
        getUserMedia: vi.fn().mockResolvedValue({
          getTracks: () => [{ stop: mockTrackStop }],
        }),
      },
    });
  };

  const renderSubmit = () =>
    render(
      <MemoryRouter>
        <Submit />
      </MemoryRouter>
    );

  const openCameraAndSimulateReadyVideo = async () => {
    const openBtn = await screen.findByRole('button', { name: /Open Camera|Capture Another Image/i });
    fireEvent.click(openBtn);
    const videoEl = await waitFor(() => {
      const v = document.querySelector('video');
      expect(v).not.toBeNull();
      return v as HTMLVideoElement;
    });
    Object.defineProperty(videoEl, 'videoWidth', { configurable: true, value: 640 });
    Object.defineProperty(videoEl, 'videoHeight', { configurable: true, value: 480 });
    return videoEl;
  };

  // ==================== SCENARIO A LOCATION TESTS ====================

  it('Scenario A: shows clear error and retry button when location permission is denied (no silent fallback)', async () => {
    Object.defineProperty(navigator, 'geolocation', {
      configurable: true,
      value: {
        getCurrentPosition: vi.fn((_ok: any, err: any) => err({ code: 1 })),
      },
    });

    renderSubmit();
    fireEvent.click(screen.getByRole('radio', { name: /Yes, I am present here/i }));

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/permission was denied/i);
    });
    expect(screen.getByRole('button', { name: /Retry Live Location/i })).toBeInTheDocument();
    expect(screen.queryByTestId('location-picker')).toBeNull();
    expect(screen.queryByRole('button', { name: /Open Camera/i })).toBeNull();
  });

  it('Scenario A: shows clear error and retry when GPS is unavailable, then recovers on retry', async () => {
    let callCount = 0;
    Object.defineProperty(navigator, 'geolocation', {
      configurable: true,
      value: {
        getCurrentPosition: vi.fn((ok: any, err: any) => {
          callCount += 1;
          if (callCount === 1) err({ code: 2 });
          else ok({ coords: { latitude: 28.4506, longitude: 77.5842 } });
        }),
      },
    });

    renderSubmit();
    fireEvent.click(screen.getByRole('radio', { name: /Yes, I am present here/i }));

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/Unable to obtain your live GPS/i);
    });

    fireEvent.click(screen.getByRole('button', { name: /Retry Live Location/i }));

    const picker = await screen.findByTestId('location-picker');
    expect(picker.getAttribute('data-readonly')).toBe('true');
    expect(picker.getAttribute('data-lat')).toBe('28.4506');
    expect(screen.queryByTestId('location-search')).toBeNull();
    expect(document.querySelector('input[type="file"]')).toBeNull();
  });

  // ==================== SCENARIO A CAMERA ERRORS ====================

  it('Scenario A: handles camera permission denied and offers Retry Camera', async () => {
    setupGeolocationSuccess();
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: {
        getUserMedia: vi.fn().mockRejectedValue({ name: 'NotAllowedError' }),
      },
    });
    (api.analyzeCategory as any).mockResolvedValue({ category: 'road_damage', department: 'Public Works' });

    renderSubmit();
    fireEvent.change(screen.getByLabelText(/What is the problem/i), {
      target: { value: 'Large pothole outside ABC School' },
    });
    fireEvent.click(screen.getByRole('radio', { name: /Yes, I am present here/i }));

    const openBtn = await screen.findByRole('button', { name: /Open Camera/i });
    fireEvent.click(openBtn);

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/Camera permission was denied/i);
    });
    expect(screen.getByRole('button', { name: /Retry Camera/i })).toBeInTheDocument();
  });

  it('Scenario A: handles camera initialization failure (no hardware)', async () => {
    setupGeolocationSuccess();
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: {
        getUserMedia: vi.fn().mockRejectedValue({ name: 'NotFoundError' }),
      },
    });
    (api.analyzeCategory as any).mockResolvedValue({ category: 'road_damage', department: 'Public Works' });

    renderSubmit();
    fireEvent.change(screen.getByLabelText(/What is the problem/i), {
      target: { value: 'Large pothole outside ABC School' },
    });
    fireEvent.click(screen.getByRole('radio', { name: /Yes, I am present here/i }));

    fireEvent.click(await screen.findByRole('button', { name: /Open Camera/i }));

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/No camera hardware was detected/i);
    });
    expect(screen.getByRole('button', { name: /Retry Camera/i })).toBeInTheDocument();
  });

  // ==================== SCENARIO A NON-BLOCKING LLM & STEP 4 CASES ====================

  it('Scenario A Step 3 & Case 1: camera opens WITHOUT waiting for slow LLM; matching category validates & allows capturing multiple images & consent check', async () => {
    setupGeolocationSuccess();
    setupCameraSuccess();

    let resolveLlm!: (v: any) => void;
    (api.analyzeCategory as any).mockImplementation(
      () =>
        new Promise((res) => {
          resolveLlm = res;
        })
    );
    (api.analyzeEvidence as any).mockResolvedValue({
      verdict: 'Visual Match',
      detections: [{ label: 'pothole', confidence: 0.91 }],
      scoring_weight: 0.0,
    });
    (api.submit as any).mockResolvedValue({ report_id: 'rpt_a100', status: 'received_pending_ai' });

    renderSubmit();
    fireEvent.change(screen.getByLabelText(/What is the problem/i), {
      target: { value: 'Large pothole outside ABC School' },
    });
    fireEvent.click(screen.getByRole('radio', { name: /Yes, I am present here/i }));

    // Submit disabled without photo & consent
    const submitBtn = await screen.findByRole('button', { name: /Submit complaint/i });
    expect(submitBtn).toBeDisabled();

    // Open camera: video stream opens immediately BEFORE LLM promise resolves!
    await openCameraAndSimulateReadyVideo();
    expect(api.analyzeCategory).toHaveBeenCalledTimes(1);
    expect(screen.getByText(/Classifying description in background/i)).toBeInTheDocument();

    // Resolve background LLM while camera is open
    await act(async () => {
      resolveLlm({ category: 'road_damage', department: 'Public Works', fallback_used: false });
    });

    // Capture first photo
    fireEvent.click(screen.getByRole('button', { name: /Capture Image/i }));
    await waitFor(() => {
      expect(screen.getByRole('status')).toHaveTextContent('Image uploaded and validated successfully.');
    });

    // Capture second image (multiple images test)
    await openCameraAndSimulateReadyVideo();
    fireEvent.click(screen.getByRole('button', { name: /Capture Image/i }));
    await waitFor(() => {
      expect(screen.getByText('2/3 validated')).toBeInTheDocument();
    });

    // Still disabled without consent checkbox!
    expect(screen.getByRole('button', { name: /Submit complaint/i })).toBeDisabled();

    // Accept consent and submit
    fireEvent.click(screen.getByRole('checkbox'));
    expect(screen.getByRole('button', { name: /Submit complaint/i })).not.toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: /Submit complaint/i }));

    await waitFor(() => {
      expect(screen.getByText('rpt_a100')).toBeInTheDocument();
    });
    const sentFd: FormData = (api.submit as any).mock.calls[0][0];
    expect(sentFd.get('presence_mode')).toBe('present');
    expect(sentFd.getAll('photos').length).toBe(2);
  });

  it('Scenario A Step 4 Case 2: rejects mismatched image and prevents submission until valid photo captured', async () => {
    setupGeolocationSuccess();
    setupCameraSuccess();
    (api.analyzeCategory as any).mockResolvedValue({ category: 'road_damage', department: 'Public Works' });
    (api.analyzeEvidence as any).mockResolvedValue({
      verdict: 'Mismatch',
      detections: [{ label: 'litter', confidence: 0.89 }],
      scoring_weight: 0.0,
    });

    renderSubmit();
    fireEvent.change(screen.getByLabelText(/What is the problem/i), {
      target: { value: 'Large pothole outside ABC School' },
    });
    fireEvent.click(screen.getByRole('radio', { name: /Yes, I am present here/i }));

    await openCameraAndSimulateReadyVideo();
    fireEvent.click(screen.getByRole('button', { name: /Capture Image/i }));

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/does not match the reported complaint/i);
    });
    expect(screen.getByRole('button', { name: /Capture Another Image/i })).toBeInTheDocument();
    expect(screen.getByText('0/3 validated')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('checkbox'));
    expect(screen.getByRole('button', { name: /Submit complaint/i })).toBeDisabled();
  });

  it('Scenario A Step 4 Case 3: LLM classifies as Other -> still runs YOLO, bypasses mismatch rejection and accepts directly', async () => {
    setupGeolocationSuccess();
    setupCameraSuccess();
    (api.analyzeCategory as any).mockResolvedValue({ category: 'other', department: 'General Administration' });
    (api.analyzeEvidence as any).mockResolvedValue({
      verdict: 'Inconclusive',
      detections: [],
      scoring_weight: 0.0,
    });

    renderSubmit();
    fireEvent.change(screen.getByLabelText(/What is the problem/i), {
      target: { value: 'Stray cattle blocking narrow residential alley' },
    });
    fireEvent.click(screen.getByRole('radio', { name: /Yes, I am present here/i }));

    await openCameraAndSimulateReadyVideo();
    fireEvent.click(screen.getByRole('button', { name: /Capture Image/i }));

    await waitFor(() => {
      expect(api.analyzeEvidence).toHaveBeenCalledTimes(1);
      expect(screen.getByRole('status')).toHaveTextContent('Image uploaded and validated successfully.');
    });
    expect(screen.getByText('1/3 validated')).toBeInTheDocument();
  });

  it('Scenario A Error Safety: does NOT accept image when YOLO detection fails (offers retry)', async () => {
    setupGeolocationSuccess();
    setupCameraSuccess();
    (api.analyzeCategory as any).mockResolvedValue({ category: 'other', department: 'General Administration' });
    (api.analyzeEvidence as any).mockRejectedValue({
      response: { status: 503, data: { detail: 'YOLO image detection service unavailable.' } },
    });

    renderSubmit();
    fireEvent.change(screen.getByLabelText(/What is the problem/i), {
      target: { value: 'Stray cattle issue' },
    });
    fireEvent.click(screen.getByRole('radio', { name: /Yes, I am present here/i }));

    await openCameraAndSimulateReadyVideo();
    fireEvent.click(screen.getByRole('button', { name: /Capture Image/i }));

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/YOLO image detection service unavailable/i);
    });
    // Must NOT accept even when LLM was 'other'!
    expect(screen.getByText('0/3 validated')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Retry Validation/i })).toBeInTheDocument();
  });

  it('Scenario A Error Safety: does NOT accept image when LLM classification fails (offers retry)', async () => {
    setupGeolocationSuccess();
    setupCameraSuccess();
    (api.analyzeCategory as any).mockRejectedValue({
      response: { status: 503, data: { detail: 'LLM service error' } },
    });

    renderSubmit();
    fireEvent.change(screen.getByLabelText(/What is the problem/i), {
      target: { value: 'Something urgent on road' },
    });
    fireEvent.click(screen.getByRole('radio', { name: /Yes, I am present here/i }));

    await openCameraAndSimulateReadyVideo();
    fireEvent.click(screen.getByRole('button', { name: /Capture Image/i }));

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/LLM service error/i);
    });
    expect(api.analyzeEvidence).not.toHaveBeenCalled();
    expect(screen.getByText('0/3 validated')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Retry Validation/i })).toBeInTheDocument();
  });

  // ==================== SCENARIO B PRESERVED WORKFLOW & 30MB ====================

  it('Scenario B: preserves manual search/pin, rejects >30MB upload, accepts valid optional upload, and allows submitting without photo while skipping AI checks', async () => {
    (api.submit as any).mockResolvedValue({ report_id: 'rpt_b200', status: 'received_pending_ai' });

    renderSubmit();
    fireEvent.change(screen.getByLabelText(/What is the problem/i), {
      target: { value: 'Flickering streetlight near central park' },
    });
    fireEvent.click(screen.getByRole('radio', { name: /No, I am not present/i }));

    expect(screen.getByTestId('location-search')).toBeInTheDocument();
    const picker = screen.getByTestId('location-picker');
    expect(picker.getAttribute('data-readonly')).toBe('false');

    // Test > 30 MB image upload rejection
    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    expect(fileInput).not.toBeNull();
    const oversizedFile = new File(['x'], 'too_big.jpg', { type: 'image/jpeg' });
    Object.defineProperty(oversizedFile, 'size', { value: 31 * 1024 * 1024 });
    fireEvent.change(fileInput, { target: { files: [oversizedFile] } });

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/exceeds the maximum allowed size of 30 MB/i);
    });

    // Test valid <= 30 MB image upload (e.g., 20 MB) is accepted without triggering AI checks
    const validLargeFile = new File(['x'], 'valid_large.jpg', { type: 'image/jpeg' });
    Object.defineProperty(validLargeFile, 'size', { value: 20 * 1024 * 1024 });
    fireEvent.change(fileInput, { target: { files: [validLargeFile] } });
    await waitFor(() => {
      expect(screen.getByText('1/3 selected')).toBeInTheDocument();
    });
    expect(api.analyzeCategory).not.toHaveBeenCalled();
    expect(api.analyzeEvidence).not.toHaveBeenCalled();

    // Remove the optional photo to also test submitting without an image in Scenario B
    fireEvent.click(screen.getByTitle('Remove photo'));
    expect(screen.getByText('0/3 selected')).toBeInTheDocument();

    // Requires consent checkbox before submitting
    const submitBtn = screen.getByRole('button', { name: /Submit complaint/i });
    expect(submitBtn).toBeDisabled();
    fireEvent.click(screen.getByRole('checkbox'));
    expect(submitBtn).not.toBeDisabled();

    fireEvent.click(submitBtn);
    await waitFor(() => {
      expect(screen.getByText('rpt_b200')).toBeInTheDocument();
    });

    const sentFd: FormData = (api.submit as any).mock.calls[0][0];
    expect(sentFd.get('presence_mode')).toBe('absent');
    expect(sentFd.getAll('photos').length).toBe(0);
    expect(api.analyzeCategory).not.toHaveBeenCalled();
    expect(api.analyzeEvidence).not.toHaveBeenCalled();
  });

  // ==================== TRACK C UPDATED MULTI-GATE VALIDATION ====================

  it('Track C Updated: rejects Gate 2 quality Retry and Gate 1 authenticity Flag even when category is other', async () => {
    setupGeolocationSuccess();
    setupCameraSuccess();
    (api.analyzeCategory as any).mockResolvedValue({ category: 'other', department: 'General Administration' });

    // Gate 2 blurry / quality failure -> action: 'Retry'
    (api.analyzeEvidence as any).mockResolvedValueOnce({
      action: 'Retry',
      verdict: 'Inconclusive',
      detections: [],
      reasons: ['blurry_image (sharpness=14.2)'],
      gates: {
        authenticity: { passed: true, flags: [] },
        quality: { passed: false, issues: ['blurry_image (sharpness=14.2)'] },
      },
      scoring_weight: 0.0,
    });

    renderSubmit();
    fireEvent.change(screen.getByLabelText(/What is the problem/i), {
      target: { value: 'Fallen tree blocking footway outside park' },
    });
    fireEvent.click(screen.getByRole('radio', { name: /Yes, I am present here/i }));

    await openCameraAndSimulateReadyVideo();
    fireEvent.click(screen.getByRole('button', { name: /Capture Image/i }));

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/photo is too blurry/i);
    });
    expect(api.analyzeEvidence).toHaveBeenCalledWith(
      expect.any(File),
      'other',
      expect.objectContaining({ strict: true, presenceMode: 'present' })
    );
    expect(screen.getByText('0/3 validated')).toBeInTheDocument();

    // Gate 1 screen capture failure -> authenticity.passed: false -> must NOT accept even for 'other'
    (api.analyzeEvidence as any).mockResolvedValueOnce({
      action: 'Flag',
      verdict: 'Inconclusive',
      detections: [],
      reasons: ['screen_capture_detected (cell phone, conf=0.85)'],
      gates: {
        authenticity: { passed: false, flags: ['screen_capture_detected (cell phone, conf=0.85)'] },
        quality: { passed: true, issues: [] },
      },
      scoring_weight: 0.0,
    });

    fireEvent.click(screen.getByRole('button', { name: /Retry Validation/i }));
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/authenticity check/i);
    });
    expect(screen.getByText('0/3 validated')).toBeInTheDocument();
  });

  it('Diagnostic Breakdown: shows LLM category, YOLO detection, and blur/authenticity status on Inconclusive and Mismatch rejections', async () => {
    setupGeolocationSuccess();
    setupCameraSuccess();
    (api.analyzeCategory as any).mockResolvedValue({
      category: 'garbage_sanitation',
      department: 'Sanitation & Waste Management',
    });

    // 1. Inconclusive (clarity & authenticity passed, YOLO detected nothing)
    (api.analyzeEvidence as any).mockResolvedValueOnce({
      action: 'Flag',
      verdict: 'Inconclusive',
      detections: [],
      reasons: [],
      gates: {
        authenticity: { passed: true, flags: [], metrics: { moire_score: 1.4 } },
        quality: { passed: true, issues: [], metrics: { sharpness: 145.2 } },
        integrity: { passed: true, flags: [] },
      },
      scoring_weight: 0.0,
    });

    renderSubmit();
    fireEvent.change(screen.getByLabelText(/What is the problem/i), {
      target: { value: 'food thrown near student hostel very bad breath aqi is getting high' },
    });
    fireEvent.click(screen.getByRole('radio', { name: /Yes, I am present here/i }));

    await openCameraAndSimulateReadyVideo();
    fireEvent.click(screen.getByRole('button', { name: /Capture Image/i }));

    const alertBox = await screen.findByRole('alert');
    expect(alertBox).toHaveTextContent(/not because of blur or an authenticity issue/i);
    expect(alertBox).toHaveTextContent(/LLM detected \(complaint text\):\s*Garbage & Sanitation/i);
    expect(alertBox).toHaveTextContent(/YOLO detected \(photo\):\s*None/i);
    expect(alertBox).toHaveTextContent(/Clarity \/ Blur:\s*Passed \(not blurry, sharpness 145\.2\)/i);
    expect(alertBox).toHaveTextContent(/Authenticity:\s*Passed/i);
    expect(screen.getByText('0/3 validated')).toBeInTheDocument();

    // 2. Mismatch (YOLO detected pothole while LLM detected Garbage & Sanitation)
    (api.analyzeEvidence as any).mockResolvedValueOnce({
      action: 'Flag',
      verdict: 'Mismatch',
      detections: [{ label: 'pothole', confidence: 0.87 }],
      reasons: [],
      gates: {
        authenticity: { passed: true, flags: [] },
        quality: { passed: true, issues: [], metrics: { sharpness: 210.0 } },
        integrity: { passed: true, flags: [] },
      },
      scoring_weight: 0.0,
    });

    fireEvent.click(screen.getByRole('button', { name: 'Capture Another Image' }));
    const videoEl2 = await waitFor(() => {
      const v = document.querySelector('video');
      expect(v).not.toBeNull();
      return v as HTMLVideoElement;
    });
    Object.defineProperty(videoEl2, 'videoWidth', { configurable: true, value: 640 });
    Object.defineProperty(videoEl2, 'videoHeight', { configurable: true, value: 480 });
    fireEvent.click(screen.getByRole('button', { name: /Capture Image/i }));

    const mismatchAlert = await screen.findByRole('alert');
    expect(mismatchAlert).toHaveTextContent(/does not match the reported complaint/i);
    expect(mismatchAlert).toHaveTextContent(/LLM detected \(complaint text\):\s*Garbage & Sanitation/i);
    expect(mismatchAlert).toHaveTextContent(/YOLO detected \(photo\):\s*pothole \(87% — Road & Pavement Damage\)/i);
    expect(mismatchAlert).toHaveTextContent(/Clarity \/ Blur:\s*Passed/i);
    expect(mismatchAlert).toHaveTextContent(/Authenticity:\s*Passed/i);

    // 3. Blurry image failure also displays clear blur breakdown
    (api.analyzeEvidence as any).mockResolvedValueOnce({
      action: 'Retry',
      verdict: 'Inconclusive',
      detections: [],
      reasons: ['blurry_image (sharpness=18.5)'],
      gates: {
        authenticity: { passed: true, flags: [] },
        quality: { passed: false, issues: ['blurry_image (sharpness=18.5)'], metrics: { sharpness: 18.5 } },
      },
      scoring_weight: 0.0,
    });

    fireEvent.click(screen.getByRole('button', { name: 'Capture Another Image' }));
    const videoEl3 = await waitFor(() => {
      const v = document.querySelector('video');
      expect(v).not.toBeNull();
      return v as HTMLVideoElement;
    });
    Object.defineProperty(videoEl3, 'videoWidth', { configurable: true, value: 640 });
    Object.defineProperty(videoEl3, 'videoHeight', { configurable: true, value: 480 });
    fireEvent.click(screen.getByRole('button', { name: /Capture Image/i }));

    const blurAlert = await screen.findByRole('alert');
    expect(blurAlert).toHaveTextContent(/Why not accepted:\s*Blur \/ image quality issue/i);
    expect(blurAlert).toHaveTextContent(/LLM detected \(complaint text\):\s*Garbage & Sanitation/i);
    expect(blurAlert).toHaveTextContent(/Clarity \/ Blur:\s*Failed/i);
    expect(blurAlert).toHaveTextContent(/Authenticity:\s*Passed/i);
  });
});
