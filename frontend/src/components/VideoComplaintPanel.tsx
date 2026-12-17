import { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  Camera,
  Loader2,
  Lock,
  MapPin,
  RefreshCw,
  Video,
} from 'lucide-react';
import { LocationPicker } from './MapView';
import { api } from '../api/client';

const RECORD_DURATION_SEC = 10;
const MAX_VIDEO_SIZE_MB = 30;

function pickSupportedVideoMime(): { mimeType: string; ext: string } {
  if (typeof MediaRecorder === 'undefined' || typeof MediaRecorder.isTypeSupported !== 'function') {
    return { mimeType: 'video/webm', ext: 'webm' };
  }
  const candidates = [
    { mimeType: 'video/webm;codecs=vp9', ext: 'webm' },
    { mimeType: 'video/webm;codecs=vp8', ext: 'webm' },
    { mimeType: 'video/webm', ext: 'webm' },
    { mimeType: 'video/mp4', ext: 'mp4' },
  ];
  for (const c of candidates) {
    if (MediaRecorder.isTypeSupported(c.mimeType)) return c;
  }
  return { mimeType: '', ext: 'webm' };
}

interface Props {
  onSubmitted: (result: any, address: string) => void;
}

export default function VideoComplaintPanel({ onSubmitted }: Props) {
  // Strictly locked Live GPS state (non-editable, no manual pin or fallback)
  const [pos, setPos] = useState<[number, number] | null>(null);
  const [address, setAddress] = useState('');
  const [gpsLoading, setGpsLoading] = useState(false);
  const [gpsErr, setGpsErr] = useState('');
  const [geoLoading, setGeoLoading] = useState(false);

  // Camera & MediaRecorder state
  const [cameraOpen, setCameraOpen] = useState(false);
  const [cameraLoading, setCameraLoading] = useState(false);
  const [cameraErr, setCameraErr] = useState('');
  const [recording, setRecording] = useState(false);
  const [countdown, setCountdown] = useState(RECORD_DURATION_SEC);
  const [recordedFile, setRecordedFile] = useState<File | null>(null);
  const [recordedUrl, setRecordedUrl] = useState<string>('');

  // Submission & AI verification state
  const [consentOk, setConsentOk] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submitErr, setSubmitErr] = useState('');
  const [rerecordPrompt, setRerecordPrompt] = useState<{ message: string; reasoning?: string } | null>(null);

  const videoPreviewRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<BlobPart[]>([]);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const stopTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const clearTimers = () => {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (stopTimeoutRef.current) {
      clearTimeout(stopTimeoutRef.current);
      stopTimeoutRef.current = null;
    }
  };

  const stopStream = () => {
    clearTimers();
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setCameraOpen(false);
    setCameraLoading(false);
    setRecording(false);
  };

  useEffect(() => {
    return () => {
      clearTimers();
      if (recorderRef.current && recorderRef.current.state !== 'inactive') {
        try {
          recorderRef.current.stop();
        } catch {}
      }
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => t.stop());
      }
      if (recordedUrl) {
        URL.revokeObjectURL(recordedUrl);
      }
    };
  }, []);

  // Attach live stream once preview <video> renders
  useEffect(() => {
    if (cameraOpen && streamRef.current && videoPreviewRef.current) {
      videoPreviewRef.current.srcObject = streamRef.current;
      videoPreviewRef.current.play().catch(() => {});
    }
  }, [cameraOpen]);

  // Reverse-geocode locked live coordinates
  useEffect(() => {
    if (!pos) return;
    let active = true;
    setGeoLoading(true);
    fetch(`https://nominatim.openstreetmap.org/reverse?format=json&lat=${pos[0]}&lon=${pos[1]}`)
      .then((res) => res.json())
      .then((data) => {
        if (active && data?.display_name) setAddress(data.display_name);
      })
      .catch(() => {})
      .finally(() => {
        if (active) setGeoLoading(false);
      });
    return () => {
      active = false;
    };
  }, [pos?.[0], pos?.[1]]);

  const fetchGps = () => {
    setGpsErr('');
    setPos(null);
    setAddress('');
    if (!navigator.geolocation) {
      setGpsErr('Geolocation is not supported by this browser/device. Please use a device with GPS support.');
      return;
    }
    setGpsLoading(true);
    navigator.geolocation.getCurrentPosition(
      (p) => {
        setPos([p.coords.latitude, p.coords.longitude]);
        setGpsLoading(false);
        setGpsErr('');
      },
      (geoErr) => {
        setGpsLoading(false);
        setPos(null);
        if (geoErr?.code === 1) {
          setGpsErr('Location permission was denied. Please enable location access in your browser settings and retry.');
        } else if (geoErr?.code === 3) {
          setGpsErr('Timed out while obtaining your live GPS location. Move to an open area or check GPS and retry.');
        } else {
          setGpsErr('Unable to obtain your live GPS coordinates. Ensure device location services are turned on and retry.');
        }
      },
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }
    );
  };

  useEffect(() => {
    fetchGps();
  }, []);

  const openCamera = async (): Promise<MediaStream | null> => {
    setCameraErr('');
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setCameraErr('Live camera capture is not supported in this browser.');
      return null;
    }
    setCameraLoading(true);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'environment' }, width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: false,
      });
      streamRef.current = stream;
      setCameraOpen(true);
      setCameraLoading(false);
      return stream;
    } catch {
      setCameraLoading(false);
      setCameraErr('Camera access was denied or unavailable. Please allow camera permission and retry.');
      return null;
    }
  };

  const handleStartRecording = async () => {
    setSubmitErr('');
    setRerecordPrompt(null);
    if (recordedUrl) {
      URL.revokeObjectURL(recordedUrl);
      setRecordedUrl('');
    }
    setRecordedFile(null);

    const stream = streamRef.current;
    if (!stream) {
      setCameraErr('Open your camera first before recording.');
      return;
    }

    if (typeof MediaRecorder === 'undefined') {
      setCameraErr('MediaRecorder API is not supported in this browser.');
      return;
    }

    const { mimeType, ext } = pickSupportedVideoMime();
    chunksRef.current = [];
    let recorder: MediaRecorder;
    try {
      recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
    } catch {
      recorder = new MediaRecorder(stream);
    }
    recorderRef.current = recorder;

    recorder.ondataavailable = (ev) => {
      if (ev.data && ev.data.size > 0) {
        chunksRef.current.push(ev.data);
      }
    };

    recorder.onstop = () => {
      clearTimers();
      setRecording(false);
      const finalMime = recorder.mimeType || mimeType || 'video/webm';
      const blob = new Blob(chunksRef.current, { type: finalMime });
      if (blob.size === 0) {
        setCameraErr('No video data was captured. Please record again.');
        return;
      }
      if (blob.size > MAX_VIDEO_SIZE_MB * 1024 * 1024) {
        setCameraErr(`Recorded clip exceeds ${MAX_VIDEO_SIZE_MB} MB limit. Please re-record.`);
        return;
      }
      const fileExt = finalMime.includes('mp4') ? 'mp4' : ext || 'webm';
      const file = new File([blob], `live_complaint_10s_${Date.now()}.${fileExt}`, { type: finalMime });
      const previewUrl = URL.createObjectURL(blob);
      setRecordedFile(file);
      setRecordedUrl(previewUrl);
      stopStream();
    };

    setCountdown(RECORD_DURATION_SEC);
    setRecording(true);
    recorder.start(500);

    let secsLeft = RECORD_DURATION_SEC;
    timerRef.current = setInterval(() => {
      secsLeft -= 1;
      setCountdown(Math.max(0, secsLeft));
      if (secsLeft <= 0 && timerRef.current) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }
    }, 1000);

    stopTimeoutRef.current = setTimeout(() => {
      if (recorder.state === 'recording') {
        recorder.stop();
      }
    }, RECORD_DURATION_SEC * 1000);
  };

  const handleStopNow = () => {
    clearTimers();
    if (recorderRef.current && recorderRef.current.state === 'recording') {
      recorderRef.current.stop();
    }
  };

  const handleRerecord = async () => {
    if (recordedUrl) {
      URL.revokeObjectURL(recordedUrl);
    }
    setRecordedFile(null);
    setRecordedUrl('');
    setRerecordPrompt(null);
    setSubmitErr('');
    setCountdown(RECORD_DURATION_SEC);
    await openCamera();
  };

  const handleSubmitVideo = async () => {
    if (!recordedFile || !consentOk || !pos || submitting) return;
    setSubmitting(true);
    setSubmitErr('');
    setRerecordPrompt(null);

    const fd = new FormData();
    fd.append('video', recordedFile);
    fd.append('lat', String(pos[0]));
    fd.append('lng', String(pos[1]));
    fd.append('consent', 'true');
    if (address) fd.append('address', address);

    try {
      const res = await api.submitVideo(fd);
      if (res?.status === 'rerecord_required' || res?.category === 'other') {
        setRerecordPrompt({
          message:
            res?.message ||
            'No supported municipal issue was clearly detected in the video. Please re-record a clear video of the problem.',
          reasoning: res?.reasoning,
        });
      } else if (res?.report_id) {
        onSubmitted(res, address);
      } else {
        setSubmitErr('Unexpected response from server. Please try again.');
      }
    } catch (e: any) {
      const detail = e?.response?.data?.detail;
      setSubmitErr(typeof detail === 'string' ? detail : 'Failed to analyze and submit video complaint. Please retry.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-5">
      {/* Info Banner */}
      <div className="rounded-xl bg-brand-light/40 border border-brand/20 p-3.5 text-xs text-slate-700">
        <p className="font-bold text-navy flex items-center gap-1.5">
          <Video size={15} className="text-brand" />
          No typing needed — 10-Second Live Video Analysis
        </p>
        <p className="mt-1 text-slate-600">
          Open your camera and record up to 10 seconds pointing at the civic problem. UrbanPulse extracts 6 keyframes and uses Gemini AI to automatically generate the summary, category, and severity.
        </p>
      </div>

      {/* 1. Live Camera Capture & Playback */}
      <div className="space-y-3">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <span className="text-sm font-semibold">1. Capture live video (up to 10 seconds)</span>
          {recording && (
            <span
              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-red-600 text-white text-xs font-bold animate-pulse"
              data-testid="video-countdown"
            >
              <span className="w-2 h-2 rounded-full bg-white" />
              REC • {countdown}s remaining
            </span>
          )}
        </div>

        {cameraErr && (
          <div role="alert" className="p-3 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700 flex items-center gap-2">
            <AlertTriangle size={15} className="shrink-0" />
            <span>{cameraErr}</span>
          </div>
        )}

        {/* Initial state: ONLY Open Camera button (user records manually once camera opens) */}
        {!cameraOpen && !recordedUrl && (
          <div className="rounded-xl border-2 border-dashed border-slate-200 bg-slate-50/80 p-6 text-center space-y-3">
            <Camera size={32} className="mx-auto text-slate-400" />
            <div className="space-y-1">
              <p className="text-sm font-semibold text-slate-800">Open your live camera to start</p>
              <p className="text-xs text-slate-500">Once open, record manually (auto-stops at 10 seconds).</p>
            </div>
            <div className="flex justify-center">
              <button
                type="button"
                onClick={openCamera}
                disabled={cameraLoading}
                className="btn-p inline-flex items-center gap-2"
              >
                {cameraLoading ? <Loader2 size={15} className="animate-spin" /> : <Camera size={15} />}
                Open Camera
              </button>
            </div>
          </div>
        )}

        {/* Active live camera feed */}
        {cameraOpen && !recordedUrl && (
          <div className="space-y-2.5">
            <div className="relative rounded-xl overflow-hidden bg-slate-900 border border-slate-300">
              <video
                ref={videoPreviewRef}
                autoPlay
                playsInline
                muted
                className="w-full max-h-72 object-cover"
              />
              {recording && (
                <div className="absolute top-3 right-3 px-3 py-1 rounded-full bg-red-600/95 text-white text-xs font-bold shadow">
                  {countdown}s → 0s
                </div>
              )}
            </div>
            <div className="flex items-center gap-2 flex-wrap">
              {!recording ? (
                <button
                  type="button"
                  onClick={handleStartRecording}
                  className="btn-p flex items-center gap-2"
                >
                  <Video size={16} />
                  Start Recording
                </button>
              ) : (
                <button
                  type="button"
                  onClick={handleStopNow}
                  className="btn-s text-red-700 border-red-200 hover:bg-red-50 flex items-center gap-2"
                >
                  Stop Recording ({countdown}s)
                </button>
              )}
              {!recording && (
                <button type="button" onClick={stopStream} className="btn-s text-xs">
                  Close camera
                </button>
              )}
            </div>
          </div>
        )}

        {/* Recorded playback preview */}
        {recordedUrl && (
          <div className="space-y-3">
            <div className="rounded-xl overflow-hidden bg-slate-900 border border-slate-300">
              <video src={recordedUrl} controls playsInline className="w-full max-h-72 object-contain" />
            </div>
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <span className="text-xs text-slate-600 font-medium">
                Recorded clip ready ({recordedFile ? `${(recordedFile.size / (1024 * 1024)).toFixed(2)} MB` : ''})
              </span>
              <button
                type="button"
                onClick={handleRerecord}
                disabled={submitting}
                className="btn-s !py-1.5 !px-3 text-xs flex items-center gap-1.5"
              >
                <RefreshCw size={13} />
                Re-record
              </button>
            </div>
          </div>
        )}

        {/* Re-record prompt when Gemini outputs category='other' */}
        {rerecordPrompt && (
          <div
            role="alert"
            className="rounded-xl border border-amber-300 bg-amber-50 p-4 space-y-2.5 text-amber-900"
          >
            <div className="flex items-start gap-2.5">
              <AlertTriangle size={18} className="text-amber-600 shrink-0 mt-0.5" />
              <div className="space-y-1 text-xs">
                <p className="font-bold text-sm">Re-record required — civic problem not clearly detected</p>
                <p>{rerecordPrompt.message}</p>
                {rerecordPrompt.reasoning && (
                  <p className="text-amber-800/90 italic">AI note: {rerecordPrompt.reasoning}</p>
                )}
              </div>
            </div>
            <button
              type="button"
              onClick={handleRerecord}
              className="btn-p !py-1.5 !px-3 text-xs inline-flex items-center gap-1.5"
            >
              <RefreshCw size={13} />
              Re-record Video
            </button>
          </div>
        )}
      </div>

      {/* 2. Fixed Live GPS Location (Read-Only / Non-Editable) */}
      <div className="space-y-2 pt-2 border-t border-slate-100">
        <div className="flex justify-between items-center gap-2 flex-wrap">
          <span className="text-sm font-semibold flex items-center gap-1.5">
            <Lock size={14} className="text-brand" />
            2. Live Incident Location (GPS Locked)
          </span>
          {pos && !gpsLoading && (
            <button
              type="button"
              onClick={fetchGps}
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

        {gpsErr && !gpsLoading && (
          <div role="alert" className="p-4 rounded-xl border border-red-200 bg-red-50 space-y-2.5">
            <div className="flex items-start gap-2 text-sm text-red-800">
              <AlertTriangle size={18} className="text-red-600 shrink-0 mt-0.5" />
              <p>{gpsErr}</p>
            </div>
            <button
              type="button"
              onClick={fetchGps}
              className="btn-p !py-1.5 !px-3 text-xs inline-flex items-center gap-1.5"
            >
              <RefreshCw size={13} /> Retry Live Location
            </button>
          </div>
        )}

        {pos && !gpsLoading && (
          <div className="space-y-1.5">
            <div className="h-52 rounded-xl overflow-hidden border border-slate-200 relative">
              <LocationPicker pos={pos} set={() => {}} readOnly={true} />
              <span className="absolute top-2.5 right-2.5 z-[1000] bg-slate-900/85 text-white text-[11px] font-semibold px-2.5 py-1 rounded-full flex items-center gap-1 shadow">
                <Lock size={11} /> Live GPS Locked
              </span>
            </div>
            <div className="text-xs text-slate-500">
              <p>
                Locked GPS coordinates:{' '}
                <span className="font-mono font-medium text-slate-700">
                  {pos[0].toFixed(5)}, {pos[1].toFixed(5)}
                </span>
                {geoLoading && <span className="ml-1 text-slate-400">· Fetching address…</span>}
              </p>
              {address && !geoLoading && (
                <p className="text-slate-700 font-medium mt-0.5 flex items-center gap-1 truncate">
                  <MapPin size={12} className="text-brand shrink-0" />
                  {address}
                </p>
              )}
            </div>
          </div>
        )}
      </div>

      {/* 3. DPDP Consent & Submit */}
      <div className="space-y-4 pt-3 border-t border-slate-100">
        <label className="flex gap-2 text-sm items-start">
          <input
            type="checkbox"
            className="mt-1"
            checked={consentOk}
            onChange={(e) => setConsentOk(e.target.checked)}
          />
          <span>I consent to processing my report data for municipal resolution under DPDP regulations.</span>
        </label>

        {submitErr && (
          <p role="alert" className="text-sm text-red-600">
            {submitErr}
          </p>
        )}

        <button
          type="button"
          className="btn-p w-full flex items-center justify-center gap-2"
          disabled={!recordedFile || !consentOk || pos === null || submitting}
          onClick={handleSubmitVideo}
        >
          {submitting ? (
            <>
              <Loader2 size={16} className="animate-spin" />
              Analyzing 6 frames with Gemini AI…
            </>
          ) : (
            <>
              <Video size={16} />
              Submit Video Complaint
            </>
          )}
        </button>
      </div>
    </div>
  );
}
