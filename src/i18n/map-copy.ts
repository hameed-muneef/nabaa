/** نصوص شاشة الخريطة: الطبقات ومفاتيحها ومصادرها. مفصولة عن ar.ts لأنها كثيرة ومترابطة. */

export const MAP_COPY = {
  title: 'الخريطة',
  lead: 'اختر طبقة أو أكثر، ثم المس أي مكان لتحسب درجته. الأرقام تظهر مع مصادرها، لأن بعضها خشن.',
  basemap: 'الخريطة الأساس',
  satellite: 'صور جوية',
  terrain: 'تضاريس',
  layers: 'الطبقات',
  legend: 'المفتاح',
  show: 'اعرض',
  hide: 'أخفِ',
  unavailable: 'غير متاحة',
  coverage: 'نطاق العمل',
  wells: 'الآبار الميدانية',
  referenceWells: 'السجل الوطني للآبار',
  selected: 'النقطة المختارة',
  scoreHere: 'درجة هذا الموضع',
  openReport: 'افتح التقرير',
  offlineNote: 'بلا شبكة تختفي صور الخريطة الأساس، وتبقى الطبقات المحسوبة والآبار والنطاق، فالعمل يستمر.',
  surfaceNote: (cellM: number) => `سطح الأولوية محسوب مسبقًا على شبكة ${cellM} م، ويُعرض كصورة لا يُعاد حسابه على الهاتف.`,
  tapHint: 'المس الخريطة لاختيار نقطة.',
} as const;

export interface MapLayerCopy {
  readonly id: string;
  readonly label: string;
  readonly legend: string;
  readonly source: string;
  readonly scale: string;
  readonly unavailableReason?: string;
}

export const LAYER_COPY: readonly MapLayerCopy[] = [
  {
    id: 'surface',
    label: 'سطح الفرز الأولي (ليس درجة جدوى)',
    legend: 'تدرّج من الرملي (منخفض) إلى الأخضر المزرق (مرتفع) على مدى القيم الفعلي 45–57 لا على 0–100، والخلية المحجوبة تُترك شفافة.',
    source: 'تركيب مرجَّح من الطبقات أدناه، بأوزان يضعها الخبير',
    scale: 'خلية 166 م',
  },
  {
    id: 'geology',
    label: 'الوحدة الصخرية',
    legend: 'ألوان GLiM من المستوى الأول، وكل وحدة بملاءمتها للتجميع. تُعرض داخل نطاق الحساب فقط، فما خارجه لا درجة له.',
    source: 'GLiM v1.0 — Hartmann & Moosdorf (2012)، CC BY 3.0',
    scale: '1:3,750,000 — كيلومترات لكل مضلع',
  },
  {
    id: 'structure',
    label: 'خطوط هيكلية',
    legend: 'خطوط مستخرجة آليًا من التضاريس، لا فوالق مرسومة. تُعرض داخل نطاق الحساب فقط.',
    source: 'استخراج Canny + Hough من SRTM عبر Earth Engine',
    scale: 'من DEM 120 م، وطول الخط ≥ 2 كم',
  },
  {
    id: 'drainage',
    label: 'شبكة التصريف',
    legend: '—',
    source: '—',
    scale: '—',
    unavailableReason: 'لا توجد طبقة تصريف في الحزمة. لا نرسم شبكة من عندنا.',
  },
  {
    id: 'subsidence',
    label: 'هبوط أرضي (InSAR)',
    legend: 'أصفر هبوط متوسط، وأحمر هبوط شديد. الأحمر «لا تحفر».',
    source: 'Sentinel-1 InSAR، معالجة ASF HyP3',
    scale: 'تجميع 640 م',
  },
  {
    id: 'slope',
    label: 'الانحدار',
    legend: 'الأغمق أقل انحدارًا (أفضل للحفر) والفاتح أشدّ. خمس فئات كمية لا تدرّج متصل، لأن المدى الفعلي ضيق.',
    source: 'SRTM 1-arc-second عبر Earth Engine',
    scale: '30 م مصدرًا، 166 م خلية',
  },
  {
    id: 'coverage',
    label: 'نطاق العمل',
    legend: 'حدود المنطقة التي نحسب فيها فقط. الحد المعلن 15.65–16.00 شمالًا، والبيانات تقع داخله على حواف خلايا كاملة.',
    source: 'نطاق المشروع مقصوصًا على الحزمة',
    scale: '⁦15.65–15.9167⁩ شمالًا، ⁦43.75–44.1⁩ شرقًا',
  },
  {
    id: 'wells',
    label: 'الآبار الميدانية',
    legend: 'أخضر ناجح، أحمر جاف، برتقالي جفت موسميًا، رمادي مهجور، أزرق بانتظار المراجعة.',
    source: 'بلاغات ميدانية، تمر بمراجعة مشرف',
    scale: 'موقع بلا دقة مسح معلنة',
  },
  {
    id: 'reference',
    label: 'السجل الوطني (NWRMIS)',
    legend: 'نقاط رمادية صغيرة: آبار أنتجت ماءً ومنسوبها معروف. ليست معايرة.',
    source: 'Yemen NWRMIS عبر Groundwater Relief',
    scale: '1,070 نقطة داخل النافذة',
  },
];
