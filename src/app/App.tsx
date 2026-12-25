import { hrefFor, useHashRoute } from './router';
import { routes } from './routes';
import { AssessmentScreen } from '../features/assessment/AssessmentScreen';
import { HomeScreen } from '../features/home/HomeScreen';
import { MapScreen } from '../features/map/MapScreen';
import { SourcesScreen } from '../features/sources/SourcesScreen';
import { StubScreen } from '../features/stubs/StubScreen';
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
        return (
          <StubScreen
            title="الآبار والمساهمات"
            body="قاعدة الآبار التي يشاركها المستخدمون هي الجزء الأخطر في المنتج، ويُبنى بعد التحقق من الحزم والترتيب."
            planned={[
              'تسجيل بئر أو موقع: النتيجة والعمق والملاحظة والصورة.',
              'حفظ المسودة محليًا وإرسالها عند عودة الشبكة.',
              'حالة تحقق ظاهرة لكل سجل: ادّعاء، أو مشهود، أو موثّق بشراكة.',
              'منع التكرار والتناقض قبل القبول.',
            ]}
          />
        );
      case '/settings':
        return (
          <StubScreen
            title="الإعدادات والحزم"
            body="إدارة حزم المناطق وتحديثها وحذفها، وحالة المزامنة، وتصدير البيانات."
            planned={[
              'قائمة الحزم المنزّلة وحجم كل واحدة وإصدارها.',
              'تنزيل حزمة منطقة جديدة والتحقق من تجزئتها.',
              'حالة المزامنة وطابور الإرسال.',
              'تصدير المواقع المسجّلة كملف GeoJSON.',
            ]}
          />
        );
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
