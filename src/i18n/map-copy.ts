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
  evidence: {
    open: 'ما تعرفه الخريطة',
    close: 'إغلاق',
    title: 'ما تعرفه الخريطة',
    intro:
      'سطح الأولوية خريطة أولوية إقليمية، مبنية على أولوية هيدروجيولوجية معقولة: مصدر، وخزان، ووصول. ' +
      'وهي ليست متنبئًا مُتحقَّقًا، وليست أداة اختيار موضع. الاختيار بين موضعين على بعد كيلومترين يحتاج مسحًا محليًا.',
    wellsHeading: 'الآبار التي يُفحص مقابلها',
    validationHeading: 'نتيجة التحقق',
    layersHeading: 'أساس الطبقات',
    extentHeading: 'النطاق وتاريخ البناء',
    noWells: 'لا سجل ميداني متاح الآن، فلا يُفحص السطح مقابل شيء.',
    basis: {
      measured: 'مقيسة',
      mapped: 'مرسومة من خريطة',
      derived: 'مشتقة',
      proxy: 'مؤشر غير مباشر (proxy)',
    },
    basisNote: 'المؤشرات غير المباشرة تُسهم في الترتيب ولا تُقاس كالمقيسة.',
    built: 'بُني في',
    measuredAgainst: 'قيس على بصمة الحزمة وقت القياس',
  },
  groupsLead: 'ثلاث طبقات تجيب على السؤال: سطح الفرز، والآبار، والنطاق. وما بعدها سياق وقيد، مطفأ حتى تحتاجه.',
  groups: {
    answer: 'ما يجيب على السؤال',
    context: 'سياق يفسّر الشكل',
    density: 'كثافات مكانية (لا تدخل الدرجة)',
    limits: 'قيود وموانع ومراجع',
  },
} as const;

export type LayerGroup = 'answer' | 'context' | 'density' | 'limits';

export interface MapLayerCopy {
  readonly id: string;
  readonly group: LayerGroup;
  readonly label: string;
  readonly legend: string;
  readonly source: string;
  readonly scale: string;
  readonly unavailableReason?: string;
}

export const LAYER_COPY: readonly MapLayerCopy[] = [
  {
    id: 'surface',
    group: 'answer',
    label: 'سطح الفرز الأولي (ليس درجة جدوى)',
    legend: 'خمس فئات كمية من الرملي (أدنى) إلى الأخضر المزرق (أعلى)، لا تدرّج متصل، فالفئة تُقرأ ترتيبًا لا رقمًا. والخلية المحجوبة تُترك شفافة.',
    source: 'تركيب مرجَّح من الطبقات أدناه، بأوزان يضعها الخبير',
    scale: 'خلية 166 م',
  },
  {
    id: 'wells',
    group: 'answer',
    label: 'الآبار الميدانية',
    legend: 'دائرة ممتلئة = سجل معتمد، ولونها النتيجة: أخضر ناجح، أحمر جاف، برتقالي جفت موسميًا، رمادي مهجور. ودائرة مفرّغة بإطار ملوّن = ادّعاء لم يُراجَع بعد، والحجم واحد في الحالتين.',
    source: 'بلاغات ميدانية، تمر بمراجعة مشرف',
    scale: 'موقع بلا دقة مسح معلنة',
  },
  {
    id: 'coverage',
    group: 'answer',
    label: 'نطاق العمل',
    legend: 'حدود المنطقة التي نحسب فيها فقط. الحد المعلن 15.65–16.00 شمالًا، والبيانات تقع داخله على حواف خلايا كاملة.',
    source: 'نطاق المشروع مقصوصًا على الحزمة',
    scale: '⁦15.651124–15.998689⁩ شمالًا، ⁦43.750936–44.1⁩ شرقًا',
  },
  {
    id: 'geology',
    group: 'context',
    label: 'الوحدة الصخرية',
    legend: 'ألوان GLiM من المستوى الأول، وكل وحدة بملاءمتها للتجميع. تُعرض داخل نطاق الحساب فقط، فما خارجه لا درجة له.',
    source: 'GLiM v1.0 — Hartmann & Moosdorf (2012)، CC BY 3.0',
    scale: '1:3,750,000 — كيلومترات لكل مضلع',
  },
  {
    id: 'structure',
    group: 'context',
    label: 'خطوط هيكلية',
    legend: 'خطوط مستخرجة آليًا من التضاريس، لا فوالق مرسومة. تُعرض داخل نطاق الحساب فقط.',
    source: 'استخراج Canny + Hough من SRTM عبر Earth Engine',
    scale: 'من DEM 120 م، وطول الخط ≥ 2 كم',
  },
  {
    id: 'drainage',
    group: 'context',
    label: 'شبكة التصريف (خطوط)',
    legend: 'خطوط التصريف المستخلصة آليًا. 631 خطًا، وسِمة كل خط طوله ومساحة ما يصرف عنه. تُعرض داخل نطاق الحساب فقط.',
    source: 'استخلاص تلقائي من DEM عبر Earth Engine',
    scale: 'خلية 166 م، وطول الخط ≥ 2 كم',
  },
  {
    id: 'drainage-density',
    group: 'density',
    label: 'كثافة التصريف',
    legend: 'كم طول مجرى في كل كم². المتوسط 0.556 والمئين 95 هو 1.87 (أعلى 5% تصل 4.65)، فالتدرّج على 0–1.87 لا على المدى الكامل. الشفاف يعني صفرًا لا «لا بيانات».',
    source: 'شبكة التصريف نفسها على شبكة 166 م (GeoTIFF، EPSG:32638)',
    scale: 'خلية 166 م',
  },
  {
    id: 'lineament-density-s1',
    group: 'density',
    label: 'كثافة التراكيب (Sentinel-1 VV)',
    legend: 'طول الخطوط في كل كم² من VV. المتوسط 3.23 والمئين 95 هو 6.6 (الأقصى 16.8). التدرّج على 0–6.6، والشفاف يعني صفرًا.',
    source: 'خطوط Sentinel-1 VV على شبكة 166 م (GeoTIFF، EPSG:32638)',
    scale: 'خلية 166 م',
  },
  {
    id: 'lineament-density-s2',
    group: 'density',
    label: 'كثافة التراكيب (Sentinel-2 ratios)',
    legend: 'طول الخطوط في كل كم² من نسب Sentinel-2. المتوسط 2.83 والمئين 95 هو 6.2 (الأقصى 13.5). التدرّج على 0–6.2، والشفاف يعني صفرًا.',
    source: 'خطوط Sentinel-2 ratios على شبكة 166 م (GeoTIFF، EPSG:32638)',
    scale: 'خلية 166 م',
  },
  {
    id: 'subsidence',
    group: 'limits',
    label: 'هبوط أرضي (InSAR)',
    legend: 'أصفر هبوط متوسط، وأحمر هبوط شديد. الأحمر «لا تحفر».',
    source: 'Sentinel-1 InSAR، معالجة ASF HyP3',
    scale: 'تجميع 640 م',
  },
  {
    id: 'slope',
    group: 'limits',
    label: 'الانحدار',
    legend: 'الأغمق أقل انحدارًا (أفضل للحفر) والفاتح أشدّ. خمس فئات كمية لا تدرّج متصل، لأن المدى الفعلي ضيق.',
    source: 'SRTM 1-arc-second عبر Earth Engine',
    scale: '30 م مصدرًا، 166 م خلية',
  },
  {
    id: 'reference',
    group: 'limits',
    label: 'السجل الوطني (NWRMIS)',
    legend: 'نقاط رمادية صغيرة: آبار أنتجت ماءً ومنسوبها معروف. ليست معايرة.',
    source: 'Yemen NWRMIS عبر Groundwater Relief',
    scale: '1,070 نقطة داخل النافذة',
  },
];
