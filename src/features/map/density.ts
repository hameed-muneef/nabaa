/**
 * طبقات الكثافة: ثلاث صور 16-بت على شبكة 166 م، تُعرض كصور لا تُحسب في الدرجة.
 *
 * المصدر: GeoTIFF بمقياس 166 م في EPSG:32638 (UTM 38N)، ونقطة الارتساء
 * (366021.0653, 1769337.5687) أعلى اليسار، 227 عمودًا و235 صفًا. زوايا الصورة أدناه
 * هي إسقاط تلك النقطة وحوافها إلى WGS84، محسوبة بـ pyproj لا مكتوبة تقديرًا.
 *
 * القيم تُفكّ من الصورة بقاعدة المصدر: value = min + (px / 65535) × (max − min).
 * الرسم على canvas يهبط بالدقة إلى 8 بت، وهذا يكفي لطبقة عرض ملوّنة بفئات، ولا يُقرأ
 * منه رقم؛ القيم الكاملة تبقى في الملفات الأصلية.
 */

export interface DensityMeta {
  readonly id: string;
  readonly url: string;
  /** أدنى قيمة في الشبكة، كما أعلنها المصدر. */
  readonly min: number;
  /** أعلى قيمة في الشبكة، كما أعلنها المصدر. */
  readonly max: number;
  /** المتوسط والمئين 95 كما حسبهما المصدر، للعرض في المفتاح. */
  readonly mean: number;
  readonly p95: number;
  readonly unit: string;
}

/** الزوايا بأعلى/يمين/أسفل/يسار كما يريدها MapLibre: [خط الطول، خط العرض]. */
import type { Corners } from './surfaces';

export const DENSITY_CORNERS: Corners = [
  [43.74785, 15.99999],
  [44.09998, 16.00175],
  [44.10154, 15.64912],
  [43.75002, 15.6474],
];

export const DENSITY_LAYERS: readonly DensityMeta[] = [
  {
    id: 'drainage-density',
    url: `${import.meta.env.BASE_URL}layers/amran-density-drainage.png`,
    min: 0,
    max: 4.65,
    mean: 0.556,
    p95: 1.87,
    unit: 'كم/كم²',
  },
  {
    id: 'lineament-density-s1',
    url: `${import.meta.env.BASE_URL}layers/amran-density-lineament-s1.png`,
    min: 0,
    max: 16.8,
    mean: 3.23,
    p95: 6.6,
    unit: 'كم/كم²',
  },
  {
    id: 'lineament-density-s2',
    url: `${import.meta.env.BASE_URL}layers/amran-density-lineament-s2.png`,
    min: 0,
    max: 13.5,
    mean: 2.83,
    p95: 6.2,
    unit: 'كم/كم²',
  },
];

/** خمس فئات كمية بين الصفر والمئين 95؛ ما فوقه يُلوَّن بأغمق فئة. */
function ramp(t: number): [number, number, number] {
  const stops: Array<[number, number, number]> = [
    [255, 247, 224],
    [253, 214, 145],
    [244, 165, 96],
    [203, 96, 74],
    [125, 46, 62],
  ];
  const clamped = Math.max(0, Math.min(0.9999, t));
  const stop = stops[Math.floor(clamped * stops.length)];
  return stop ?? stops[0] ?? [255, 247, 224];
}

/**
 * يقرأ صورة الكثافة، يفكّ قيمها، ويعيد صورة ملوّنة جاهزة للعرض.
 * الصفر يبقى شفافًا كي لا يُقرأ «لا بيانات» على أنه «أدنى كثافة».
 */
export async function densityImageUrl(meta: DensityMeta, opacity: number): Promise<string | null> {
  if (typeof document === 'undefined') return null;
  const image = new Image();
  image.src = meta.url;
  try {
    await image.decode();
  } catch {
    return null;
  }
  const canvas = document.createElement('canvas');
  canvas.width = image.naturalWidth;
  canvas.height = image.naturalHeight;
  const context = canvas.getContext('2d');
  if (!context) return null;
  context.drawImage(image, 0, 0);
  const pixels = context.getImageData(0, 0, canvas.width, canvas.height);
  const span = meta.max - meta.min;
  const top = Math.max(meta.p95, meta.min + 1e-9);
  for (let index = 0; index < pixels.data.length; index += 4) {
    const grey = (pixels.data[index] ?? 0) / 255;
    const value = meta.min + grey * span;
    if (value <= meta.min + 1e-9) {
      pixels.data[index + 3] = 0;
      continue;
    }
    const [r, g, b] = ramp((value - meta.min) / (top - meta.min));
    pixels.data[index] = r;
    pixels.data[index + 1] = g;
    pixels.data[index + 2] = b;
    pixels.data[index + 3] = Math.round(255 * opacity);
  }
  context.putImageData(pixels, 0, 0);
  return canvas.toDataURL('image/png');
}
