export type RoutePath =
  | '/'
  | '/map'
  | '/assessment'
  | '/sources'
  | '/wells'
  | '/review'
  | '/saved'
  | '/settings';

export interface RouteDefinition {
  readonly path: RoutePath;
  readonly label: string;
  /** تظهر في شريط التنقل. الشاشات الأخرى تُفتح من داخل التدفق. */
  readonly inNav: boolean;
}

export const routes: readonly RouteDefinition[] = [
  { path: '/', label: 'الرئيسية', inNav: true },
  { path: '/map', label: 'الخريطة', inNav: true },
  { path: '/sources', label: 'المصادر', inNav: true },
  { path: '/settings', label: 'الإعدادات', inNav: true },
  { path: '/assessment', label: 'التوصية', inNav: false },
  { path: '/wells', label: 'الآبار', inNav: false },
  { path: '/review', label: 'المراجعة', inNav: false },
  { path: '/saved', label: 'المحفوظات', inNav: true },
];
