import { useEffect, useMemo, useRef, useState } from 'react';
import maplibregl, { type StyleSpecification } from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';

import { hrefFor } from '../../app/router';
import { fetchNearbyFieldRecords, loadWellsCache, saveWellsCache } from '../../data/known-wells';
import { cellOf, findLayer, packageCovers, valueAt, type GeoPoint } from '../../data/package-format';
import { useDemoPackage } from '../../data/use-package';
import { LAYER_COPY, MAP_COPY, type LayerGroup } from '../../i18n/map-copy';

const MAP_GROUPS: readonly LayerGroup[] = ['answer', 'context', 'density', 'limits'];
import { ar } from '../../i18n/ar';
import { PackageLoading } from '../package-loading/PackageLoading';
import { parseCoordinate } from '../../lib/arabic-digits';
import { COVERAGE } from '../../domain/coverage';
import { clipGeoJsonToBBox } from './clip';
import { DENSITY_CORNERS, DENSITY_LAYERS, densityImageUrl } from './density';
import {
  bboxCoordinates,
  potentialClassBreaks,
  mutableCorners,
  potentialSurfaceUrl,
  slopeBreaks,
  slopeSurfaceUrl,
  subsidenceSurfaceUrl,
} from './surfaces';
import './map-screen.css';

type Basemap = 'satellite' | 'terrain';

const SATELLITE_TILES = [
  'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
];
const SATELLITE_ATTRIBUTION =
  'صور: Esri, Maxar, Earthstar Geographics, ومجتمع GIS من OpenStreetMap';
const TERRAIN_TILES = [
  'https://a.tile.opentopomap.org/{z}/{x}/{y}.png',
  'https://b.tile.opentopomap.org/{z}/{x}/{y}.png',
  'https://c.tile.opentopomap.org/{z}/{x}/{y}.png',
];
const TERRAIN_ATTRIBUTION = 'OpenTopoMap (CC BY-SA) © OSM, SRTM';

const GEOLOGY_COLORS: Record<string, string> = {
  su: '#f4c20d',
  sc: '#7fb3d5',
  vb: '#c0392b',
  py: '#d98880',
  sm: '#a9cce3',
  vi: '#e59866',
  ss: '#d5dbdb',
  cl: '#b2babb',
  va: '#af7ac5',
  pi: '#f0b27a',
  mt: '#7d6608',
  nd: '#eeeeee',
};

function baseStyle(): StyleSpecification {
  return {
    version: 8,
    sources: {
      satellite: {
        type: 'raster',
        tiles: SATELLITE_TILES,
        tileSize: 256,
      },
      terrain: {
        type: 'raster',
        tiles: TERRAIN_TILES,
        tileSize: 256,
      },
    },
    layers: [
      { id: 'bg', type: 'background', paint: { 'background-color': '#f2efe9' } },
      { id: 'satellite', type: 'raster', source: 'satellite', layout: { visibility: 'visible' } },
      { id: 'terrain', type: 'raster', source: 'terrain', layout: { visibility: 'none' } },
    ],
  };
}

interface FieldWell {
  readonly id: number;
  readonly lat: number;
  readonly lon: number;
  readonly outcome: string;
  readonly status: string;
  readonly depth_m: number | null;
  readonly distance_m: number;
}

const WELL_LABELS: Record<string, string> = {
  success: 'منتجة',
  dry: 'جافة',
  seasonalDry: 'جفت موسميًا',
  abandoned: 'مهجورة',
  weak: 'ضعيفة',
};

/**
 * اللون من النتيجة المعلنة، والحالة في خاصية مستقلة ترسم الحلقة.
 * ادّعاء فاتح يظهر بلونه، لكن بحلقة متقطّعة حتى يعتمده مشرف، فلا يُقرأ كنتيجة متحققة.
 */
function wellsToGeoJson(wells: readonly FieldWell[]): GeoJSON.FeatureCollection {
  return {
    type: 'FeatureCollection',
    features: wells.map((well) => ({
      type: 'Feature' as const,
      properties: {
        outcome: well.outcome,
        verified: well.status !== 'pending',
        label: WELL_LABELS[well.outcome] ?? well.outcome,
        depth: well.depth_m === null ? 'العمق غير معروف' : `العمق ${well.depth_m} م`,
        status: well.status === 'pending' ? 'قيد المراجعة' : 'معتمد',
      },
      geometry: { type: 'Point' as const, coordinates: [well.lon, well.lat] },
    })),
  };
}

export function MapScreen() {
  const state = useDemoPackage();
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const visibleRef = useRef<Record<string, boolean> | null>(null);
  const wellsRef = useRef<readonly FieldWell[]>([]);
  const vectorsRef = useRef<{ geology: unknown | null; structure: unknown | null; drainage: unknown | null }>({
    geology: null,
    structure: null,
    drainage: null,
  });
  const densityRef = useRef<Record<string, string | null>>({});
  const [basemap, setBasemap] = useState<Basemap>('satellite');
  const [visible, setVisible] = useState<Record<string, boolean>>({
    surface: true,
    geology: false,
    structure: false,
    drainage: false,
    'drainage-density': false,
    'lineament-density-s1': false,
    'lineament-density-s2': false,
    subsidence: false,
    slope: false,
    coverage: true,
    wells: true,
    reference: false,
  });
  const [point, setPoint] = useState<GeoPoint | null>(null);
  const [showEvidence, setShowEvidence] = useState(false);
  const [latText, setLatText] = useState('');
  const [lonText, setLonText] = useState('');
  const [message, setMessage] = useState<string | null>(null);
  const [locating, setLocating] = useState(false);
  const [wells, setWells] = useState<readonly FieldWell[]>([]);
  // مصدر طبقة الآبار: الخادم، أو قائمة محفوظة على الجهاز، أو لا شيء. لا يُخلطان.
  const [wellsSource, setWellsSource] = useState<'server' | 'cache' | 'none'>('none');
  const [wellsCachedAt, setWellsCachedAt] = useState<string | null>(null);
  // الطبقات المتجهة تُقصّ على نطاق الحساب قبل العرض، فلا يُرسم خط خارج المنطقة المحسوبة.
  const [vectors, setVectors] = useState<{
    geology: unknown | null;
    structure: unknown | null;
    drainage: unknown | null;
  }>({ geology: null, structure: null, drainage: null });
  // صور الكثافة تُفكّ مرة واحدة عند التحميل، لأن فكّها يحتاج canvas.
  const [density, setDensity] = useState<Record<string, string | null>>({});

  visibleRef.current = visible;
  wellsRef.current = wells;
  vectorsRef.current = vectors;
  densityRef.current = density;
  const pkg = state.status === 'ready' ? state.pkg : null;
  // سطح الأولوية يُعاد معاينته من دقة أصلية أعلنَتها الحزمة، وقد تكون أخشن من
  // شبكة الحزمة (سطح صنعاء 0.005° على شبكة 0.0015°). الرقم المعروض يأتي من
  // الطبقة نفسها، لا من شبكة الحزمة، وإلا قال النص دقة لا يحملها السطح.
  const cellM = pkg
    ? Math.round(
        (pkg.payload.layers.find((layer) => layer.kind === 'potential')?.nativeResolutionDeg ??
          pkg.payload.grid.cellSizeDeg) * 110_574,
      )
    : 166;
  // الثقة من الحزمة نفسها: بلا معايرة على آبار معروفة النتيجة تبقى منخفضة،
  // والسطح يُخفَّف كي لا يبدو أكثر ثقة مما هو.
  const calibrated = pkg ? pkg.payload.calibration.calibrated : false;
  const slopeBreakText = pkg ? slopeBreaks(pkg).map((value) => String(Math.round(value))).join(' · ') : '';
  const potentialBreakText = pkg
    ? potentialClassBreaks(pkg).map((value) => String(Math.round(value))).join(' · ')
    : '';
  // نطاق العمل يُقرأ من المصدر الواحد (COVERAGE) لا من نص مكتوب، فلا يتخلّف عن القرار.
  const validation = pkg?.payload.validation;
  const approvedWells = wells.filter((well) => well.status === 'verified').length;
  const basisGroups = pkg
    ? (['measured', 'mapped', 'derived', 'proxy'] as const)
        .map((basis) => ({
          basis,
          labels: pkg.payload.layers.filter((layer) => layer.basis === basis).map((layer) => layer.labelAr),
        }))
        .filter((entry) => entry.labels.length > 0)
    : [];
  const coverageScale = `\u2066${COVERAGE.south}–${COVERAGE.north}\u2069 شمالًا، \u2066${COVERAGE.west}–${COVERAGE.east}\u2069 شرقًا`;

  const surfaces = useMemo(() => {
    if (!pkg) return null;
    return {
      potential: potentialSurfaceUrl(pkg, { opacity: calibrated ? 0.8 : 0.5 }),
      subsidence: subsidenceSurfaceUrl(pkg, { opacity: 0.6 }),
      slope: slopeSurfaceUrl(pkg, { opacity: 0.45 }),
      coordinates: bboxCoordinates(pkg),
    };
  }, [pkg, calibrated]);

  useEffect(() => {
    if (!pkg) return;
    void fetchNearbyFieldRecords(
      { lat: (pkg.payload.bbox.north + pkg.payload.bbox.south) / 2,
        lon: (pkg.payload.bbox.east + pkg.payload.bbox.west) / 2 },
      50,
    ).then((rows) => {
      if (rows) {
        setWells(rows as readonly FieldWell[]);
        setWellsSource('server');
        setWellsCachedAt(null);
        saveWellsCache(rows);
        return;
      }
      const cached = loadWellsCache();
      if (cached) {
        setWells(cached.rows as readonly FieldWell[]);
        setWellsSource('cache');
        setWellsCachedAt(cached.at);
      }
    });
  }, [pkg]);

  useEffect(() => {
    if (!pkg) return;
    const box = pkg.payload.bbox;
    let cancelled = false;
    const load = async (url: string) => {
      try {
        const response = await fetch(url);
        if (!response.ok) return null;
        return clipGeoJsonToBBox(await response.json(), box);
      } catch {
        return null;
      }
    };
    void Promise.all([
      load(`${import.meta.env.BASE_URL}layers/amran-geology.geojson`),
      load(`${import.meta.env.BASE_URL}layers/amran-structure.geojson`),
      load(`${import.meta.env.BASE_URL}layers/amran-drainage.geojson`),
    ]).then(([geology, structure, drainage]) => {
      if (!cancelled) setVectors({ geology, structure, drainage });
    });
    return () => {
      cancelled = true;
    };
  }, [pkg]);

  useEffect(() => {
    if (!pkg) return;
    let cancelled = false;
    void Promise.all(DENSITY_LAYERS.map(async (meta) => [meta.id, await densityImageUrl(meta, 0.8)] as const)).then(
      (entries) => {
        if (!cancelled) setDensity(Object.fromEntries(entries));
      },
    );
    return () => {
      cancelled = true;
    };
  }, [pkg]);

  // إنشاء الخريطة مرة واحدة
  useEffect(() => {
    if (!pkg || !containerRef.current || mapRef.current) return;
    const { west, south, east, north } = pkg.payload.bbox;
    const map = new maplibregl.Map({
      container: containerRef.current,
      style: baseStyle(),
      bounds: [
        [west, south],
        [east, north],
      ],
      fitBoundsOptions: { padding: 12 },
      attributionControl: false,
    });
    map.addControl(new maplibregl.AttributionControl({ compact: true }), 'bottom-right');
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-left');
    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, [pkg]);

  // إضافة المصادر والطبقات بعد التحميل
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !pkg || !surfaces) return;

    const addAll = () => {
      const addImageLayer = (id: string, url: string, opacity: number) => {
        if (map.getSource(id)) return;
        map.addSource(id, {
          type: 'image',
          url,
          coordinates: mutableCorners(
            id === 'surface' || id === 'subsidence-surface' || id === 'slope-surface'
              ? surfaces.coordinates
              : DENSITY_CORNERS,
          ),
        });
        map.addLayer({
          id,
          type: 'raster',
          source: id,
          paint: { 'raster-opacity': opacity, 'raster-fade-duration': 0 },
        });
      };

      // أسطح النموذج: صورة محسوبة سلفًا، لا تُحسب على الهاتف.
      if (surfaces.potential) addImageLayer('surface', surfaces.potential, calibrated ? 0.8 : 0.5);
      if (surfaces.subsidence) addImageLayer('subsidence-surface', surfaces.subsidence, 0.6);
      if (surfaces.slope) addImageLayer('slope-surface', surfaces.slope, 0.45);

      // الوحدة الصخرية تحت السطح: سياق يفسّر الشكل، لا يحلّ محله.
      if (!map.getSource('geology')) {
        map.addSource('geology', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
        map.addLayer(
          {
            id: 'geology',
            type: 'fill',
            source: 'geology',
            paint: {
              // نوع MapLibre لا يعبّر عن قائمة تُبنى وقت التشغيل؛ الشكل يفحصه محلّل MapLibre عند التحميل.
              'fill-color': ['match', ['get', 'code'], ...Object.entries(GEOLOGY_COLORS).flat(), '#cccccc'] as unknown as maplibregl.ExpressionSpecification,
              'fill-opacity': 0.9,
              'fill-outline-color': 'rgba(60,60,60,0.45)',
            },
          },
          map.getLayer('surface') ? 'surface' : undefined,
        );
      }

      if (!map.getSource('structure')) {
        map.addSource('structure', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
        map.addLayer({
          id: 'structure',
          type: 'line',
          source: 'structure',
          paint: { 'line-color': '#5b2c6f', 'line-width': 1.4, 'line-dasharray': [2, 1] },
        });
      }

      if (!map.getSource('drainage')) {
        map.addSource('drainage', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
        map.addLayer({
          id: 'drainage',
          type: 'line',
          source: 'drainage',
          paint: { 'line-color': '#123a5c', 'line-width': 1.8, 'line-opacity': 0.9 },
        });
      }

      if (!map.getSource('coverage')) {
        const coverage = pkg.payload.coverage ?? pkg.payload.bbox;
        map.addSource('coverage', {
          type: 'geojson',
          data: {
            type: 'Feature',
            properties: {},
            geometry: {
              type: 'LineString',
              coordinates: [
                [coverage.west, coverage.south],
                [coverage.east, coverage.south],
                [coverage.east, coverage.north],
                [coverage.west, coverage.north],
                [coverage.west, coverage.south],
              ],
            },
          },
        });
        map.addLayer({
          id: 'coverage',
          type: 'line',
          source: 'coverage',
          paint: { 'line-color': '#1b4f72', 'line-width': 2, 'line-dasharray': [3, 2] },
        });
      }

      if (!map.getSource('reference')) {
        const points = pkg.payload.wellsReference?.points ?? [];
        map.addSource('reference', {
          type: 'geojson',
          data: {
            type: 'FeatureCollection',
            features: points.map((well) => ({
              type: 'Feature' as const,
              properties: { waterLevelM: well.waterLevelM, wellId: well.wellId },
              geometry: { type: 'Point' as const, coordinates: [well.lon, well.lat] },
            })),
          },
        });
        map.addLayer({
          id: 'reference',
          type: 'circle',
          source: 'reference',
          paint: { 'circle-radius': 2.2, 'circle-color': '#6b7280', 'circle-opacity': 0.7 },
        });
      }

      // الآبار فوق كل شيء: هي الجواب الذي يقرأه المستخدم أولًا.
      if (!map.getSource('wells')) {
        map.addSource('wells', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
        map.addLayer({
          id: 'wells',
          type: 'circle',
          source: 'wells',
          paint: {
            'circle-radius': ['interpolate', ['linear'], ['zoom'], 9, 4, 11, 5.5, 13, 8],
            // الحالة تُقرأ من الامتلاء لا من شكل ثانٍ فوق الدائرة: المعتمد ممتلئ بلونه
            // وإطاره أبيض رفيع، وغير المعتمد مفرّغ وإطاره بلون النتيجة وأعرض.
            'circle-color': [
              'case',
              ['get', 'verified'],
              ['match', ['get', 'outcome'], 'success', '#1e8449', 'dry', '#b03a2e', 'seasonalDry', '#ca6f1e', 'abandoned', '#7f8c8d', '#2e86c1'],
              'rgba(255,255,255,0.92)',
            ],
            'circle-stroke-width': ['case', ['get', 'verified'], 1.2, 2.6],
            'circle-stroke-color': [
              'case',
              ['get', 'verified'],
              '#ffffff',
              ['match', ['get', 'outcome'], 'success', '#1e8449', 'dry', '#b03a2e', 'seasonalDry', '#ca6f1e', 'abandoned', '#7f8c8d', '#2e86c1'],
            ],
          },
        });
        map.on('click', 'wells', (event) => {
          const features = event.features ?? [];
          const first = features[0];
          if (!first) return;
          const coordinates = (first.geometry as GeoJSON.Point).coordinates as [number, number];
          const heading = features.length > 1 ? `<em>${features.length} سجلات في هذا الموضع</em><br/>` : '';
          const rows = features
            .map((feature) => {
              const status = feature.properties?.status ?? '';
              const tag = status ? ` <small>(${status})</small>` : '';
              return `<div><strong>${feature.properties?.label ?? ''}</strong>${tag} — ${feature.properties?.depth ?? ''}</div>`;
            })
            .join('');
          new maplibregl.Popup({ closeButton: true })
            .setLngLat(coordinates)
            .setHTML(heading + rows)
            .addTo(map);
        });
        map.on('mouseenter', 'wells', () => {
          map.getCanvas().style.cursor = 'pointer';
        });
        map.on('mouseleave', 'wells', () => {
          map.getCanvas().style.cursor = '';
        });
      }

      // صور الكثافة تُضاف حين تجهز (انظر الأثر أدناه)، وهنا تُطبَّق حالة الإظهار.
      const current = visibleRef.current ?? {};
      for (const [layerKey, stateKey] of Object.entries({
        surface: 'surface',
        'subsidence-surface': 'subsidence',
        'slope-surface': 'slope',
        geology: 'geology',
        structure: 'structure',
        drainage: 'drainage',
        'drainage-density': 'drainage-density',
        'lineament-density-s1': 'lineament-density-s1',
        'lineament-density-s2': 'lineament-density-s2',
        coverage: 'coverage',
        wells: 'wells',
        reference: 'reference',
      })) {
        if (map.getLayer(layerKey)) {
          map.setLayoutProperty(layerKey, 'visibility', current[stateKey] ? 'visible' : 'none');
        }
      }

      // طبقات متجهة وصلت قبل جاهزية المصادر: تُدفع الآن، وإلا بقيت فارغة.
      for (const key of ['geology', 'structure', 'drainage'] as const) {
        const source = map.getSource(key);
        const data = vectorsRef.current[key];
        if (source && data) (source as maplibregl.GeoJSONSource).setData(data as GeoJSON.GeoJSON);
      }

      // آبار وصلت قبل جاهزية الطبقات: تُرسم الآن، وإلا بقيت غير ظاهرة.
      if (wellsRef.current.length && map.getSource('wells')) {
        (map.getSource('wells') as maplibregl.GeoJSONSource).setData(wellsToGeoJson(wellsRef.current));
      }

      // النقر على الخريطة يختار نقطة
      map.on('click', (event) => {
        setPoint({ lat: event.lngLat.lat, lon: event.lngLat.lng });
        setLatText(event.lngLat.lat.toFixed(5));
        setLonText(event.lngLat.lng.toFixed(5));
        setMessage(null);
      });
    };

    if (map.isStyleLoaded()) addAll();
    else map.once('load', addAll);
  }, [pkg, surfaces]);

  // صور الكثافة تُفكّ بعد إنشاء الخريطة: تُضاف هنا، وإلا بقيت غير موجودة أصلًا.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;
    for (const meta of DENSITY_LAYERS) {
      const url = density[meta.id];
      if (!url) continue;
      if (!map.getSource(meta.id)) {
        map.addSource(meta.id, { type: 'image', url, coordinates: mutableCorners(DENSITY_CORNERS) });
        map.addLayer({
          id: meta.id,
          type: 'raster',
          source: meta.id,
          paint: { 'raster-opacity': 1, 'raster-fade-duration': 0 },
        });
      }
      const visibleNow = visibleRef.current;
      if (map.getLayer(meta.id) && visibleNow) {
        map.setLayoutProperty(meta.id, 'visibility', visibleNow[meta.id] ? 'visible' : 'none');
      }
    }
  }, [density]);

  // البيانات المقصوصة تصل بعد إنشاء الطبقات: تُدفع إلى المصادر حين تجهز.
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    for (const key of ['geology', 'structure', 'drainage'] as const) {
      const source = map.getSource(key);
      const data = vectors[key];
      if (source && data) (source as maplibregl.GeoJSONSource).setData(data as GeoJSON.GeoJSON);
    }
  }, [vectors]);

  // الآبار الميدانية
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.getSource('wells')) return;
    (map.getSource('wells') as maplibregl.GeoJSONSource).setData(wellsToGeoJson(wells));
  }, [wells]);

  // تبديل الخريطة الأساس
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;
    if (map.getLayer('satellite')) {
      map.setLayoutProperty('satellite', 'visibility', basemap === 'satellite' ? 'visible' : 'none');
    }
    if (map.getLayer('terrain')) {
      map.setLayoutProperty('terrain', 'visibility', basemap === 'terrain' ? 'visible' : 'none');
    }
  }, [basemap]);

  // إظهار وإخفاء الطبقات
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;
    const mapIds: Record<string, string> = {
      surface: 'surface',
      subsidence: 'subsidence-surface',
      slope: 'slope-surface',
      geology: 'geology',
      structure: 'structure',
      drainage: 'drainage',
      'drainage-density': 'drainage-density',
      'lineament-density-s1': 'lineament-density-s1',
      'lineament-density-s2': 'lineament-density-s2',
      coverage: 'coverage',
      wells: 'wells',
      reference: 'reference',
    };
    for (const [key, layerId] of Object.entries(mapIds)) {
      if (map.getLayer(layerId)) {
        map.setLayoutProperty(layerId, 'visibility', visible[key] ? 'visible' : 'none');
      }
    }
  }, [visible, surfaces]);

  if (state.status === 'loading') return <PackageLoading state={state} />;
  if (state.status === 'error') {
    return (
      <div className="card">
        <h2 className="card__title">{ar.home.loadFailed}</h2>
        <ul className="plain-list">
          {state.errors.map((error) => (
            <li key={error}>{error}</li>
          ))}
        </ul>
      </div>
    );
  }

  const pkgReady = state.pkg;
  const selectedCell = point ? cellOf(pkgReady, point) : null;
  const potential = findLayer(pkgReady, 'potential');
  const mask = findLayer(pkgReady, 'subsidence');
  const score = selectedCell && potential ? valueAt(potential, pkgReady.payload.grid, selectedCell) : null;
  const selectedMask = selectedCell && mask ? valueAt(mask, pkgReady.payload.grid, selectedCell) : 0;

  const useGps = () => {
    if (!('geolocation' in navigator)) {
      setMessage(ar.map.gpsUnsupported);
      return;
    }
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setLocating(false);
        const next = { lat: position.coords.latitude, lon: position.coords.longitude };
        if (!packageCovers(pkgReady, next)) {
          setMessage(ar.map.outside);
          return;
        }
        setPoint(next);
        mapRef.current?.flyTo({ center: [next.lon, next.lat], zoom: 13 });
      },
      () => {
        setLocating(false);
        setMessage(ar.map.gpsDenied);
      },
      { enableHighAccuracy: true, timeout: 8000, maximumAge: 30000 },
    );
  };

  const applyManual = () => {
    const lat = parseCoordinate(latText, 90);
    const lon = parseCoordinate(lonText, 180);
    if (lat === null || lon === null) {
      setMessage(ar.map.invalid);
      return;
    }
    if (!packageCovers(pkgReady, { lat, lon })) {
      setMessage(ar.map.outside);
      return;
    }
    setPoint({ lat, lon });
    mapRef.current?.flyTo({ center: [lon, lat], zoom: 13 });
  };

  return (
    <section aria-labelledby="map-title">
      <h1 id="map-title" className="map__title">
        {MAP_COPY.title}
      </h1>
      <p className="map__lead">{MAP_COPY.lead}</p>

      <div className="basemap">
        <span className="basemap__label">{MAP_COPY.basemap}</span>
        <div className="basemap__buttons" role="group" aria-label={MAP_COPY.basemap}>
          <button
            type="button"
            className={`chip ${basemap === 'satellite' ? 'chip--on' : ''}`}
            aria-pressed={basemap === 'satellite'}
            onClick={() => setBasemap('satellite')}
          >
            {MAP_COPY.satellite}
          </button>
          <button
            type="button"
            className={`chip ${basemap === 'terrain' ? 'chip--on' : ''}`}
            aria-pressed={basemap === 'terrain'}
            onClick={() => setBasemap('terrain')}
          >
            {MAP_COPY.terrain}
          </button>
        </div>
      </div>

      <div className="map__canvas map__canvas--live" ref={containerRef} />

      <p className="map__attribution">
        {`الصور الجوية: ${SATELLITE_ATTRIBUTION} · التضاريس: ${TERRAIN_ATTRIBUTION}`}
      </p>

      <p className="map__note">{MAP_COPY.surfaceNote(cellM)}</p>
      <p className="map__note">{MAP_COPY.offlineNote}</p>

      <div className="card">
        <button
          type="button"
          className="evidence__toggle"
          aria-expanded={showEvidence}
          onClick={() => setShowEvidence((open) => !open)}
        >
          {showEvidence ? MAP_COPY.evidence.close : MAP_COPY.evidence.open}
        </button>
        {showEvidence && pkg ? (
          <section className="evidence" aria-label={MAP_COPY.evidence.title}>
            <p className="evidence__intro">{MAP_COPY.evidence.intro}</p>

            <h3 className="evidence__heading">{MAP_COPY.evidence.wellsHeading}</h3>
            <p className="evidence__line">
              {wells.length === 0
                ? MAP_COPY.evidence.noWells
                : `يُفحص السطح مقابل ${wells.length} سجلًا ميدانيًا، منها ${approvedWells} معتمدًا.`}
            </p>
            {wellsSource === 'cache' && wellsCachedAt && (
              <p className="evidence__line">
                قائمة الآبار محفوظة على هذا الجهاز من{' '}
                <span dir="ltr">{wellsCachedAt.slice(0, 16).replace('T', ' ')}</span>، ولم تُحدَّث من الخادم
                الآن. قد تكون قديمة.
              </p>
            )}

            <h3 className="evidence__heading">{MAP_COPY.evidence.validationHeading}</h3>
            {validation ? (
              <>
                <p className="evidence__line">
                  {validation.conclusive
                    ? `قرائن الأزواج ${validation.concordance.toFixed(3)} على ${validation.pairs} زوجًا، وفترة الثقة ${validation.ci95[0].toFixed(2)}–${validation.ci95[1].toFixed(2)}.`
                    : `غير حاسمة: ${validation.pairs} زوجًا، والحد المطلوب ${validation.minPairsForClaim}. لا نعلن دقة.`}
                </p>
                <p className="evidence__line evidence__muted">
                  {MAP_COPY.evidence.measuredAgainst}{' '}
                  <span dir="ltr">{validation.measuredAgainstChecksum.slice(0, 8)}</span>،{' '}
                  <span dir="ltr">{validation.ranAt.slice(0, 10)}</span>
                </p>
              </>
            ) : (
              <p className="evidence__line">{MAP_COPY.evidence.noWells}</p>
            )}

            <h3 className="evidence__heading">{MAP_COPY.evidence.layersHeading}</h3>
            <ul className="evidence__list">
              {basisGroups.map((entry) => (
                <li key={entry.basis}>
                  <strong>{MAP_COPY.evidence.basis[entry.basis]}:</strong> {entry.labels.join('، ')}
                </li>
              ))}
            </ul>
            <p className="evidence__line evidence__muted">{MAP_COPY.evidence.basisNote}</p>

            <h3 className="evidence__heading">{MAP_COPY.evidence.extentHeading}</h3>
            <p className="evidence__line">
              <span dir="ltr">
                {pkg.payload.bbox.west.toFixed(4)}–{pkg.payload.bbox.east.toFixed(4)} E،{' '}
                {pkg.payload.bbox.south.toFixed(4)}–{pkg.payload.bbox.north.toFixed(4)} N
              </span>
              {' — '}
              {MAP_COPY.evidence.built}{' '}
              <span dir="ltr">{pkg.payload.builtAt.slice(0, 10)}</span>
            </p>
          </section>
        ) : null}
      </div>

      <div className="card layers">
        <h2 className="card__title">{MAP_COPY.layers}</h2>
        <p className="layers__lead">{MAP_COPY.groupsLead}</p>
        <ul className="layers__list">
          {MAP_GROUPS.map((group) => {
            const items = LAYER_COPY.filter((layer) => layer.group === group);
            if (items.length === 0) return null;
            return (
              <li key={group} className="layers__group">
                <p className="layers__group-title">{MAP_COPY.groups[group]}</p>
                <ul className="layers__list">
                  {items.map((layer) => {
                    const disabled = Boolean(layer.unavailableReason);
                    const on = visible[layer.id] ?? false;
                    return (
                      <li key={layer.id} className="layers__item">
                        <label className="layers__toggle">
                          <input
                            type="checkbox"
                            checked={!disabled && on}
                            disabled={disabled}
                            onChange={() => setVisible((current) => ({ ...current, [layer.id]: !on }))}
                          />
                          <span className="layers__name">{layer.label}</span>
                          {disabled ? <span className="layers__badge">{MAP_COPY.unavailable}</span> : null}
                        </label>
                        <p className="layers__legend">
                          {disabled ? layer.unavailableReason : layer.legend}
                          {!disabled && layer.id === 'surface' && potentialBreakText
                            ? ` فواصل الفئات: ${potentialBreakText}.`
                            : null}
                          {!disabled && layer.id === 'surface' && !calibrated
                            ? ' الثقة منخفضة ولا معايرة على آبار معروفة النتيجة، فالسطح مُخفَّف ولا يُقرأ كدرجة جدوى.'
                            : null}
                          {!disabled && layer.id === 'slope' && slopeBreakText
                            ? ` فواصل الفئات: ${slopeBreakText}.`
                            : null}
                        </p>
                        <p className="layers__source">
                          <span>{layer.source}</span>
                          <span className="layers__scale">
                            {layer.id === 'coverage' ? coverageScale : layer.scale}
                          </span>
                        </p>
                      </li>
                    );
                  })}
                </ul>
              </li>
            );
          })}
        </ul>
      </div>

      <div className="card">
        <div className="map__fields">
          <label className="map__field">
            <span>{ar.map.lat}</span>
            <input
              inputMode="decimal"
              value={latText}
              onChange={(event) => setLatText(event.target.value)}
              placeholder="15.86000"
              dir="ltr"
            />
          </label>
          <label className="map__field">
            <span>{ar.map.lon}</span>
            <input
              inputMode="decimal"
              value={lonText}
              onChange={(event) => setLonText(event.target.value)}
              placeholder="44.03000"
              dir="ltr"
            />
          </label>
        </div>

        <div className="map__actions">
          <button type="button" className="button" onClick={applyManual}>
            {ar.map.applyCoords}
          </button>
          <button type="button" className="button" onClick={useGps} disabled={locating}>
            {locating ? ar.map.locating : ar.map.useGps}
          </button>
        </div>

        {message ? (
          <p className="map__message" role="alert">
            {message}
          </p>
        ) : null}

        {point ? (
          <div className="map__picked">
            <p className="map__selected" dir="ltr">
              {point.lat.toFixed(5)}, {point.lon.toFixed(5)}
            </p>
            <p className="map__score">
              {MAP_COPY.scoreHere}: <strong dir="ltr">{score ?? '—'}</strong> من 100
            </p>
            {selectedMask >= 2 ? <p className="map__warning">{ar.map.inSevere}</p> : null}
            <a
              className="button button--primary"
              href={hrefFor('/assessment', {
                lat: point.lat.toFixed(5),
                lon: point.lon.toFixed(5),
              })}
            >
              {MAP_COPY.openReport}
            </a>
          </div>
        ) : (
          <p className="map__note">{MAP_COPY.tapHint}</p>
        )}
      </div>
    </section>
  );
}
