/**
 * أسطح الخريطة: تُرسم مرة واحدة على canvas من شبكة الحزمة، ثم تُعرض كصورة.
 *
 * الحساب لا يجري لكل بكسل على الهاتف: الشبكة 267×333 محسوبة سلفًا في الحزمة، فنرسمها
 * كما هي. ودقة الخلية 166 م معلنة في المفتاح، فلا تُقرأ الصورة كأنها أدق مما هي.
 */

import { findLayer, valueAt, type RegionPackage } from '../../data/package-format';

export interface SurfaceOptions {
  /**
   * تُترك للتوافق فقط: الشفافية تُطبَّق على طبقة الخريطة (raster-opacity) لا داخل
   * الصورة، لأن حواف بلاطات الصورة الشفافة تُظهر لون الخلفية كخطوط بيضاء.
   */
  readonly opacity: number;
}

/** ألوان فئات الأولوية الخمس: من الرملي (منخفض) إلى الأخضر المزرق (مرتفع). */
const POTENTIAL_CLASSES: readonly [number, number, number][] = [
  [250, 240, 214],
  [213, 225, 199],
  [160, 200, 182],
  [86, 164, 152],
  [12, 96, 88],
];

function canvasFor(pkg: RegionPackage): HTMLCanvasElement {
  const { width, height } = pkg.payload.grid;
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  return canvas;
}

/** قيمة كمية واحدة من مصفوفة مرتّبة. الفراغ يعطي صفرًا، والمؤشر محصور داخل المصفوفة. */
function quantile(values: readonly number[], q: number): number {
  if (values.length === 0) return 0;
  const index = Math.min(values.length - 1, Math.max(0, Math.floor(q * values.length)));
  return values[index] ?? 0;
}

/** زوايا الصورة الأربع. نوع رباعي ثابت كي لا يُقرأ مؤشر غير موجود. */
export type Corners = readonly [
  readonly [number, number],
  readonly [number, number],
  readonly [number, number],
  readonly [number, number],
];

/** نسخة قابلة للتعديل كما يطلبها MapLibre، من زوايا ثابتة معروفة الطول. */
export function mutableCorners(corners: Corners): [[number, number], [number, number], [number, number], [number, number]] {
  return [
    [corners[0][0], corners[0][1]],
    [corners[1][0], corners[1][1]],
    [corners[2][0], corners[2][1]],
    [corners[3][0], corners[3][1]],
  ];
}

/** صورة الأولوية: تدرّج متصل، والحجب الشديد يُترك شفافًا لا يُلوَّن. */
export function potentialClassBreaks(pkg: RegionPackage): number[] {
  const potential = findLayer(pkg, 'potential');
  if (!potential) return [];
  const values = (potential["values"] as number[]).slice().sort((a, b) => a - b);
  return [0.2, 0.4, 0.6, 0.8].map((q) => quantile(values, q));
}

export function potentialSurfaceUrl(pkg: RegionPackage, _options: SurfaceOptions): string | null {
  if (typeof document === 'undefined') return null;
  const potential = findLayer(pkg, 'potential');
  if (!potential) return null;
  const severe = findLayer(pkg, 'subsidence');
  const { width, height } = pkg.payload.grid;
  const canvas = canvasFor(pkg);
  const context = canvas.getContext('2d');
  if (!context) return null;
  const image = context.createImageData(width, height);
  // خمس فئات كمية لا تدرّج متصل: التدرّج على مدى 45–57 كان يُقرأ غسيلًا باهتًا عند
  // شفافية 0.5، والفئات تُظهر البنية عند الشفافية نفسها، ولا تُقرأ كرقم دقيق — وهذا
  // أنسب لطبقة غير معايَرة.
  const breaks = potentialClassBreaks(pkg);
  for (let row = 0; row < height; row += 1) {
    for (let col = 0; col < width; col += 1) {
      const value = valueAt(potential, pkg.payload.grid, { row, col });
      const blocked = severe ? valueAt(severe, pkg.payload.grid, { row, col }) >= 2 : false;
      const index = (row * width + col) * 4;
      if (blocked) {
        image.data[index + 3] = 0;
        continue;
      }
      const klass = Math.min(
        POTENTIAL_CLASSES.length - 1,
        breaks.filter((limit) => value >= limit).length,
      );
      const colour = POTENTIAL_CLASSES[klass];
      if (!colour) continue;
      const [r, g, b] = colour;
      image.data[index] = r;
      image.data[index + 1] = g;
      image.data[index + 2] = b;
      image.data[index + 3] = 255;
    }
  }
  context.putImageData(image, 0, 0);
  return canvas.toDataURL('image/png');
}

/**
 * فواصل الفئات الكمية للانحدار: أربع فواصل تصنع خمس فئات.
 *
 * الانحدار في الحزمة معكوس ومطبَّع (0–100، الأعلى = الأقل انحدارًا)، ومداه الفعلي
 * 48–99، فتدرّج متصل على هذا المدى الضيق لا يميّز شيئًا. الفئات الكمية تُظهر
 * الترتيب النسبي، والمفتاح يطبع الفواصل كي لا يُقرأ اللون بلا رقم.
 */
/** صورة الهبوط: أصفر للمتوسط، أحمر للشديد، وشفاف حيث لا هبوط. */
export function subsidenceSurfaceUrl(pkg: RegionPackage, _options: SurfaceOptions): string | null {
  if (typeof document === 'undefined') return null;
  const layer = findLayer(pkg, 'subsidence');
  if (!layer) return null;
  const { width, height } = pkg.payload.grid;
  const canvas = canvasFor(pkg);
  const context = canvas.getContext('2d');
  if (!context) return null;
  const image = context.createImageData(width, height);
  for (let row = 0; row < height; row += 1) {
    for (let col = 0; col < width; col += 1) {
      const value = valueAt(layer, pkg.payload.grid, { row, col });
      const index = (row * width + col) * 4;
      if (value <= 0) {
        image.data[index + 3] = 0;
        continue;
      }
      const severe = value >= 2;
      image.data[index] = severe ? 190 : 232;
      image.data[index + 1] = severe ? 40 : 176;
      image.data[index + 2] = severe ? 40 : 40;
      image.data[index + 3] = 255;
    }
  }
  context.putImageData(image, 0, 0);
  return canvas.toDataURL('image/png');
}

export function slopeBreaks(pkg: RegionPackage): number[] {
  const layer = findLayer(pkg, 'slope');
  if (!layer) return [];
  const sorted = (layer["values"] as number[]).slice().sort((a, b) => a - b);
  return [0.2, 0.4, 0.6, 0.8].map((q) => quantile(sorted, q));
}

/** ألوان الفئات الخمس من الأشد انحدارًا (فاتح) إلى الأقل انحدارًا (غامق). */
const SLOPE_CLASSES: readonly [number, number, number][] = [
  [247, 244, 232],
  [227, 217, 184],
  [205, 185, 138],
  [176, 141, 94],
  [125, 92, 58],
];

/** صورة الانحدار: خمس فئات كمية، والخلايا المحجوبة تُترك شفافة. */
export function slopeSurfaceUrl(pkg: RegionPackage, _options: SurfaceOptions): string | null {
  if (typeof document === 'undefined') return null;
  const layer = findLayer(pkg, 'slope');
  if (!layer) return null;
  const severe = findLayer(pkg, 'subsidence');
  const breaks = slopeBreaks(pkg);
  const { width, height } = pkg.payload.grid;
  const canvas = canvasFor(pkg);
  const context = canvas.getContext('2d');
  if (!context) return null;
  const image = context.createImageData(width, height);
  for (let row = 0; row < height; row += 1) {
    for (let col = 0; col < width; col += 1) {
      const index = (row * width + col) * 4;
      const value = valueAt(layer, pkg.payload.grid, { row, col });
      const blocked = severe ? valueAt(severe, pkg.payload.grid, { row, col }) >= 2 : false;
      if (blocked) {
        image.data[index + 3] = 0;
        continue;
      }
      const klass = Math.min(
        SLOPE_CLASSES.length - 1,
        breaks.filter((limit) => value >= limit).length,
      );
      const colour = SLOPE_CLASSES[klass];
      if (!colour) continue;
      const [r, g, b] = colour;
      image.data[index] = r;
      image.data[index + 1] = g;
      image.data[index + 2] = b;
      image.data[index + 3] = 255;
    }
  }
  context.putImageData(image, 0, 0);
  return canvas.toDataURL('image/png');
}

/** إحداثيات الصورة كما يريدها MapLibre: الزوايا الأربع. */
/** حدود التصنيف الكمّي، تُعرض في المفتاح كي لا يُقرأ اللون بلا معنى. */
export function potentialBreaks(pkg: RegionPackage): number[] {
  const potential = findLayer(pkg, 'potential');
  if (!potential) return [];
  const values = (potential["values"] as number[]).slice().sort((a, b) => a - b);
  return Array.from({ length: 9 }, (_, index) => quantile(values, index / 9));
}

export function bboxCoordinates(pkg: RegionPackage): Corners {
  const { west, south, east, north } = pkg.payload.bbox;
  return [
    [west, north],
    [east, north],
    [east, south],
    [west, south],
  ];
}
