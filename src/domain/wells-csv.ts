/**
 * استيراد وتصدير الآبار بصيغة CSV، مع تحقق صفًا صفًا.
 *
 * الاستيراد لا يقبل صفًا صامتًا: كل صف يُفحص بنفس قواعد الاستمارة، ويُعاد كل صف مرفوض
 * برقم سطره وسببه. والصفوف المقبولة تدخل الطابور كبلاغات، فتمرّ بمراجعة المشرف كأي بئر.
 */

import {
  COORDINATE_TYPE_LABELS,
  INFORMATION_SOURCE_LABELS,
  OUTCOME_LABELS,
  validateSubmission,
  type InformationSource,
  type ValidatedSubmission,
  type WellOutcome,
} from './well-submission';

export const CSV_COLUMNS = [
  'lat',
  'lon',
  'coordinate_type',
  'status',
  'depth_m',
  'water_level_m',
  'water_level_date',
  'yield_lps',
  'rock_type',
  'salinity_ec',
  'drilled_on',
  'information_source',
  'accuracy_m',
  'note',
] as const;

export interface CsvRowResult {
  readonly line: number;
  readonly raw: Record<string, string>;
  readonly value: ValidatedSubmission | null;
  readonly errors: readonly string[];
}

export interface CsvParseResult {
  readonly rows: readonly CsvRowResult[];
  readonly accepted: number;
  readonly rejected: number;
}

const OUTCOME_BY_TEXT: Record<string, WellOutcome> = {
  success: 'success',
  'منتجة': 'success',
  'منتج': 'success',
  weak: 'weak',
  'ضعيفة': 'weak',
  dry: 'dry',
  'جافة': 'dry',
  'جاف': 'dry',
  dried_later: 'dried_later',
  'جفت لاحقًا': 'dried_later',
  salty: 'salty',
  'مالحة': 'salty',
};

const COORDINATE_BY_TEXT: Record<string, string> = Object.fromEntries(
  Object.entries(COORDINATE_TYPE_LABELS).flatMap(([key, label]) => [
    [key, key],
    [label, key],
  ]),
) as Record<string, string>;

const SOURCE_BY_TEXT: Record<string, InformationSource> = Object.fromEntries(
  Object.entries(INFORMATION_SOURCE_LABELS).map(([key, label]) => [label, key as InformationSource]),
) as Record<string, InformationSource>;

function splitLine(line: string): string[] {
  const cells: string[] = [];
  let current = '';
  let quoted = false;
  for (let index = 0; index < line.length; index += 1) {
    const char = line[index];
    if (char === '"') {
      if (quoted && line[index + 1] === '"') {
        current += '"';
        index += 1;
      } else {
        quoted = !quoted;
      }
    } else if (char === ',' && !quoted) {
      cells.push(current);
      current = '';
    } else {
      current += char;
    }
  }
  cells.push(current);
  return cells.map((cell) => cell.trim());
}

function numberOrNull(raw: string | undefined): number | null {
  if (!raw) return null;
  const normalised = raw
    .replace(/[٠-٩]/g, (digit) => String('٠١٢٣٤٥٦٧٨٩'.indexOf(digit)))
    .replace(/[,\s]/g, '');
  const value = Number(normalised);
  return Number.isFinite(value) ? value : null;
}

/** يقرأ CSV نصيًا ويعيد كل صف مع حكمه. لا يرمي استثناء على صف فاسد. */
export function parseWellsCsv(text: string): CsvParseResult {
  const lines = text.split(/\r?\n/).filter((line) => line.trim() !== '');
  if (lines.length === 0) return { rows: [], accepted: 0, rejected: 0 };

  const header = splitLine(lines[0] ?? '').map((cell) => cell.toLowerCase());
  const hasHeader = header.includes('lat') && header.includes('lon');
  const columns = hasHeader ? header : [...CSV_COLUMNS];
  const body = hasHeader ? lines.slice(1) : lines;
  const offset = hasHeader ? 2 : 1;

  const rows: CsvRowResult[] = [];
  body.forEach((line, index) => {
    const cells = splitLine(line);
    const raw: Record<string, string> = {};
    columns.forEach((column, position) => {
      raw[column] = cells[position] ?? '';
    });
    const outcomeText = (raw.status ?? '').toLowerCase();
    const outcome = OUTCOME_BY_TEXT[outcomeText] ?? OUTCOME_BY_TEXT[raw.status ?? ''] ?? null;
    const sourceText = raw.information_source ?? '';
    const informationSource =
      SOURCE_BY_TEXT[sourceText] ?? (sourceText in INFORMATION_SOURCE_LABELS
        ? (sourceText as InformationSource)
        : null);

    const coordinateText = raw.coordinate_type ?? '';
    const coordinateType =
      COORDINATE_BY_TEXT[coordinateText] ??
      COORDINATE_BY_TEXT[coordinateText.toLowerCase()] ??
      null;
    const lat = numberOrNull(raw.lat);
    const lon = numberOrNull(raw.lon);
    const result = validateSubmission({
      outcome,
      lat,
      lon,
      accuracyM: numberOrNull(raw.accuracy_m),
      depthM: numberOrNull(raw.depth_m),
      waterDepthM: numberOrNull(raw.water_level_m),
      waterLevelDate: raw.water_level_date || null,
      yieldLps: numberOrNull(raw.yield_lps),
      rockType: raw.rock_type || null,
      informationSource,
      drilledOn: raw.drilled_on || null,
      note: raw.note ?? '',
      contributorRef: null,
      coordinateType,
    });

    const errors = result.ok ? [] : [...result.errors];
    if (!outcome) errors.unshift('حالة البئر غير مفهومة. استخدم: منتجة، ضعيفة، جافة، جفت لاحقًا.');
    rows.push({
      line: index + offset,
      raw,
      value: result.ok && outcome ? { ...result.value, outcome } : null,
      errors,
    });
  });

  return {
    rows,
    accepted: rows.filter((row) => row.value !== null).length,
    rejected: rows.filter((row) => row.value === null).length,
  };
}

function escapeCell(value: string): string {
  return /[",\n]/.test(value) ? `"${value.replace(/"/g, '""')}"` : value;
}

function outcomeKeyOf(label: string): string {
  const entry = Object.entries(OUTCOME_LABELS).find(([, text]) => text === label);
  return entry ? entry[0] : label;
}

/** تصدير: نفس الأعمدة التي يقرأها الاستيراد، فتكون الدورة كاملة. */
export function wellsToCsv(
  rows: readonly {
    readonly lat: number;
    readonly lon: number;
    readonly outcome: string;
    readonly depthM?: number | null;
    readonly waterDepthM?: number | null;
    readonly waterLevelDate?: string | null;
    readonly yieldLps?: number | null;
    readonly rockType?: string | null;
    readonly drilledOn?: string | null;
    readonly note?: string | null;
    readonly accuracyM?: number | null;
    readonly informationSource?: string | null;
    readonly coordinateType?: string | null;
  }[],
): string {
  const lines = [CSV_COLUMNS.join(',')];
  for (const row of rows) {
    lines.push(
      [
        String(row.lat),
        String(row.lon),
        row.coordinateType ?? '',
        outcomeKeyOf(row.outcome),
        row.depthM ?? '',
        row.waterDepthM ?? '',
        row.waterLevelDate ?? '',
        row.yieldLps ?? '',
        row.rockType ?? '',
        '',
        row.drilledOn ?? '',
        row.informationSource ?? '',
        row.accuracyM ?? '',
        row.note ?? '',
      ]
        .map((cell) => escapeCell(String(cell)))
        .join(','),
    );
  }
  return `${lines.join('\n')}\n`;
}
