import { useState, useEffect, useRef } from 'react';
import { Link } from 'react-router-dom';
import {
  LocateFixed,
  ImagePlus,
  CheckCircle2,
  Copy,
  X,
  MapPin,
  Camera,
  Lock,
  RefreshCw,
  AlertTriangle,
  Loader2,
  ShieldCheck,
  Navigation,
  Video,
} from 'lucide-react';
import LocationSearch from '../components/LocationSearch';
import { LocationPicker } from '../components/MapView';
import VideoComplaintPanel from '../components/VideoComplaintPanel';
import { api } from '../api/client';
import { CATEGORIES, CATEGORY_LABELS, DEFAULT_CENTER } from '../types/urbanpulse';

const MAX_UPLOAD_SIZE_MB = 30;
const MAX_UPLOAD_BYTES = MAX_UPLOAD_SIZE_MB * 1024 * 1024;
const ALLOWED_IMAGE_TYPES = ['image/jpeg', 'image/jpg', 'image/png', 'image/webp'];
const ALLOWED_IMAGE_EXT = /\.(jpe?g|png|webp)$/i;

function validateImageFile(file: File): string | null {
  const mime = (file.type || '').toLowerCase();
  if (!ALLOWED_IMAGE_EXT.test(file.name) && !ALLOWED_IMAGE_TYPES.includes(mime)) {
    return `Unsupported file format for "${file.name}". Allowed types: JPG, JPEG, PNG, WEBP.`;
  }
  if (file.size > MAX_UPLOAD_BYTES) {
    const sizeMb = (file.size / (1024 * 1024)).toFixed(1);
    return `File "${file.name}" (${sizeMb} MB) exceeds the maximum allowed size of ${MAX_UPLOAD_SIZE_MB} MB.`;
  }
  return null;
}

type PresenceMode = 'present' | 'absent' | null;

const YOLO_LABEL_TO_CATEGORY: Record<string, keyof typeof CATEGORY_LABELS> = {
  pothole: 'road_damage',
  litter: 'garbage_sanitation',
  streetlight: 'streetlight_electrical',
  water_leak: 'water_supply',
  flooding: 'drainage_flooding',
};

interface ValidatedCapture {
  file: File;
  previewUrl: string;
  category: string;
  verdict: string;
}

interface ValidationDiagnostic {
  why: string;
  llmDetected: string;
  yoloDetected: string;
  checksSummary: string;
}

export default function Submit() {
  const [complaintMode, setComplaintMode] = useState<'photo_text' | 'video_10s'>('photo_text');
  const [videoAddress, setVideoAddress] = useState('');
  const [text, setText] = useState('');
  const [presence, setPresence] = useState<PresenceMode>(null);

  // Scenario A: Live GPS state (locked & non-editable, NO default fallback)
  const [livePos, setLivePos] = useState<[number, number] | null>(null);
  const [liveAddress, setLiveAddress] = useState('');
  const [gpsLoading, setGpsLoading] = useState(false);
  const [gpsError, setGpsError] = useState('');
  const [liveGeoLoading, setLiveGeoLoading] = useState(false);

  // Scenario A: Camera + WebRTC stream
  const [cameraOpen, setCameraOpen] = useState(false);
  const [cameraLoading, setCameraLoading] = useState(false);
  const [cameraError, setCameraError] = useState('');
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);

  // Scenario A: Background LLM classification cache & in-flight promise
  const [llmState, setLlmState] = useState<'idle' | 'loading' | 'ready' | 'error'>('idle');
  const [llmCategory, setLlmCategory] = useState<string | null>(null);
  const llmResultRef = useRef<{ text: string; category: string; department: string } | null>(null);
  const llmPromiseRef = useRef<{ text: string; promise: Promise<{ category: string; department: string }> } | null>(null);

  // Scenario A: Captured & Validated images
  const [capturedPhotos, setCapturedPhotos] = useState<ValidatedCapture[]>([]);
  const [pendingCapture, setPendingCapture] = useState<{ file: File; previewUrl: string } | null>(null);
  const [validating, setValidating] = useState(false);
  const [validationMsg, setValidationMsg] = useState('');
  const [validationErr, setValidationErr] = useState('');
  const [validationDetails, setValidationDetails] = useState<ValidationDiagnostic | null>(null);
  const [isMismatchRejection, setIsMismatchRejection] = useState(false);

  // Scenario B: Manual location & optional gallery upload (preserved workflow)
  const [manualPos, setManualPos] = useState<[number, number]>(DEFAULT_CENTER);
  const [manualAddress, setManualAddress] = useState('');
  const [manualGeoLoading, setManualGeoLoading] = useState(false);
  const [manualPhotos, setManualPhotos] = useState<File[]>([]);

  // Shared consent & submission state
  const [ok, setOk] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const [done, setDone] = useState<any>(null);
  const [copied, setCopied] = useState(false);

  // Reverse-geocode Scenario B manual location when changed
  useEffect(() => {
    if (presence !== 'absent') return;
    let active = true;
    setManualGeoLoading(true);
    fetch(`https://nominatim.openstreetmap.org/reverse?format=json&lat=${manualPos[0]}&lon=${manualPos[1]}`)
      .then((res) => res.json())
      .then((data) => {
        if (active && data?.display_name) setManualAddress(data.display_name);
      })
      .catch(() => {})
      .finally(() => {
        if (active) setManualGeoLoading(false);
      });
    return () => {
      active = false;
    };
  }, [manualPos[0], manualPos[1], presence]);

  // Reverse-geocode Scenario A live GPS location when fetched
  useEffect(() => {
    if (!livePos) return;
    let active = true;
    setLiveGeoLoading(true);
    fetch(`https://nominatim.openstreetmap.org/reverse?format=json&lat=${livePos[0]}&lon=${livePos[1]}`)
      .then((res) => res.json())
      .then((data) => {
        if (active && data?.display_name) setLiveAddress(data.display_name);
      })
      .catch(() => {})
      .finally(() => {
        if (active) setLiveGeoLoading(false);
      });
    return () => {
      active = false;
    };
  }, [livePos?.[0], livePos?.[1]]);

  // Attach active MediaStream when video element renders
  useEffect(() => {
    if (cameraOpen && streamRef.current && videoRef.current) {
      videoRef.current.srcObject = streamRef.current;
      videoRef.current.play().catch(() => {});
    }
  }, [cameraOpen]);

  // Stop camera stream cleanly on unmount
  const stopCamera = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    setCameraOpen(false);
    setCameraLoading(false);
  };

  useEffect(() => {
    return () => {
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((track) => track.stop());
      }
    };
  }, []);

  // Invalidate cached LLM classification if description changes meaningfully
  const handleDescriptionChange = (val: string) => {
    setText(val);
    const trimmed = val.trim();
    if (llmResultRef.current && llmResultRef.current.text !== trimmed) {
      llmResultRef.current = null;
      llmPromiseRef.current = null;
      setLlmState('idle');
      setLlmCategory(null);
    }
  };

  // Scenario A Step 1: Strictly fetch browser/device live GPS without silent fallback
  const fetchLiveGps = () => {
    setGpsError('');
    setLivePos(null);
    setLiveAddress('');
    if (!navigator.geolocation) {
      setGpsError('Geolocation is not supported by this browser/device. Please use a device with GPS support.');
      return;
    }
    setGpsLoading(true);
    navigator.geolocation.getCurrentPosition(
      (p) => {
        setLivePos([p.coords.latitude, p.coords.longitude]);
        setGpsLoading(false);
        setGpsError('');
      },
      (geoErr) => {
        setGpsLoading(false);
        setLivePos(null);
        if (geoErr.code === 1) {
          setGpsError('Location permission was denied. Please enable location access in your browser settings and retry.');
        } else if (geoErr.code === 3) {
          setGpsError('Timed out while obtaining your live GPS location. Move to an open area or check GPS and retry.');
        } else {
          setGpsError('Unable to obtain your live GPS coordinates. Ensure device location services are turned on and retry.');
        }
      },
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }
    );
  };

  const selectPresence = (mode: 'present' | 'absent') => {
    setErr('');
    setPresence(mode);
    if (mode === 'present') {
      setManualPhotos([]);
      setCameraError('');
      setValidationErr('');
      setValidationDetails(null);
      setValidationMsg('');
      fetchLiveGps();
    } else {
      stopCamera();
      setGpsError('');
      setCameraError('');
      setPendingCapture(null);
      setValidationErr('');
      setValidationDetails(null);
      setValidationMsg('');
    }
  };

  // Scenario A Step 3: Non-blocking background LLM classification
  const startBackgroundLlm = (descText: string): Promise<{ category: string; department: string }> => {
    if (llmResultRef.current && llmResultRef.current.text === descText) {
      setLlmState('ready');
      setLlmCategory(llmResultRef.current.category);
      return Promise.resolve(llmResultRef.current);
    }
    if (llmPromiseRef.current && llmPromiseRef.current.text === descText) {
      return llmPromiseRef.current.promise;
    }

    setLlmState('loading');
    const promise = api
      .analyzeCategory(descText)
      .then((res: any) => {
        const cat = String(res?.category || '').trim().toLowerCase();
        if (!cat || !(CATEGORIES as readonly string[]).includes(cat)) {
          throw new Error('Invalid classification category received from AI service.');
        }
        const result = {
          text: descText,
          category: cat,
          department: res?.department || 'General Administration',
        };
        if (text.trim() === descText || !llmResultRef.current) {
          llmResultRef.current = result;
          setLlmCategory(cat);
          setLlmState('ready');
        }
        return result;
      })
      .catch((error: any) => {
        llmPromiseRef.current = null;
        setLlmState('error');
        setLlmCategory(null);
        throw error;
      });

    llmPromiseRef.current = { text: descText, promise };
    return promise;
  };

  // Scenario A Step 2 & 3: Open camera immediately AND trigger LLM in background
  const handleOpenCamera = async () => {
    const trimmed = text.trim();
    if (trimmed.length < 5) {
      setCameraError('Please enter your complaint description (at least 5 characters) before opening the camera.');
      return;
    }

    setCameraError('');
    setValidationErr('');
    setValidationDetails(null);
    setValidationMsg('');
    setIsMismatchRejection(false);
    setPendingCapture(null);

    // Trigger LLM classification asynchronously in background WITHOUT awaiting!
    startBackgroundLlm(trimmed).catch(() => {});

    // Immediately initialize camera stream
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setCameraError('Camera access is not supported in this browser/context (requires HTTPS or localhost).');
      return;
    }

    setCameraLoading(true);
    try {
      stopCamera();
      setCameraLoading(true);
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'environment' }, width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: false,
      });
      streamRef.current = stream;
      setCameraOpen(true);
      setCameraLoading(false);
    } catch (camErr: any) {
      setCameraLoading(false);
      setCameraOpen(false);
      const name = camErr?.name || '';
      if (name === 'NotAllowedError' || name === 'PermissionDeniedError' || name === 'SecurityError') {
        setCameraError('Camera permission was denied. Please allow camera access in your browser and click Retry Camera.');
      } else if (name === 'NotFoundError' || name === 'DevicesNotFoundError') {
        setCameraError('No camera hardware was detected on this device. Connect a camera and click Retry Camera.');
      } else {
        setCameraError('Camera failed to initialize. Ensure no other app is using the camera and click Retry Camera.');
      }
    }
  };

  function formatGateReasons(reasons: string[] = []): string {
    return reasons
      .map((r) => {
        if (r.startsWith('blurry_image')) return 'photo is too blurry (hold the camera steady)';
        if (r.startsWith('too_dark')) return 'photo is too dark (move to better lighting)';
        if (r.startsWith('overexposed')) return 'photo is too bright / washed out';
        if (r.startsWith('low_resolution')) return 'resolution is too low (minimum 360px required)';
        if (r.startsWith('low_visibility')) return 'image contrast is too low to see details clearly';
        if (r.startsWith('incident_too_small')) return 'the issue appears too small or far away (move closer)';
        if (r.startsWith('screen_capture_detected')) return 'photo appears to be taken of a phone/laptop/TV screen';
        if (r.startsWith('indoor_non_civic_object')) return 'photo shows indoor/household objects rather than a civic street issue';
        if (r.startsWith('closeup_person_in_frame')) return 'a close-up person covers too much of the photo';
        if (r.startsWith('backlit_screen_rectangle_detected')) return 'backlit digital screen / bezel detected in the photo';
        if (r.startsWith('screen_letterbox_bezel_detected')) return 'dark screen bezel / letterbox bands detected';
        if (r.startsWith('screen_or_printed_frame_detected')) return 'screen bezel or printed photo frame detected';
        if (r.startsWith('face_or_selfie_detected')) return 'close-up face or selfie detected in frame';
        if (r.startsWith('screen_or_print_spoof_detected')) return 'image flagged by anti-spoof screen/print classifier';
        if (r.startsWith('desktop_environment_detected')) return 'desktop/keyboard/mouse setup detected in frame';
        if (r.startsWith('screen_moire_pattern')) return 'screen pixel grid / display moire pattern detected';
        if (r.startsWith('printed_photo_border')) return 'photo appears to be captured from a printed picture';
        if (r.startsWith('edited_image_software')) return 'image metadata shows editing or screenshot software';
        if (r.startsWith('duplicate_photo_reused')) return 'this photo appears identical to an already submitted image';
        if (r.startsWith('stale_photo_timestamp')) return 'photo timestamp is older than 24 hours';
        return r.replace(/_/g, ' ');
      })
      .join('; ');
  }

  function formatYoloDetections(detections: Array<{ label: string; confidence?: number }> = []): string {
    if (!detections.length) return '';
    return detections
      .slice(0, 3)
      .map((d) => {
        const mappedCat = YOLO_LABEL_TO_CATEGORY[d.label];
        const mappedLabel = mappedCat ? CATEGORY_LABELS[mappedCat] : null;
        const pct = typeof d.confidence === 'number' ? `${Math.round(d.confidence * 100)}%` : '';
        const rawName = d.label.replace(/_/g, ' ');
        if (mappedLabel && pct) return `${rawName} (${pct} — ${mappedLabel})`;
        if (mappedLabel) return `${rawName} (${mappedLabel})`;
        if (pct) return `${rawName} (${pct})`;
        return rawName;
      })
      .join(', ');
  }

  // Scenario A Step 4: Run Track C Multi-Gate Verification + YOLO + LLM Category Verification
  const runValidation = async (file: File, previewUrl: string) => {
    setValidating(true);
    setValidationErr('');
    setValidationDetails(null);
    setValidationMsg('');
    setIsMismatchRejection(false);

    let llmRes: { category: string; department: string };
    try {
      const trimmed = text.trim();
      llmRes = await startBackgroundLlm(trimmed);
    } catch (llmErr: any) {
      setValidating(false);
      setValidationErr(
        llmErr?.response?.data?.detail ||
          'Failed to classify the complaint description. Please retry validation.'
      );
      return;
    }

    let yoloRes: any;
    try {
      yoloRes = await api.analyzeEvidence(file, llmRes.category, {
        strict: true,
        presenceMode: 'present',
        submittedAt: new Date().toISOString(),
      });
    } catch (e: any) {
      setValidating(false);
      const detail = e?.response?.data?.detail;
      setValidationErr(
        typeof detail === 'string'
          ? detail
          : 'YOLO image detection failed. Please retry validation or capture another photo.'
      );
      return;
    }

    setValidating(false);

    const authGate = yoloRes?.gates?.authenticity;
    const qualityGate = yoloRes?.gates?.quality;
    const integrityGate = yoloRes?.gates?.integrity;
    const rawReasons: string[] = Array.isArray(yoloRes?.reasons) ? yoloRes.reasons : [];
    const detections: Array<{ label: string; confidence?: number }> = Array.isArray(yoloRes?.detections)
      ? yoloRes.detections
      : [];
    const expectedLabel =
      CATEGORY_LABELS[llmRes.category as keyof typeof CATEGORY_LABELS] || llmRes.category;
    const detectedSummary = formatYoloDetections(detections);
    const yoloDisplay =
      detectedSummary || 'None (no pothole, litter, streetlight, water leak, or flooding detected)';

    const sharpnessNote =
      qualityGate?.metrics?.sharpness !== undefined
        ? `, sharpness ${qualityGate.metrics.sharpness}`
        : '';
    const clarityStatus =
      qualityGate?.passed === false
        ? `Failed (${formatGateReasons(qualityGate.issues || rawReasons) || 'quality check failed'})`
        : `Passed (not blurry${sharpnessNote})`;
    const authStatus =
      authGate?.passed === false
        ? `Failed (${formatGateReasons(authGate.flags || rawReasons) || 'authenticity check failed'})`
        : 'Passed (not screen or printed photo)';
    const integrityStatus =
      integrityGate?.passed === false
        ? `Failed (${formatGateReasons(integrityGate.flags || rawReasons) || 'integrity check failed'})`
        : integrityGate?.passed === true
          ? 'Passed (fresh, unique photo)'
          : null;
    const checksSummary = [
      `Clarity / Blur: ${clarityStatus}`,
      `Authenticity: ${authStatus}`,
      ...(integrityStatus ? [`Integrity: ${integrityStatus}`] : []),
    ].join(' · ');

    // Gate 1: Reject screen photos, printed photos, or edited screenshots (never bypassed)
    if (authGate && authGate.passed === false) {
      const authReason = formatGateReasons(authGate.flags || rawReasons);
      setValidationDetails({
        why: `Authenticity issue — ${authReason || 'photo flagged as non-authentic'}`,
        llmDetected: expectedLabel,
        yoloDetected: yoloDisplay,
        checksSummary,
      });
      setValidationErr(
        `Photo rejected by authenticity check (${authReason}). Please capture a genuine live photo directly at the site.`
      );
      return;
    }

    // Gate 2 & 2b: Quality (blur / darkness / low-res) or incident too tiny -> prompt retake
    if (yoloRes?.action === 'Retry' || (qualityGate && qualityGate.passed === false)) {
      const issueList = rawReasons.length ? rawReasons : qualityGate?.issues || [];
      const isTooSmall = issueList.some((r) => r.startsWith('incident_too_small'));
      const issueText = formatGateReasons(issueList);
      if (isTooSmall) {
        setValidationDetails({
          why: 'Clarity and authenticity passed, but the detected issue is too small/far away in the frame',
          llmDetected: expectedLabel,
          yoloDetected: yoloDisplay,
          checksSummary: `${checksSummary} · Subject size: Too small (<1% of frame)`,
        });
        setValidationErr(
          `Image clarity and authenticity passed, but ${issueText || 'the issue appears too small or far away'}. Please move closer and capture another photo.`
        );
      } else {
        setValidationDetails({
          why: `Blur / image quality issue — ${issueText || 'image unclear'}`,
          llmDetected: expectedLabel,
          yoloDetected: 'Not run (stopped at quality check before YOLO detection)',
          checksSummary,
        });
        setValidationErr(
          `Photo quality issue (not accepted due to blur/lighting/clarity): ${issueText || 'image unclear'}. Please retake a clearer, closer photo.`
        );
      }
      return;
    }

    // Gate 5: Integrity (duplicate hash or stale EXIF timestamp)
    if (integrityGate && integrityGate.passed === false) {
      const integrityReason = formatGateReasons(integrityGate.flags || rawReasons);
      setValidationDetails({
        why: `Integrity issue — ${integrityReason || 'duplicate or stale photo'}`,
        llmDetected: expectedLabel,
        yoloDetected: yoloDisplay,
        checksSummary,
      });
      setValidationErr(
        `Photo integrity check failed (${integrityReason}). Please capture a fresh live photo.`
      );
      return;
    }

    // CASE 3: LLM classified as 'other' -> once Gates 1/2/2b/5 pass, bypass category-matching rejection
    if (llmRes.category === 'other') {
      setCapturedPhotos((prev) => [
        ...prev,
        { file, previewUrl, category: 'other', verdict: yoloRes?.verdict || 'Accepted (Other)' },
      ]);
      setPendingCapture(null);
      setValidationMsg('Image uploaded and validated successfully.');
      return;
    }

    // CASE 1: Categories match ('Visual Match')
    if (yoloRes?.verdict === 'Visual Match') {
      setCapturedPhotos((prev) => [
        ...prev,
        { file, previewUrl, category: llmRes.category, verdict: 'Visual Match' },
      ]);
      setPendingCapture(null);
      setValidationMsg('Image uploaded and validated successfully.');
      return;
    }

    // CASE 2: Categories do NOT match ('Mismatch' or 'Inconclusive')
    setIsMismatchRejection(true);
    if (yoloRes?.verdict === 'Mismatch' && detections.length > 0) {
      setValidationDetails({
        why: `Not a blur or authenticity issue — clarity and authenticity passed, but YOLO detected a different civic issue than the LLM text category "${expectedLabel}"`,
        llmDetected: expectedLabel,
        yoloDetected: detectedSummary,
        checksSummary,
      });
      setValidationErr(
        `Image clarity and authenticity passed, but the captured image does not match the reported complaint: LLM predicted "${expectedLabel}", while YOLO detected ${detectedSummary}. Please capture a photo showing the reported issue.`
      );
    } else if (detections.length > 0) {
      setValidationDetails({
        why: `Not a blur or authenticity issue — clarity and authenticity passed, but YOLO could not confirm "${expectedLabel}" with sufficient confidence`,
        llmDetected: expectedLabel,
        yoloDetected: detectedSummary,
        checksSummary,
      });
      setValidationErr(
        `Photo was not blurred or rejected for authenticity, but YOLO could not match it to the "${expectedLabel}" complaint (YOLO detected: ${detectedSummary}). Please capture a clearer photo focused on the issue.`
      );
    } else {
      setValidationDetails({
        why: `Not a blur or authenticity issue — clarity and authenticity passed, but YOLO did not detect any visible "${expectedLabel}" issue in this frame`,
        llmDetected: expectedLabel,
        yoloDetected: yoloDisplay,
        checksSummary,
      });
      setValidationErr(
        `Photo was not accepted — not because of blur or an authenticity issue (those passed), but because YOLO found no "${expectedLabel}" issue in the image while the complaint text was classified as "${expectedLabel}". Please point the camera directly at the problem and capture another photo.`
      );
    }
  };

  // Capture photo frame from active live camera
  const handleCaptureFrame = () => {
    const video = videoRef.current;
    if (!video || !video.videoWidth || !video.videoHeight) {
      setCameraError('Camera stream is not ready yet. Please wait a moment and try again.');
      return;
    }
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const ctx = canvas.getContext('2d');
    if (!ctx) {
      setCameraError('Failed to initialize image capture buffer.');
      return;
    }
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

    canvas.toBlob(
      (blob) => {
        if (!blob) {
          setCameraError('Failed to capture photo from camera. Please try again.');
          return;
        }
        const file = new File([blob], `camera_capture_${Date.now()}.jpg`, { type: 'image/jpeg' });
        const sizeErr = validateImageFile(file);
        if (sizeErr) {
          setCameraError(sizeErr);
          return;
        }
        stopCamera();
        const previewUrl = URL.createObjectURL(file);
        setPendingCapture({ file, previewUrl });
        runValidation(file, previewUrl);
      },
      'image/jpeg',
      0.92
    );
  };

  // Scenario B handlers (preserved existing workflow + 30 MB limit)
  const manualGps = () =>
    navigator.geolocation?.getCurrentPosition(
      (p) => setManualPos([p.coords.latitude, p.coords.longitude]),
      () => setErr('Could not read your location. Drag the pin instead.')
    );

  const handleManualPhotoSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (!e.target.files) return;
    const selected = Array.from(e.target.files);
    const valid: File[] = [];
    for (const file of selected) {
      const validationErr = validateImageFile(file);
      if (validationErr) {
        setErr(validationErr);
        e.target.value = '';
        return;
      }
      valid.push(file);
    }
    setErr('');
    setManualPhotos((prev) => [...prev, ...valid].slice(0, 3));
    e.target.value = '';
  };

  const removeManualPhoto = (idx: number) => {
    setManualPhotos((prev) => prev.filter((_, i) => i !== idx));
  };

  const removeCapturedPhoto = (idx: number) => {
    setCapturedPhotos((prev) => prev.filter((_, i) => i !== idx));
    setValidationMsg('');
  };

  const send = async () => {
    if (!presence) return;

    if (presence === 'present') {
      if (!livePos) {
        setErr('Live GPS location is required when reporting from the incident site.');
        return;
      }
      if (capturedPhotos.length === 0) {
        setErr('At least one validated camera photo is required when you are present at the incident location.');
        return;
      }
    }

    const activePos = presence === 'present' ? livePos! : manualPos;
    const activeAddress = presence === 'present' ? liveAddress : manualAddress;
    const activePhotos = presence === 'present' ? capturedPhotos.map((c) => c.file) : manualPhotos;

    setBusy(true);
    setErr('');
    const fd = new FormData();
    fd.append('description', text.trim());
    fd.append('lat', String(activePos[0]));
    fd.append('lng', String(activePos[1]));
    fd.append('latitude', String(activePos[0]));
    fd.append('longitude', String(activePos[1]));
    fd.append('consent', 'true');
    fd.append('presence_mode', presence);
    if (activeAddress) fd.append('address', activeAddress);
    activePhotos.forEach((f) => fd.append('photos', f));
    if (activePhotos[0]) fd.append('photo', activePhotos[0]);

    try {
      setDone(await api.submit(fd));
    } catch (e: any) {
      const detail = e?.response?.data?.detail;
      setErr(typeof detail === 'string' ? detail : 'Could not submit. Check your connection and try again.');
    }
    setBusy(false);
  };

  if (done) {
    const submittedAddress = videoAddress || (presence === 'present' ? liveAddress : manualAddress);
    const catLabel =
      done.category && (CATEGORY_LABELS as Record<string, string>)[done.category]
        ? (CATEGORY_LABELS as Record<string, string>)[done.category]
        : done.category;
    return (
      <div className="card p-6 text-center space-y-3 mt-6">
        <CheckCircle2 className="mx-auto text-green-600" size={44} />
        <h1 className="text-xl font-bold">Complaint received</h1>
        <p className="text-sm text-slate-600">
          {done.generated_description
            ? 'Your 10-second video was analyzed by Gemini AI and routed for municipal action.'
            : 'Keep this ID to track progress. Analysis continues in the background.'}
        </p>
        <p className="font-mono text-2xl bg-brand-light text-brand py-3 rounded-lg">
          {done.report_id}
        </p>
        {done.generated_description && (
          <div className="text-left rounded-xl bg-slate-50 border border-slate-200 p-4 space-y-2 max-w-lg mx-auto">
            <div className="flex items-center gap-2 flex-wrap">
              {catLabel && (
                <span className="text-xs font-bold px-2.5 py-0.5 rounded-full bg-brand-light text-brand">
                  {catLabel}
                </span>
              )}
              {done.severity && (
                <span className="text-xs font-bold px-2.5 py-0.5 rounded-full bg-amber-100 text-amber-800 border border-amber-200">
                  Severity: {done.severity}
                </span>
              )}
            </div>
            <p className="text-xs text-slate-700 leading-relaxed">
              <span className="font-semibold text-slate-900">AI Summary: </span>
              {done.generated_description}
            </p>
          </div>
        )}
        {submittedAddress && (
          <p className="text-xs text-slate-500 max-w-md mx-auto truncate">
            📍 {submittedAddress}
          </p>
        )}
        <div className="flex gap-2 justify-center">
          <button
            className="btn-s"
            onClick={() => {
              navigator.clipboard?.writeText(done.report_id);
              setCopied(true);
            }}
          >
            <Copy size={14} />
            {copied ? 'Copied' : 'Copy ID'}
          </button>
          <Link className="btn-p" to={'/track/' + done.report_id}>
            Track status
          </Link>
        </div>
      </div>
    );
  }

  const canSubmit =
    !busy &&
    ok &&
    text.trim().length >= 5 &&
    !validating &&
    (presence === 'present'
      ? livePos !== null && capturedPhotos.length >= 1
      : presence === 'absent');

  return (
    <div className="card p-5 space-y-5">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <h1 className="text-xl font-bold">Report a civic problem</h1>
        <div className="inline-flex rounded-xl bg-slate-100 p-1 gap-1" role="tablist" aria-label="Complaint capture mode">
          <button
            type="button"
            role="tab"
            aria-selected={complaintMode === 'photo_text'}
            onClick={() => setComplaintMode('photo_text')}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition flex items-center gap-1.5 ${
              complaintMode === 'photo_text'
                ? 'bg-white text-slate-900 shadow-sm'
                : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <Camera size={14} />
            Photo &amp; Description
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={complaintMode === 'video_10s'}
            onClick={() => {
              stopCamera();
              setComplaintMode('video_10s');
            }}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition flex items-center gap-1.5 ${
              complaintMode === 'video_10s'
                ? 'bg-white text-slate-900 shadow-sm'
                : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <Video size={14} />
            Record 10s Video
          </button>
        </div>
      </div>

      {complaintMode === 'video_10s' ? (
        <VideoComplaintPanel
          onSubmitted={(res, addr) => {
            setVideoAddress(addr);
            setDone(res);
          }}
        />
      ) : (
        <>

      {/* 1. Complaint Description */}
      <label className="block text-sm font-semibold">
        1. What is the problem?
        <textarea
          rows={3}
          className="inp mt-1 font-normal"
          placeholder="e.g. Large pothole outside ABC School causing traffic problems"
          value={text}
          onChange={(e) => handleDescriptionChange(e.target.value)}
        />
      </label>

      {/* 2. Presence Selection */}
      <div className="space-y-2">
        <span className="block text-sm font-semibold">
          2. Are you physically present at the incident location?
        </span>
        <div className="grid sm:grid-cols-2 gap-3" role="radiogroup" aria-label="Incident location presence">
          <button
            type="button"
            role="radio"
            aria-checked={presence === 'present'}
            onClick={() => selectPresence('present')}
            className={`text-left p-3.5 rounded-xl border-2 transition flex items-start gap-3 ${
              presence === 'present'
                ? 'border-brand bg-brand-light/40 shadow-sm'
                : 'border-slate-200 hover:border-slate-300 bg-white'
            }`}
          >
            <Navigation size={18} className={presence === 'present' ? 'text-brand shrink-0 mt-0.5' : 'text-slate-400 shrink-0 mt-0.5'} />
            <div>
              <p className="text-sm font-bold text-slate-900">Yes, I am present here</p>
              <p className="text-xs text-slate-500 mt-0.5">
                Auto-fetch live GPS location &amp; verify issue via live camera capture.
              </p>
            </div>
          </button>

          <button
            type="button"
            role="radio"
            aria-checked={presence === 'absent'}
            onClick={() => selectPresence('absent')}
            className={`text-left p-3.5 rounded-xl border-2 transition flex items-start gap-3 ${
              presence === 'absent'
                ? 'border-brand bg-brand-light/40 shadow-sm'
                : 'border-slate-200 hover:border-slate-300 bg-white'
            }`}
          >
            <MapPin size={18} className={presence === 'absent' ? 'text-brand shrink-0 mt-0.5' : 'text-slate-400 shrink-0 mt-0.5'} />
            <div>
              <p className="text-sm font-bold text-slate-900">No, I am not present</p>
              <p className="text-xs text-slate-500 mt-0.5">
                Search or pin location manually on the map &amp; upload optional photos.
              </p>
            </div>
          </button>
        </div>
      </div>

      {/* ================= SCENARIO A: CITIZEN IS PRESENT ================= */}
      {presence === 'present' && (
        <div className="space-y-5 pt-2 border-t border-slate-100 anim-fade">
          {/* Scenario A Step 1: Automatic Live GPS (Non-editable) */}
          <div className="space-y-2">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <span className="text-sm font-semibold flex items-center gap-1.5">
                <Lock size={14} className="text-brand" />
                3. Live Incident Location (GPS Locked)
              </span>
              {livePos && !gpsLoading && (
                <button
                  type="button"
                  onClick={fetchLiveGps}
                  className="btn-s !py-1 text-xs flex items-center gap-1"
                >
                  <RefreshCw size={12} /> Refresh GPS
                </button>
              )}
            </div>

            {gpsLoading && (
              <div className="p-4 rounded-xl border border-blue-200 bg-blue-50/70 text-sm text-blue-900 flex items-center gap-2.5">
                <Loader2 size={18} className="animate-spin text-brand shrink-0" />
                <span>Requesting location permission &amp; fetching live GPS coordinates…</span>
              </div>
            )}

            {gpsError && !gpsLoading && (
              <div role="alert" className="p-4 rounded-xl border border-red-200 bg-red-50 space-y-2.5">
                <div className="flex items-start gap-2 text-sm text-red-800">
                  <AlertTriangle size={18} className="text-red-600 shrink-0 mt-0.5" />
                  <p>{gpsError}</p>
                </div>
                <button
                  type="button"
                  onClick={fetchLiveGps}
                  className="btn-p !py-1.5 !px-3 text-xs inline-flex items-center gap-1.5"
                >
                  <RefreshCw size={13} /> Retry Live Location
                </button>
              </div>
            )}

            {livePos && !gpsLoading && (
              <div className="space-y-1.5">
                <div className="h-56 rounded-xl overflow-hidden border border-slate-200 relative">
                  <LocationPicker pos={livePos} set={() => {}} readOnly={true} />
                  <span className="absolute top-2.5 right-2.5 z-[1000] bg-slate-900/85 text-white text-[11px] font-semibold px-2.5 py-1 rounded-full flex items-center gap-1 shadow">
                    <Lock size={11} /> Live GPS Locked
                  </span>
                </div>
                <div className="text-xs text-slate-500">
                  <p>
                    Locked GPS coordinates: <span className="font-mono font-medium text-slate-700">{livePos[0].toFixed(5)}, {livePos[1].toFixed(5)}</span>
                    {liveGeoLoading && <span className="ml-1 text-slate-400">· Fetching address…</span>}
                  </p>
                  {liveAddress && !liveGeoLoading && (
                    <p className="text-slate-700 font-medium mt-0.5 flex items-center gap-1 truncate">
                      <MapPin size={12} className="text-brand shrink-0" />
                      {liveAddress}
                    </p>
                  )}
                </div>
              </div>
            )}
          </div>

          {/* Scenario A Step 2, 3 & 4: Camera Capture & Validation (Requires Live GPS) */}
          {livePos && !gpsLoading && (
            <div className="space-y-3 pt-3 border-t border-slate-100">
              <div className="flex items-center justify-between flex-wrap gap-2">
                <span className="text-sm font-semibold flex items-center gap-1.5">
                  <Camera size={15} className="text-brand" />
                  4. Capture Live Evidence Photo (Required, max {MAX_UPLOAD_SIZE_MB} MB)
                </span>
                <span className="text-xs text-slate-500 font-medium">
                  {capturedPhotos.length}/3 validated
                </span>
              </div>

              {text.trim().length < 5 && (
                <p className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
                  Enter at least 5 characters in the complaint description above before opening the camera.
                </p>
              )}

              {/* Validated Captured Photos */}
              {capturedPhotos.length > 0 && (
                <div className="flex gap-3 overflow-x-auto py-1">
                  {capturedPhotos.map((item, idx) => (
                    <div key={idx} className="relative shrink-0">
                      <img
                        src={item.previewUrl}
                        alt={`Validated capture ${idx + 1}`}
                        className="h-20 w-20 object-cover rounded-lg border-2 border-green-500"
                      />
                      <span className="block text-[10px] font-semibold text-green-700 text-center mt-0.5">
                        ✓ Validated
                      </span>
                      <button
                        type="button"
                        className="absolute -top-1.5 -right-1.5 bg-red-600 text-white rounded-full p-0.5 shadow hover:bg-red-700 transition"
                        onClick={() => removeCapturedPhoto(idx)}
                        title="Remove captured photo"
                      >
                        <X size={12} />
                      </button>
                    </div>
                  ))}
                </div>
              )}

              {/* Live Camera Viewfinder */}
              {cameraOpen && (
                <div className="rounded-xl border-2 border-brand/40 bg-slate-950 p-3 space-y-3 anim-fade">
                  <div className="relative rounded-lg overflow-hidden bg-black">
                    <video
                      ref={videoRef}
                      autoPlay
                      playsInline
                      muted
                      className="w-full max-h-72 object-cover mx-auto"
                    />
                    <span className="absolute top-2 left-2 bg-black/70 text-white text-[11px] px-2.5 py-1 rounded-full flex items-center gap-1.5">
                      {llmState === 'loading' ? (
                        <>
                          <Loader2 size={11} className="animate-spin" /> Classifying description in background…
                        </>
                      ) : llmState === 'ready' && llmCategory ? (
                        <>
                          <ShieldCheck size={11} className="text-green-400" /> AI Category: {CATEGORY_LABELS[llmCategory as keyof typeof CATEGORY_LABELS] || llmCategory}
                        </>
                      ) : (
                        <>Live Camera Active</>
                      )}
                    </span>
                  </div>
                  <div className="flex gap-2 justify-end">
                    <button
                      type="button"
                      onClick={stopCamera}
                      className="btn-s text-xs"
                    >
                      Cancel
                    </button>
                    <button
                      type="button"
                      onClick={handleCaptureFrame}
                      className="btn-p text-xs flex items-center gap-1.5"
                    >
                      <Camera size={14} /> Capture Image
                    </button>
                  </div>
                </div>
              )}

              {/* Pending Capture Validation & Retry Panel */}
              {pendingCapture && !cameraOpen && (
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 flex flex-col sm:flex-row gap-3 items-start">
                  <img
                    src={pendingCapture.previewUrl}
                    alt="Captured frame pending validation"
                    className="h-24 w-24 object-cover rounded-lg border border-slate-300 shrink-0"
                  />
                  <div className="flex-1 space-y-2 text-sm">
                    {validating && (
                      <p className="text-blue-800 flex items-center gap-2 font-medium">
                        <Loader2 size={16} className="animate-spin text-brand" />
                        Running YOLO image detection &amp; verifying against complaint category…
                      </p>
                    )}
                    {validationErr && !validating && (
                      <div role="alert" className="space-y-2">
                        <p className="text-red-700 font-medium text-xs sm:text-sm flex items-start gap-1.5">
                          <AlertTriangle size={16} className="text-red-600 shrink-0 mt-0.5" />
                          <span>{validationErr}</span>
                        </p>
                        {validationDetails && (
                          <div className="rounded-lg border border-red-200 bg-white px-3 py-2 text-xs text-slate-700 space-y-1">
                            <div>
                              <span className="font-semibold text-slate-900">Why not accepted:</span>{' '}
                              {validationDetails.why}
                            </div>
                            <div>
                              <span className="font-semibold text-slate-900">LLM detected (complaint text):</span>{' '}
                              {validationDetails.llmDetected}
                            </div>
                            <div>
                              <span className="font-semibold text-slate-900">YOLO detected (photo):</span>{' '}
                              {validationDetails.yoloDetected}
                            </div>
                            <div>
                              <span className="font-semibold text-slate-900">Image checks:</span>{' '}
                              {validationDetails.checksSummary}
                            </div>
                          </div>
                        )}
                        <div className="flex flex-wrap gap-2">
                          <button
                            type="button"
                            onClick={handleOpenCamera}
                            className="btn-p !py-1.5 !px-3 text-xs flex items-center gap-1.5"
                          >
                            <Camera size={13} /> {isMismatchRejection ? 'Capture Another Image' : 'Retake Photo'}
                          </button>
                          {!isMismatchRejection && (
                            <button
                              type="button"
                              onClick={() => runValidation(pendingCapture.file, pendingCapture.previewUrl)}
                              className="btn-s !py-1.5 !px-3 text-xs flex items-center gap-1.5"
                            >
                              <RefreshCw size={13} /> Retry Validation
                            </button>
                          )}
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              )}

              {/* Camera Permission / Initialization Error */}
              {cameraError && (
                <div role="alert" className="p-3.5 rounded-xl border border-red-200 bg-red-50 space-y-2">
                  <p className="text-sm text-red-800 flex items-start gap-2">
                    <AlertTriangle size={16} className="text-red-600 shrink-0 mt-0.5" />
                    <span>{cameraError}</span>
                  </p>
                  <button
                    type="button"
                    onClick={handleOpenCamera}
                    className="btn-p !py-1.5 !px-3 text-xs inline-flex items-center gap-1.5"
                  >
                    <RefreshCw size={13} /> Retry Camera
                  </button>
                </div>
              )}

              {/* Success Message after Validation */}
              {validationMsg && !validationErr && (
                <p role="status" className="text-sm font-medium text-green-700 bg-green-50 border border-green-200 rounded-lg px-3 py-2 flex items-center gap-2">
                  <CheckCircle2 size={16} className="text-green-600 shrink-0" />
                  {validationMsg}
                </p>
              )}

              {/* Open Camera Button (Strictly NO gallery/file picker here) */}
              {!cameraOpen && !validating && capturedPhotos.length < 3 && (
                <button
                  type="button"
                  disabled={cameraLoading || text.trim().length < 5}
                  onClick={handleOpenCamera}
                  className="btn-s inline-flex items-center gap-2 text-xs font-semibold"
                >
                  {cameraLoading ? (
                    <>
                      <Loader2 size={15} className="animate-spin" /> Opening Camera…
                    </>
                  ) : (
                    <>
                      <Camera size={15} />
                      {capturedPhotos.length === 0 ? 'Open Camera / Capture Image' : 'Capture Another Image'}
                    </>
                  )}
                </button>
              )}
            </div>
          )}
        </div>
      )}

      {/* ================= SCENARIO B: CITIZEN IS NOT PRESENT ================= */}
      {presence === 'absent' && (
        <div className="space-y-5 pt-2 border-t border-slate-100 anim-fade">
          <div>
            <div className="flex justify-between items-center mb-1">
              <span className="text-sm font-semibold">3. Pin the location</span>
              <button type="button" className="btn-s !py-1" onClick={manualGps}>
                <LocateFixed size={14} />
                My location
              </button>
            </div>
            <div className="mb-2">
              <LocationSearch onPick={(p: any) => setManualPos(p)} />
            </div>
            <div className="h-56 rounded-lg overflow-hidden border">
              <LocationPicker pos={manualPos} set={setManualPos} readOnly={false} />
            </div>
            <div className="text-xs text-slate-500 mt-1">
              <p>
                Drag the pin or tap the map. {manualPos[0].toFixed(5)}, {manualPos[1].toFixed(5)}
                {manualGeoLoading && <span className="ml-1 text-slate-400">· Fetching address…</span>}
              </p>
              {manualAddress && !manualGeoLoading && (
                <p className="text-slate-700 font-medium mt-0.5 flex items-center gap-1 truncate">
                  <MapPin size={12} className="text-brand shrink-0" />
                  {manualAddress}
                </p>
              )}
            </div>
          </div>

          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-sm font-semibold">
                4. Add photos (optional, up to 3, max {MAX_UPLOAD_SIZE_MB} MB each)
              </span>
              <span className="text-xs text-slate-400">{manualPhotos.length}/3 selected</span>
            </div>
            {manualPhotos.length > 0 && (
              <div className="flex gap-3 overflow-x-auto py-1">
                {manualPhotos.map((p, idx) => (
                  <div key={idx} className="relative shrink-0">
                    <img
                      src={URL.createObjectURL(p)}
                      alt={`Upload ${idx + 1}`}
                      className="h-16 w-16 object-cover rounded-lg border border-slate-200"
                    />
                    <button
                      type="button"
                      className="absolute -top-1.5 -right-1.5 bg-red-600 text-white rounded-full p-0.5 shadow hover:bg-red-700 transition"
                      onClick={() => removeManualPhoto(idx)}
                      title="Remove photo"
                    >
                      <X size={12} />
                    </button>
                  </div>
                ))}
              </div>
            )}
            {manualPhotos.length < 3 && (
              <label className="btn-s cursor-pointer inline-flex items-center gap-1.5 text-xs">
                <ImagePlus size={15} />
                {manualPhotos.length === 0 ? 'Add photo' : 'Add another photo'}
                <input
                  type="file"
                  multiple
                  accept=".jpg,.jpeg,.png,.webp"
                  className="sr-only"
                  onChange={handleManualPhotoSelect}
                />
              </label>
            )}
          </div>
        </div>
      )}

      {/* Consent & Submit (visible once presence path selected and Scenario A photo requirement visible) */}
      {presence !== null && (
        <div className="space-y-4 pt-3 border-t border-slate-100">
          <label className="flex gap-2 text-sm items-start">
            <input
              type="checkbox"
              className="mt-1"
              checked={ok}
              onChange={(e) => setOk(e.target.checked)}
            />
            <span>I consent to processing my report data for municipal resolution under DPDP regulations.</span>
          </label>

          {err && (
            <p role="alert" className="text-sm text-red-600">
              {err}
            </p>
          )}

          <button
            type="button"
            className="btn-p w-full"
            disabled={!canSubmit}
            onClick={send}
          >
            {busy ? 'Submitting…' : 'Submit complaint'}
          </button>
        </div>
      )}
        </>
      )}
    </div>
  );
}
