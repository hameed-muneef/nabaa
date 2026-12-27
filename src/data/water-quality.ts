/**
 * ملوحة المياه: قراءات التوصيل الكهربائي الوطنية من شبكة NWRMIS.
 *
 * الملف ليس طبقة آبار: مواقع المراقبة هذه ليست آبار السجل. 400 من 400 نقطة
 * مفحوصة داخل حوض صنعاء لم يكن لأي منها بئر مسجّل على بعد 200 متر. فما يقال
 * هنا «آبار مراقبة» لا «آبار»، ولا يُدمج الملفان.
 *
 * رقم البطاقة وسيط وسائط الآبار: لكل بئر مراقبة داخل الدائرة وسيطه هو، ثم وسيط
 * تلك الوسائط. الوسيط المجمّع (كل القراءات) يُعاد أيضًا لأنه يوزن البئر بعدد
 * زياراته، والزيارات ليست عشوائية. اللوحة تطبع الرقمين حين يفترقان، والتطبيق
 * يقرّر من الرقمين لا من رقم محسوب مسبقًا.
 */

export interface WaterQualityFile {
  readonly schemaVersion: number;
  readonly source: string;
  readonly unit: string;
  readonly statistic: string;
  readonly choice: string;
  readonly notes: {
    readonly boundaries: string;
    readonly recentClause: string;
  };
  readonly limits: {
    readonly medianReadingYear: number | null;
    readonly recentYearThreshold: number;
    readonly recentWellCount: number;
    readonly readingCount: number;
    readonly wellCount: number;
    readonly recentReadingShare: number | null;
    readonly coverageNote: string;
  };
  readonly dropped: {
    readonly noEc: number;
    readonly noYear: number;
    readonly constantWells: {
      readonly wells: number;
      readonly readings: number;
      readonly values: readonly number[];
      readonly ids: readonly string[];
    };
  };
  readonly sourceLayers?: {
    readonly queriedAt: string;
    readonly waterQuality: {
      readonly name: string;
      readonly url: string;
      readonly totalRows: number;
      readonly rowsWithoutCoordinates: number;
      readonly note: string;
    };
    readonly wellPoints: {
      readonly name: string;
      readonly url: string;
      readonly totalPoints: number;
      readonly note: string;
    };
    readonly governorates: readonly {
      readonly name: string;
      readonly wqRows: number;
      readonly wellPoints: number;
    }[];
    readonly outside: { readonly wqRows: number; readonly wellPoints: number };
    readonly boundarySource: string;
  };
  readonly basinDryRates?: {
    readonly bands: readonly string[];
    readonly bandEdgesM: readonly number[];
    readonly joinRadiusM: number;
    readonly rateDefinition: string;
    readonly joinedWells: number;
    readonly registerWells: number;
    readonly byType: Readonly<
      Record<
        string,
        readonly {
          readonly band: string;
          readonly dry: number;
          readonly operating: number;
          readonly abandoned: number;
          readonly intermittent: number;
          readonly blank: number;
          readonly total: number;
        }[]
      >
    >;
    readonly sources: Record<string, unknown>;
    readonly note: string;
  };
  readonly governorates: {
    readonly source: string;
    readonly items: readonly {
      readonly name: string;
      readonly hasSites: boolean;
      readonly wells: number;
    }[];
    readonly outside: number;
    readonly note: string;
  };
  readonly arrays: {
    readonly lonE5: string;
    readonly latE5: string;
    readonly readingCount: string;
    readonly readings: string;
  };
  readonly readingFields: readonly string[];
}

export interface SalinitySummary {
  readonly radiusM: number;
  /** عدد الآبار المراقبة داخل الدائرة. */
  readonly wells: number;
  /** عدد القراءات داخل الدائرة، وهو مقام الوسيط المجمّع. */
  readonly readings: number;
  /** رقم البطاقة: وسيط وسائط الآبار. */
  readonly perWellMedianEc: number;
  /** الرقم الثاني: وسيط كل القراءات المجمّعة. */
  readonly pooledMedianEc: number;
  /** وسيط سنوات الآبار التي دخلت الوسيط، لا سنوات كل القراءات. */
  readonly perWellMedianYear: number;
  /** وسيط أحدث سنة لكل بئر: هذه هي السنة التي تُطبع على البطاقة. */
  readonly medianLatestYear: number;
  readonly latestYearP10: number;
  readonly latestYearP90: number;
  readonly pooledMedianYear: number;
  /** آبار آخر قراءة لها 2010 أو بعدها. */
  readonly recentWells: number;
  /** وسيط وسائط الآبار الحديثة: رقم البطاقة للبند الحديث. */
  readonly recentPerWellMedianEc: number | null;
  /** وسيط كل القراءات الحديثة: الرقم الثاني للبند الحديث. */
  readonly recentPooledMedianEc: number | null;
  /** أقل من عشرة آبار حديثة لا يكفي لطبع رقم حديث. */
  readonly recentUsable: boolean;
}

// المسار من قاعدة النشر لا من جذر النطاق، كما تفعل الحزم.
const BASE = import.meta.env.BASE_URL;
export const WATER_QUALITY_URL = `${BASE}data/national-water-quality.nwq.json`;

const RECENT_YEAR = 2010;
const MIN_RECENT_WELLS = 10;
const BUCKET_DEG = 0.05;

function decodeBase64(base64: string): Uint8Array {
  const binary = atob(base64);
  const bytes = new Uint8Array(binary.length);
  for (let index = 0; index < binary.length; index += 1) bytes[index] = binary.charCodeAt(index);
  return bytes;
}

function median(values: number[]): number {
  if (values.length === 0) return Number.NaN;
  const sorted = [...values].sort((a, b) => a - b);
  const middle = sorted.length >> 1;
  return sorted.length % 2 === 1 ? sorted[middle]! : (sorted[middle - 1]! + sorted[middle]!) / 2;
}

/** مئين على قائمة مرتّبة، بالاستيفاء الخطي: p10 وp90 ليُرى العرض لا وسطه فقط. */
function percentile(sorted: number[], fraction: number): number {
  if (sorted.length === 0) return Number.NaN;
  const position = (sorted.length - 1) * fraction;
  const low = Math.floor(position);
  const high = Math.ceil(position);
  return sorted[low]! + (sorted[high]! - sorted[low]!) * (position - low);
}

export interface LoadedWaterQuality {
  readonly meta: WaterQualityFile;
  readonly lon: Int32Array;
  readonly lat: Int32Array;
  readonly offsets: Uint32Array;
  readonly counts: Uint16Array;
  readonly ec: Uint16Array;
  readonly year: Uint16Array;
  readonly buckets: Map<string, number[]>;
}

export function loadWaterQuality(file: WaterQualityFile): LoadedWaterQuality {
  const lonBytes = decodeBase64(file.arrays.lonE5);
  const latBytes = decodeBase64(file.arrays.latE5);
  const countBytes = decodeBase64(file.arrays.readingCount);
  const readingBytes = decodeBase64(file.arrays.readings);

  const lon = new Int32Array(lonBytes.buffer, lonBytes.byteOffset, lonBytes.byteLength / 4);
  const lat = new Int32Array(latBytes.buffer, latBytes.byteOffset, latBytes.byteLength / 4);
  const counts = new Uint16Array(countBytes.buffer, countBytes.byteOffset, countBytes.byteLength / 2);

  const readingCount = readingBytes.byteLength / 5;
  const wellIndex = new Uint16Array(readingCount);
  const ec = new Uint16Array(readingCount);
  const year = new Uint16Array(readingCount);
  const view = new DataView(readingBytes.buffer, readingBytes.byteOffset, readingBytes.byteLength);
  for (let index = 0; index < readingCount; index += 1) {
    wellIndex[index] = view.getUint16(index * 5, true);
    ec[index] = view.getUint16(index * 5 + 2, true);
    year[index] = view.getUint8(index * 5 + 4) + 1900;
  }

  // إزاحات تراكمية: قراءات البئر شريحة متصلة مرتّبة بمؤشّره.
  const offsets = new Uint32Array(counts.length + 1);
  for (let index = 0; index < counts.length; index += 1) {
    offsets[index + 1] = offsets[index]! + counts[index]!;
  }

  // فهرسة دلوّية عند التحميل: 0.05° نحو 5.5 كم، فيقع استعلام 10 كم في 5×5 دلاء.
  const buckets = new Map<string, number[]>();
  for (let index = 0; index < lon.length; index += 1) {
    const key = `${Math.floor(lat[index]! / 1e5 / BUCKET_DEG)},${Math.floor(lon[index]! / 1e5 / BUCKET_DEG)}`;
    const bucket = buckets.get(key);
    if (bucket) bucket.push(index);
    else buckets.set(key, [index]);
  }

  return { meta: file, lon, lat, offsets, counts, ec, year, buckets };
}

/** ملخّص الملوحة داخل دائرة، أو null إن لم يكن فيها بئر مراقب واحد. */
export function salinityNearby(
  data: LoadedWaterQuality,
  point: { lat: number; lon: number },
  radiusM: number,
): SalinitySummary | null {
  const reach = Math.ceil(radiusM / 1000 / (BUCKET_DEG * 111.32)) + 1;
  const latCell = Math.floor(point.lat / BUCKET_DEG);
  const lonCell = Math.floor(point.lon / BUCKET_DEG);
  const cosLat = Math.cos((point.lat * Math.PI) / 180);

  const inside: number[] = [];
  for (let row = latCell - reach; row <= latCell + reach; row += 1) {
    for (let col = lonCell - reach; col <= lonCell + reach; col += 1) {
      const bucket = data.buckets.get(`${row},${col}`);
      if (!bucket) continue;
      for (const well of bucket) {
        const dy = (data.lat[well]! / 1e5 - point.lat) * 111_320;
        const dx = (data.lon[well]! / 1e5 - point.lon) * 111_320 * cosLat;
        if (dx * dx + dy * dy <= radiusM * radiusM) inside.push(well);
      }
    }
  }
  if (inside.length === 0) return null;

  const perWellEc: number[] = [];
  const perWellYear: number[] = [];
  const perWellLatestYear: number[] = [];
  const pooledEc: number[] = [];
  const pooledYear: number[] = [];
  const recentPerWellEc: number[] = [];
  const recentPooledEc: number[] = [];
  let recentWells = 0;

  for (const well of inside) {
    const from = data.offsets[well]!;
    const to = data.offsets[well + 1]!;
    const wellEc: number[] = [];
    const wellYear: number[] = [];
    const wellRecentEc: number[] = [];
    let latestYear = 0;
    for (let index = from; index < to; index += 1) {
      const value = data.ec[index]!;
      const readingYear = data.year[index]!;
      wellEc.push(value);
      wellYear.push(readingYear);
      pooledEc.push(value);
      pooledYear.push(readingYear);
      if (readingYear > latestYear) latestYear = readingYear;
      if (readingYear >= RECENT_YEAR) wellRecentEc.push(value);
    }
    perWellEc.push(median(wellEc));
    perWellYear.push(median(wellYear));
    perWellLatestYear.push(latestYear);
    if (latestYear >= RECENT_YEAR) {
      recentWells += 1;
      recentPerWellEc.push(median(wellRecentEc));
      for (const value of wellRecentEc) recentPooledEc.push(value);
    }
  }
  if (pooledEc.length === 0) return null;

  const latestYears = [...perWellLatestYear].sort((a, b) => a - b);

  return {
    radiusM,
    wells: inside.length,
    readings: pooledEc.length,
    perWellMedianEc: Math.round(median(perWellEc)),
    pooledMedianEc: Math.round(median(pooledEc)),
    perWellMedianYear: Math.round(median(perWellYear)),
    medianLatestYear: Math.round(median(perWellLatestYear)),
    latestYearP10: Math.round(percentile(latestYears, 0.1)),
    latestYearP90: Math.round(percentile(latestYears, 0.9)),
    pooledMedianYear: Math.round(median(pooledYear)),
    recentWells,
    recentPerWellMedianEc:
      recentPerWellEc.length > 0 ? Math.round(median(recentPerWellEc)) : null,
    recentPooledMedianEc: recentPooledEc.length > 0 ? Math.round(median(recentPooledEc)) : null,
    recentUsable: recentWells >= MIN_RECENT_WELLS,
  };
}

export type WaterQualityLoad =
  | { readonly ok: true; readonly data: LoadedWaterQuality }
  | { readonly ok: false; readonly error: string };

/**
 * يجلب الملف الوطني مرة واحدة ويحلّه. الملف ليس في التثبيت المسبق: 943 كيلوبايت
 * لا تُدفع في أول تشغيل لمن لا يسأل عن الملوحة، ويُحفظ بعد أول قراءة ليعمل بلا شبكة.
 */
export async function fetchWaterQuality(
  url: string = WATER_QUALITY_URL,
): Promise<WaterQualityLoad> {
  let response: Response;
  try {
    response = await fetch(url);
  } catch {
    return { ok: false, error: 'تعذر قراءة ملف الملوحة من التطبيق.' };
  }
  if (!response.ok) {
    return { ok: false, error: `ملف الملوحة غير موجود (${response.status}).` };
  }
  try {
    return { ok: true, data: loadWaterQuality((await response.json()) as WaterQualityFile) };
  } catch {
    return { ok: false, error: 'ملف الملوحة غير مقروء.' };
  }
}

/**
 * أقرب موقع رصد، بالأمتار، حين لا يقع في الدائرة موقع.
 *
 * الغياب يحتاج اتجاهًا لا جدارًا: «وأقرب موقع رصد على ١٢ كم» تقول للقارئ أين
 * ينظر، ولا تحمل رقم ملوحة فلا تُقرأ كقول عن الماء تحت قدميه. والبحث يتوسّع
 * في دلاء 0.05° حتى يجد، ويتوقّف حين يصير ما بقي أبعد مما وجد.
 */
export function nearestMonitoredWellM(
  data: LoadedWaterQuality,
  point: { lat: number; lon: number },
  maxM = 800_000,
): number | null {
  const cosLat = Math.cos((point.lat * Math.PI) / 180);
  const bucketM = BUCKET_DEG * 111.32 * 1000;
  const maxRing = Math.ceil(maxM / bucketM) + 1;
  const latCell = Math.floor(point.lat / BUCKET_DEG);
  const lonCell = Math.floor(point.lon / BUCKET_DEG);
  let best = Number.POSITIVE_INFINITY;

  for (let ring = 0; ring <= maxRing; ring += 1) {
    for (let row = latCell - ring; row <= latCell + ring; row += 1) {
      for (let col = lonCell - ring; col <= lonCell + ring; col += 1) {
        const onEdge = Math.abs(row - latCell) === ring || Math.abs(col - lonCell) === ring;
        if (!onEdge) continue;
        const bucket = data.buckets.get(`${row},${col}`);
        if (!bucket) continue;
        for (const well of bucket) {
          const dy = (data.lat[well]! / 1e5 - point.lat) * 111_320;
          const dx = (data.lon[well]! / 1e5 - point.lon) * 111_320 * cosLat;
          const distance = Math.hypot(dx, dy);
          if (distance < best) best = distance;
        }
      }
    }
    // ما تبقى من الدلاء أبعد من ring دلاء، فإذا وجدنا أقرب من ذلك فلا داعي للتوسّع.
    if (best <= ring * bucketM) break;
  }

  return best <= maxM ? Math.round(best) : null;
}
