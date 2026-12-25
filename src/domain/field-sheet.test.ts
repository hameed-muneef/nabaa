/**
 * الدورة الكاملة للورقة الميدانية: الملف المرفق يُقرأ كما هو، ويصل كل حقل إلى مكانه.
 *
 * الورقة التي تُوزَّع على الميدان ليست نصًا للقراءة فقط: ملفها مثال حقيقي يجب أن يقبله
 * الاستيراد بلا تصحيح يدوي. هذا الاختبار يثبت ذلك على الملف نفسه، لا على نموذج في الذاكرة.
 */

import { readFileSync } from 'node:fs';
import { join } from 'node:path';

import { describe, expect, it } from 'vitest';

import { CSV_COLUMNS, parseWellsCsv, wellsToCsv } from './wells-csv';

const EXAMPLE = readFileSync(join(process.cwd(), 'public/templates/nabaa-field-sheet-example.csv'), 'utf8');

describe('ورقة الميدان: الملف المرفق يُستورد كما هو', () => {
  it('يقبل كل صف بلا تصحيح يدوي', () => {
    const result = parseWellsCsv(EXAMPLE);
    expect(result.rows).toHaveLength(3);
    expect(result.rejected).toBe(0);
    expect(result.accepted).toBe(3);
  });

  it('كل حقل يصل إلى مكانه كما كُتب في الورقة', () => {
    const result = parseWellsCsv(EXAMPLE);
    const [first, second, third] = result.rows.map((row) => row.value);
    expect(first).toBeTruthy();
    expect(first?.outcome).toBe('success');
    expect(first?.lat).toBeCloseTo(15.78021, 6);
    expect(first?.lon).toBeCloseTo(43.95173, 6);
    expect(first?.coordinateType).toBe('read_from_map');
    expect(first?.depthM).toBe(300);
    expect(first?.waterDepthM).toBe(210);
    expect(first?.waterLevelDate).toBe('2024-03');
    expect(first?.yieldLps).toBe(12);
    expect(first?.rockType).toBe('حجر جيري (مجموعة عمران)');
    expect(first?.drilledOn).toBe('2022');
    expect(first?.informationSource).toBe('owner');
    expect(first?.note).toContain('حوالي 300');

    // بئر جافة: بلا منسوب وبلا تاريخ، والمجهول يبقى مجهولًا لا صفرًا.
    expect(second?.outcome).toBe('dry');
    expect(second?.waterDepthM).toBeNull();
    expect(second?.waterLevelDate).toBeNull();
    expect(second?.yieldLps).toBeNull();
    expect(second?.informationSource).toBe('driller');

    // موقع من الهاتف: النوع يبقى قياسًا لا قراءة، والدقة تُحفظ.
    expect(third?.coordinateType).toBe('measured_gps');
    expect(third?.accuracyM).toBe(9);
    expect(third?.outcome).toBe('weak');
  });

  it('التصدير من التطبيق يعيد نفس الملف قابلًا للقراءة', () => {
    const parsed = parseWellsCsv(EXAMPLE);
    const exported = wellsToCsv(
      parsed.rows.flatMap((row) => {
        const value = row.value;
        if (!value || value.lat === null || value.lon === null) return [];
        return [
          {
              lat: value.lat,
              lon: value.lon,
              outcome: value.outcome,
              depthM: value.depthM,
              waterDepthM: value.waterDepthM,
              waterLevelDate: value.waterLevelDate,
              yieldLps: value.yieldLps,
              rockType: value.rockType,
              drilledOn: value.drilledOn,
              note: value.note,
              accuracyM: value.accuracyM,
              informationSource: value.informationSource,
              coordinateType: value.coordinateType,
          },
        ];
      }),
    );
    expect(exported.split('\n')[0]).toBe(CSV_COLUMNS.join(','));
    const again = parseWellsCsv(exported);
    expect(again.rejected).toBe(0);
    expect(again.rows.map((row) => row.value?.depthM)).toEqual([300, 420, 180]);
    expect(again.rows.map((row) => row.value?.coordinateType)).toEqual([
      'read_from_map',
      'read_from_map',
      'measured_gps',
    ]);
  });
});
