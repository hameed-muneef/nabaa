export type RoutePath = '/' | '/sources';

export interface RouteDefinition {
  readonly path: RoutePath;
  readonly label: string;
}

export const routes: readonly RouteDefinition[] = [
  { path: '/', label: 'اختيار موقع' },
  { path: '/sources', label: 'المصادر' },
];
