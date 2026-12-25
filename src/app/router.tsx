import { useEffect, useState } from 'react';

import type { RoutePath } from './routes';

export interface AppLocation {
  readonly path: RoutePath;
  readonly query: URLSearchParams;
}

const KNOWN: readonly RoutePath[] = [
  '/',
  '/map',
  '/assessment',
  '/sources',
  '/wells',
  '/review',
  '/saved',
  '/settings',
];

function parseHash(hash: string): AppLocation {
  const raw = hash.replace(/^#/, '');
  const [rawPath = '', rawQuery = ''] = raw.split('?');
  const path = rawPath === '' ? '/' : rawPath;
  const known = KNOWN.find((candidate) => candidate === path);
  return {
    path: known ?? '/',
    query: new URLSearchParams(rawQuery),
  };
}

/**
 * Hash routing، لا path routing: نفس الحزمة تعمل موقعًا ثابتًا وداخل WebView،
 * حيث المسار العميق 404.
 */
export function useHashRoute(): AppLocation {
  const [location, setLocation] = useState<AppLocation>(() => parseHash(window.location.hash));

  useEffect(() => {
    const onChange = () => setLocation(parseHash(window.location.hash));
    window.addEventListener('hashchange', onChange);
    return () => window.removeEventListener('hashchange', onChange);
  }, []);

  return location;
}

export function hrefFor(path: RoutePath, query?: Record<string, string>): string {
  const search = query ? new URLSearchParams(query).toString() : '';
  return search ? `#${path}?${search}` : `#${path}`;
}
