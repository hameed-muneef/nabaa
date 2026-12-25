/**
 * قصّ الطبقات المتجهة على نطاق الحساب.
 *
 * خط التركيب أو وحدة صخرية ترسم خارج النطاق المحسوب تُقرأ كأنها داخل منطقة لها درجة،
 * ولا سبيل للمستخدم إلى التمييز. فتُقصّ الأشكال على مستطيل الحزمة قبل العرض: المضلعات
 * بقصّ ساذرلاند–هودجمان، والخطوط بتشذيب ليانغ–بارسكي مقطعًا مقطعًا.
 */

export interface ClipBBox {
  readonly west: number;
  readonly south: number;
  readonly east: number;
  readonly north: number;
}

type Position = [number, number];

interface GeometryLike {
  type: string;
  coordinates?: unknown;
}

interface FeatureLike {
  type: string;
  geometry?: GeometryLike | null;
  properties?: Record<string, unknown> | null;
}

interface CollectionLike {
  type: string;
  features?: FeatureLike[];
}

const EPS = 1e-12;

function insideEdge(point: Position, edge: 'west' | 'east' | 'south' | 'north', box: ClipBBox): boolean {
  switch (edge) {
    case 'west':
      return point[0] >= box.west - EPS;
    case 'east':
      return point[0] <= box.east + EPS;
    case 'south':
      return point[1] >= box.south - EPS;
    default:
      return point[1] <= box.north + EPS;
  }
}

function intersect(a: Position, b: Position, edge: 'west' | 'east' | 'south' | 'north', box: ClipBBox): Position {
  const [ax, ay] = a;
  const [bx, by] = b;
  if (edge === 'west' || edge === 'east') {
    const x = edge === 'west' ? box.west : box.east;
    const t = Math.abs(bx - ax) < EPS ? 0 : (x - ax) / (bx - ax);
    return [x, ay + t * (by - ay)];
  }
  const y = edge === 'south' ? box.south : box.north;
  const t = Math.abs(by - ay) < EPS ? 0 : (y - ay) / (by - ay);
  return [ax + t * (bx - ax), y];
}

/** قصّ مضلع (حلقة واحدة) على المستطيل. */
export function clipRing(ring: readonly Position[], box: ClipBBox): Position[] {
  const edges: Array<'west' | 'east' | 'south' | 'north'> = ['west', 'east', 'south', 'north'];
  let output: Position[] = ring.slice();
  for (const edge of edges) {
    const input = output;
    output = [];
    if (input.length === 0) break;
    for (let index = 0; index < input.length; index += 1) {
      const current = input[index];
      const previous = input[(index + input.length - 1) % input.length];
      if (!current || !previous) continue;
      const currentIn = insideEdge(current, edge, box);
      const previousIn = insideEdge(previous, edge, box);
      if (currentIn) {
        if (!previousIn) output.push(intersect(previous, current, edge, box));
        output.push(current);
      } else if (previousIn) {
        output.push(intersect(previous, current, edge, box));
      }
    }
  }
  return output;
}

/** تشذيب مقطع مستقيم على المستطيل (ليانغ–بارسكي). */
function clipSegment(a: Position, b: Position, box: ClipBBox): [Position, Position] | null {
  let t0 = 0;
  let t1 = 1;
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  const checks: Array<[number, number]> = [
    [-dx, a[0] - box.west],
    [dx, box.east - a[0]],
    [-dy, a[1] - box.south],
    [dy, box.north - a[1]],
  ];
  for (const [p, q] of checks) {
    if (Math.abs(p) < EPS) {
      if (q < 0) return null;
      continue;
    }
    const t = q / p;
    if (p < 0) {
      if (t > t1) return null;
      if (t > t0) t0 = t;
    } else {
      if (t < t0) return null;
      if (t < t1) t1 = t;
    }
  }
  return [
    [a[0] + t0 * dx, a[1] + t0 * dy],
    [a[0] + t1 * dx, a[1] + t1 * dy],
  ];
}

export function clipLine(coordinates: readonly Position[], box: ClipBBox): Position[][] {
  const pieces: Position[][] = [];
  for (let index = 1; index < coordinates.length; index += 1) {
    const from = coordinates[index - 1];
    const to = coordinates[index];
    if (!from || !to) continue;
    const clipped = clipSegment(from, to, box);
    if (!clipped) continue;
    const [start, end] = clipped;
    const last = pieces[pieces.length - 1];
    const tail = last ? last[last.length - 1] : undefined;
    if (last && tail && Math.abs(tail[0] - start[0]) < EPS && Math.abs(tail[1] - start[1]) < EPS) {
      last.push(end);
    } else {
      pieces.push([start, end]);
    }
  }
  return pieces;
}

function clipGeometry(geometry: GeometryLike, box: ClipBBox): GeometryLike | null {
  switch (geometry.type) {
    case 'LineString': {
      const pieces = clipLine(geometry.coordinates as Position[], box);
      if (pieces.length === 0) return null;
      if (pieces.length === 1) return { type: 'LineString', coordinates: pieces[0] };
      return { type: 'MultiLineString', coordinates: pieces };
    }
    case 'MultiLineString': {
      const pieces = (geometry.coordinates as Position[][]).flatMap((line) => clipLine(line, box));
      if (pieces.length === 0) return null;
      return { type: 'MultiLineString', coordinates: pieces };
    }
    case 'Polygon': {
      const rings = (geometry.coordinates as Position[][]).map((ring) => clipRing(ring, box)).filter((ring) => ring.length >= 3);
      if (rings.length === 0) return null;
      return { type: 'Polygon', coordinates: rings };
    }
    case 'MultiPolygon': {
      const polygons = (geometry.coordinates as Position[][][])
        .map((polygon) =>
          polygon.map((ring) => clipRing(ring, box)).filter((ring) => ring.length >= 3),
        )
        .filter((polygon) => polygon.length > 0);
      if (polygons.length === 0) return null;
      return { type: 'MultiPolygon', coordinates: polygons };
    }
    case 'Point':
      return insideEdge(geometry.coordinates as Position, 'west', box) &&
        insideEdge(geometry.coordinates as Position, 'east', box) &&
        insideEdge(geometry.coordinates as Position, 'south', box) &&
        insideEdge(geometry.coordinates as Position, 'north', box)
        ? geometry
        : null;
    default:
      return null;
  }
}

/** قصّ مجموعة GeoJSON كاملة على المستطيل، مع إبقاء الخصائص. */
export function clipGeoJsonToBBox(raw: unknown, box: ClipBBox): CollectionLike {
  const empty: CollectionLike = { type: 'FeatureCollection', features: [] };
  if (!raw || typeof raw !== 'object') return empty;
  const collection = raw as CollectionLike;
  if (collection.type !== 'FeatureCollection' || !Array.isArray(collection.features)) return empty;
  const features: FeatureLike[] = [];
  for (const feature of collection.features) {
    if (!feature || feature.type !== 'Feature' || !feature.geometry) continue;
    const geometry = clipGeometry(feature.geometry, box);
    if (!geometry) continue;
    features.push({ type: 'Feature', geometry, properties: feature.properties ?? {} });
  }
  return { type: 'FeatureCollection', features };
}
