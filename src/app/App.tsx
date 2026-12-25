import { hrefFor, useHashRoute } from './router';
import { routes } from './routes';
import { AssessmentScreen } from '../features/assessment/AssessmentScreen';
import { HomeScreen } from '../features/home/HomeScreen';
import { MapScreen } from '../features/map/MapScreen';
import { SavedScreen } from '../features/saved/SavedScreen';
import { SettingsScreen } from '../features/settings/SettingsScreen';
import { SourcesScreen } from '../features/sources/SourcesScreen';
import { WellFormScreen } from '../features/wells/WellFormScreen';
import { ReviewScreen } from '../features/review/ReviewScreen';
import { ar } from '../i18n/ar';

const navRoutes = routes.filter((route) => route.inNav);

export function App() {
  const location = useHashRoute();

  const screen = (() => {
    switch (location.path) {
      case '/map':
        return <MapScreen />;
      case '/assessment':
        return <AssessmentScreen query={location.query} />;
      case '/sources':
        return <SourcesScreen />;
      case '/wells':
        return <WellFormScreen />;
      case '/review':
        return <ReviewScreen />;
      case '/saved':
        return <SavedScreen />;
      case '/settings':
        return <SettingsScreen />;
      case '/':
      default:
        return <HomeScreen />;
    }
  })();

  return (
    <div className="app">
      <header className="app__header">
        <div className="app__identity">
          <a className="app__name" href={hrefFor('/')}>
            {ar.appName}
          </a>
          <span className="app__tagline">{ar.tagline}</span>
        </div>
        <nav className="app__nav" aria-label={ar.navLabel}>
          {navRoutes.map((route) => (
            <a
              key={route.path}
              className="app__nav-link"
              href={hrefFor(route.path)}
              aria-current={location.path === route.path ? 'page' : undefined}
            >
              {route.label}
            </a>
          ))}
        </nav>
      </header>

      <main className="app__main">{screen}</main>

      <footer className="app__footer">
        <span>{ar.offline.title}</span>
        <span>{ar.footer.version(__APP_VERSION__)}</span>
      </footer>
    </div>
  );
}
