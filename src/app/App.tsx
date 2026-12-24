import { hrefFor, useHashRoute } from './router';
import { routes } from './routes';
import { SiteScreen } from '../features/site-selection/SiteScreen';
import { SourcesScreen } from '../features/sources/SourcesScreen';
import { ar } from '../i18n/ar';

export function App() {
  const path = useHashRoute();

  return (
    <div className="app">
      <header className="app__header">
        <div className="app__identity">
          <span className="app__name">{ar.appName}</span>
          <span className="app__tagline">{ar.tagline}</span>
        </div>
        <nav className="app__nav" aria-label={ar.navLabel}>
          {routes.map((route) => (
            <a
              key={route.path}
              className="app__nav-link"
              href={hrefFor(route.path)}
              aria-current={path === route.path ? 'page' : undefined}
            >
              {route.label}
            </a>
          ))}
        </nav>
      </header>

      <main className="app__main">{path === '/sources' ? <SourcesScreen /> : <SiteScreen />}</main>

      <footer className="app__footer">
        <span>{ar.footer.version(__APP_VERSION__)}</span>
        <span>{ar.footer.note}</span>
      </footer>
    </div>
  );
}
