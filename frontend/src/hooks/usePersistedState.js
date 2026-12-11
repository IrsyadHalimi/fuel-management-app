import { useEffect, useState } from 'react';

const PREFIX = 'oil_grease_app_state:';

function readInitial(storageKey, defaultValue, urlParam) {
  const fallback = typeof defaultValue === 'function' ? defaultValue() : defaultValue;
  if (typeof window === 'undefined') return fallback;

  if (urlParam) {
    const fromUrl = new URLSearchParams(window.location.search).get(urlParam);
    if (fromUrl !== null && fromUrl !== '') {
      if (typeof fallback === 'number') {
        const parsed = Number(fromUrl);
        return Number.isNaN(parsed) ? fallback : parsed;
      }
      return fromUrl;
    }
  }

  try {
    const raw = sessionStorage.getItem(PREFIX + storageKey);
    if (raw !== null) {
      return JSON.parse(raw);
    }
  } catch {
    // Ignore malformed storage entries
  }
  return fallback;
}

/**
 * DRY hook that persists UI state (active page, sub-tabs, filters) across browser reloads
 * using sessionStorage + optional URL query parameter sync via history.replaceState.
 */
export function usePersistedState(storageKey, defaultValue, urlParam = null) {
  const [value, setValue] = useState(() => readInitial(storageKey, defaultValue, urlParam));

  useEffect(() => {
    if (typeof window === 'undefined') return;
    try {
      sessionStorage.setItem(PREFIX + storageKey, JSON.stringify(value));
    } catch {
      // Ignore storage quota errors
    }

    if (urlParam) {
      const url = new URL(window.location.href);
      if (value === '' || value === null || value === undefined) {
        url.searchParams.delete(urlParam);
      } else {
        url.searchParams.set(urlParam, String(value));
      }
      window.history.replaceState(null, '', url.pathname + url.search + url.hash);
    }
  }, [storageKey, urlParam, value]);

  return [value, setValue];
}

export function clearPersistedAppState() {
  if (typeof window === 'undefined') return;
  try {
    const keysToRemove = [];
    for (let i = 0; i < sessionStorage.length; i++) {
      const k = sessionStorage.key(i);
      if (k && k.startsWith(PREFIX)) keysToRemove.push(k);
    }
    keysToRemove.forEach((k) => sessionStorage.removeItem(k));
  } catch {
    // Ignore storage errors
  }
  const url = new URL(window.location.href);
  url.search = '';
  window.history.replaceState(null, '', url.pathname);
}
