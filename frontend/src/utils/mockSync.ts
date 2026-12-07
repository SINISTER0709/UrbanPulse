export const MOCK_STORE_KEY = 'up_mock_store_v1';
const STORE_EVENT = 'urbanpulse:store-updated';
const CHANNEL_NAME = 'urbanpulse_mock_sync';
const TAB_SYNC_ID = Math.random().toString(36).slice(2);

export function isMockMode(): boolean {
  return (
    import.meta.env.VITE_USE_MOCK === 'true' ||
    (typeof window !== 'undefined' && window.location.hostname.includes('github.io'))
  );
}

export function getAuthItem(key: string): string | null {
  try {
    if (typeof sessionStorage !== 'undefined' && typeof sessionStorage.getItem === 'function') {
      const tabVal = sessionStorage.getItem(key);
      if (tabVal !== null) return tabVal;
    }
    if (typeof localStorage !== 'undefined' && typeof localStorage.getItem === 'function') {
      return localStorage.getItem(key);
    }
  } catch {
    // ignore storage access errors
  }
  return null;
}

export function setAuthItem(key: string, value: string): void {
  try {
    if (typeof sessionStorage !== 'undefined' && typeof sessionStorage.setItem === 'function') {
      sessionStorage.setItem(key, value);
    }
  } catch {
    // ignore storage access errors
  }
}

export function removeAuthItem(key: string): void {
  try {
    if (typeof sessionStorage !== 'undefined' && typeof sessionStorage.removeItem === 'function') {
      sessionStorage.removeItem(key);
    }
    if (typeof localStorage !== 'undefined' && typeof localStorage.removeItem === 'function') {
      localStorage.removeItem(key);
    }
  } catch {
    // ignore storage access errors
  }
}

export function notifyStoreUpdated(): void {
  if (typeof window === 'undefined') return;
  try {
    window.dispatchEvent(new CustomEvent(STORE_EVENT));
  } catch {
    // ignore event errors
  }
  try {
    if (typeof BroadcastChannel !== 'undefined') {
      const ch = new BroadcastChannel(CHANNEL_NAME);
      ch.postMessage({ source: TAB_SYNC_ID });
      ch.close();
    }
  } catch {
    // ignore BroadcastChannel errors
  }
}

export function subscribeStoreUpdated(onChange: () => void): () => void {
  if (typeof window === 'undefined') return () => {};

  const handleStorage = (e: StorageEvent) => {
    if (e.key === MOCK_STORE_KEY || e.key === null) {
      onChange();
    }
  };
  const handleLocal = () => onChange();

  window.addEventListener('storage', handleStorage);
  window.addEventListener(STORE_EVENT, handleLocal);

  let ch: BroadcastChannel | null = null;
  try {
    if (typeof BroadcastChannel !== 'undefined') {
      ch = new BroadcastChannel(CHANNEL_NAME);
      ch.onmessage = (ev: MessageEvent) => {
        if (ev?.data?.source !== TAB_SYNC_ID) {
          onChange();
        }
      };
    }
  } catch {
    ch = null;
  }

  return () => {
    window.removeEventListener('storage', handleStorage);
    window.removeEventListener(STORE_EVENT, handleLocal);
    try {
      ch?.close();
    } catch {
      // ignore close errors
    }
  };
}
