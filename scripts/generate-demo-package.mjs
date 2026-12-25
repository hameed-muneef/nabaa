#!/usr/bin/env node
/**
 * يولّد حزمة منطقة تجريبية صغيرة تُشحن مع المستودع لتشغيل التدفق كاملًا بلا خادم.
 *
 * البيانات هنا مُصنَّعة رياضيًا: ليست قياسات، ولا تمثل أي موقع حقيقي.
 * الملف الناتج يحمل sample: true، والتطبيق يعرضه على أنه بيانات تجريبية.
 *
 * التشغيل: npm run demo:package
 */
import { createHash } from 'node:crypto';
import { mkdirSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';

const WIDTH = 40;
const HEIGHT = 40;
const CELL = 0.0025; // نحو 275 م عند خط عرض 15°
const WEST = 44.16;
const NORTH = 15.4;
const OUT = join(process.cwd(), 'public/packages/ye-demo-01.nabaa.json');

// مولّد أرقام شبه عشوائي ثابت البذرة، فالناتج نفسه في كل تشغيل.
let seed = 20261225;
const rand = () => {
  seed = (seed * 1664525 + 1013904223) % 4294967296;
  return seed / 4294967296;
};

const clamp = (value) => Math.max(0, Math.min(100, Math.round(value)));

/** كثافة الفوالق: ثلاثة خطوط مائلة. */
function faultDensity(row, col) {
  let score = 0;
  const lines = [
    { slope: 0.9, intercept: -4 },
    { slope: -0.6, intercept: 34 },
    { slope: 0.35, intercept: 8 },
  ];
  for (const line of lines) {
    const distance = Math.abs(col - (line.slope * row + line.intercept));
    score += Math.max(0, 60 - distance * 7);
  }
  return clamp(score + rand() * 6);
}

/** القرب من وادٍ رئيسي: شريط مائل عريض. */
function wadi(row, col) {
  const distance = Math.abs(row - col * 0.85 - 3);
  return clamp(100 - distance * 9 + rand() * 4);
}

/** ملاءمة الوحدة الصخرية: تزيد في وسط المنطقة وتقل عند الأطراف. */
function geology(row, col) {
  const dr = row - HEIGHT / 2;
  const dc = col - WIDTH / 2;
  const radius = Math.hypot(dr, dc);
  return clamp(85 - radius * 2.2 + rand() * 5);
}

const layers = [];
const pushLayer = (key, labelAr, kind, values, extra = {}) => {
  layers.push({
    key,
    labelAr,
    kind,
    source: 'بيانات مُصنَّعة (سكربت الحزمة التجريبية)',
    sourceDate: '2026-12-25',
    ...extra,
    values,
  });
};

const geologyValues = [];
const faultValues = [];
const wadiValues = [];
const potentialValues = [];

for (let row = 0; row < HEIGHT; row += 1) {
  for (let col = 0; col < WIDTH; col += 1) {
    const g = geology(row, col);
    const f = faultDensity(row, col);
    const w = wadi(row, col);
    geologyValues.push(g);
    faultValues.push(f);
    wadiValues.push(w);
    potentialValues.push(clamp(0.45 * f + 0.35 * w + 0.2 * g));
  }
}

// طبقة الحجب: 2 هبوط شديد في بقعة واحدة، 1 متوسط حولها، 0 في الباقي.
const maskValues = [];
for (let row = 0; row < HEIGHT; row += 1) {
  for (let col = 0; col < WIDTH; col += 1) {
    const distance = Math.hypot(row - 33, col - 33);
    if (distance <= 5) maskValues.push(2);
    else if (distance <= 8) maskValues.push(1);
    else maskValues.push(0);
  }
}

pushLayer('geology', 'ملاءمة الوحدة الصخرية', 'factor', geologyValues, {
  gaps: 'الخريطة الجيولوجية الحقيقية تحتاج رقمنة وتسجيلًا جغرافيًا.',
});
pushLayer('fault-density', 'كثافة الفوالق', 'factor', faultValues, {
  gaps: 'استخلاص الفوالق من نموذج الارتفاع يخلط بينها وبين حدود الظل والمدرجات.',
});
pushLayer('wadi', 'القرب من مسار الوادي', 'factor', wadiValues);
pushLayer('potential', 'الأولوية المركّبة', 'potential', potentialValues, {
  gaps: 'أوزان تجريبية غير معايرة على آبار حقيقية.',
});
pushLayer('subsidence', 'الهبوط الأرضي «لا تحفر هنا»', 'mask', maskValues, {
  gaps: 'لا قياسات InSAR حقيقية في هذه الحزمة؛ البقعة مُصنَّعة للاختبار.',
});

const payload = {
  schemaVersion: 1,
  packageVersion: '2026.12.1-demo',
  regionId: 'ye-demo-01',
  regionNameAr: 'منطقة تجريبية — شمال صنعاء (بيانات مُصنَّعة)',
  system: 'volcanic-highlands',
  bbox: {
    west: WEST,
    south: NORTH - HEIGHT * CELL,
    east: WEST + WIDTH * CELL,
    north: NORTH,
  },
  grid: { width: WIDTH, height: HEIGHT, cellSizeDeg: CELL },
  layers,
  weights: [
    { key: 'fault-density', weight: 0.45 },
    { key: 'wadi', weight: 0.35 },
    { key: 'geology', weight: 0.2 },
  ],
  wellBaseline: {
    count: 40,
    source: 'سجل آبار تجريبي مُولَّد للاختبار',
    note: 'العدد مُصنَّع، ولا يمثل آبارًا حقيقية.',
  },
  calibration: { calibrated: false, sampleSize: 0 },
  subsidence: {
    sourceAr: 'قياسات InSAR تجريبية (مُصنَّعة للاختبار)',
    periodAr: '2003-2011',
    maxRateCmPerYear: 30,
    severeThresholdCmPerYear: 14,
  },
  permitNotice: {
    textAr:
      'الحفر حتى 60 م لا يحتاج ترخيصًا، مع تعميق مرة واحدة 20 م، أي نحو 80 م عمليًا. ما فوق ذلك يحتاج إذنًا مسبقًا من فرع الهيئة العامة للموارد المائية في محافظتك. الرسوم والمدة غير معروفة لنا، فاسأل الفرع.',
    maxUnlicensedDepthM: 60,
    oneTimeDeepeningM: 20,
  },
  sample: true,
  builtAt: '2026-12-25T00:00:00.000Z',
};

const checksum = createHash('sha256').update(JSON.stringify(payload)).digest('hex');
mkdirSync(dirname(OUT), { recursive: true });
writeFileSync(OUT, JSON.stringify({ payload, checksum }));

const bytes = JSON.stringify({ payload, checksum }).length;
console.log(`wrote ${OUT}`);
console.log(`cells: ${WIDTH}x${HEIGHT}, layers: ${layers.length}, bytes: ${bytes}`);
console.log(`checksum: ${checksum}`);
