/**
 * Resolves relative `/uploads/...` media paths against VITE_API_URL when deployed
 * separately from the FastAPI backend (e.g., Netlify -> Oracle Cloud HTTPS).
 */
export function mediaUrl(pathOrUrl: string): string {
  if (!pathOrUrl) return pathOrUrl;
  if (pathOrUrl.startsWith('/')) {
    const apiBase = import.meta.env.VITE_API_URL || '';
    if (/^https?:\/\//i.test(apiBase)) {
      return apiBase.replace(/\/api\/?$/, '') + pathOrUrl;
    }
  }
  return pathOrUrl;
}

/**
 * Localhost-only fallback to direct backend :8080 if Vite `/uploads` proxy is bypassed.
 */
export function fallbackLocalMediaUrl(target: HTMLMediaElement | HTMLImageElement, rawPath: string): void {
  if (!target || !rawPath.startsWith('/') || target.dataset.retried === '1') return;
  const host = typeof window !== 'undefined' ? window.location.hostname : '';
  const isLocal = host === 'localhost' || host === '127.0.0.1';
  if (isLocal && !target.src.includes('127.0.0.1:8080')) {
    target.dataset.retried = '1';
    target.src = 'http://127.0.0.1:8080' + rawPath;
  }
}
