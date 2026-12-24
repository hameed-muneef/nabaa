import { useEffect, useState } from 'react';

import type { RoutePath } from './routes';

function readPath(): RoutePath {
  const raw = window.location.hash.replace(/^#/, '');
  return raw === '/sources' ? '/sources' : '/';
}

/**
 * Hash routing, not path routing: the same bundle ships as a static site and inside the
 * Android WebView, where a deep path such as /sources 404s.
 */
export function useHashRoute(): RoutePath {
  const [path, setPath] = useState<RoutePath>(readPath);

  useEffect(() => {
    const onChange = () => setPath(readPath());
    window.addEventListener('hashchange', onChange);
    return () => window.removeEventListener('hashchange', onChange);
  }, []);

  return path;
}

export function hrefFor(path: RoutePath): string {
  return `#${path}`;
}
