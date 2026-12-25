/** أرقام بفواصل الآلاف، كي تُقرأ 1,000 لا 1000. */
const fmt = (value: number) => value.toLocaleString('en-US');

export const ar = {
  appName: 'نبع',
  tagline: 'فرز أولي لمواقع حفر آبار المياه الجوفية في شمال اليمن',
  navLabel: 'أقسام التطبيق',

  sample: {
    title: 'بيانات تجريبية',
    body: 'الحزمة المحمّلة مُصنَّعة للاختبار وليست قياسات حقيقية. لا تعتمد عليها في قرار حفر.',
  },

  offline: {
    title: 'يعمل دون شبكة',
    body: 'كل ما تراه يأتي من حزمة المنطقة المحفوظة على جهازك. لا يُرسل شيء إلى أي خادم.',
  },

  home: {
    title: 'أين نحفر؟',
    lead: 'هذه أفضل 3–5 مواقع في نطاق 1–3 كم، بدرجة ثقة محددة، ومعها أسبابها، وهذا ما ينقصها. لا «احفر هنا».',
    regionTitle: 'حزمة المنطقة',
    regionName: 'المنطقة',
    system: 'النظام الهيدروجيولوجي',
    version: 'إصدار الحزمة',
    grid: 'الشبكة',
    extent: 'النطاق',
    baseline: 'سجل الآبار',
    calibration: 'المعايرة',
    calibrated: 'معايَر',
    uncalibrated: 'غير معايَر',
    wellsCount: (n: number) => `${n} بئر معروف النتيجة`,
    layersTitle: 'الطبقات ومصادرها',
    columns: ['الطبقة', 'المصدر', 'التاريخ', 'الفجوة'],
    openMap: 'افتح الخريطة واختر نقطة',
    recordSite: 'سجّل موقعًا أو بئرًا',
    loading: 'جارٍ تحميل حزمة المنطقة…',
    loadFailed: 'تعذر تحميل حزمة المنطقة',
  },

  honesty: {
    title: 'ما لا يعد به نبع',
    items: [
      'لا يقول «احفر هنا»، ولا يضمن وجود ماء.',
      'لا يعد بعمق ماء، ولا بتكلفة حفر، ولا برسوم ترخيص أو مدته.',
      'لا يعطي درجة في منطقة لا توجد فيها بيانات أساسية: الفراغ يظهر فراغًا.',
      'لا يغني عن القياس الجيوفيزيائي الأرضي (VES) ولا عن بئر اختباري.',
    ],
  },

  map: {
    title: 'الخريطة والاختيار',
    lead: 'اضغط على الشبكة لاختيار نقطة، أو أدخل الإحداثيات، أو استخدم موقعك.',
    gridNote: (m: number) =>
      `ما تراه هو شبكة الحزمة نفسها بدقة خلية ${m} م، لا خريطة جغرافية للطرق والمعالم.`,
    legend: 'المفتاح',
    legendHigh: 'أولوية عالية',
    legendLow: 'أولوية منخفضة',
    legendSevere: 'هبوط شديد: لا تحفر',
    legendModerate: 'هبوط متوسط',
    selected: 'النقطة المختارة',
    lat: 'خط العرض',
    lon: 'خط الطول',
    useGps: 'استخدم موقعي',
    locating: 'جارٍ تحديد الموقع…',
    gpsDenied: 'لم نتمكن من قراءة موقعك. أدخل الإحداثيات يدويًا.',
    gpsUnsupported: 'هذا الجهاز لا يدعم تحديد الموقع.',
    invalid: 'أدخل إحداثيات صحيحة داخل نطاق الحزمة.',
    outside: 'النقطة خارج نطاق الحزمة.',
    applyCoords: 'طبّق الإحداثيات',
    calculate: 'احسب التوصية',
    inSevere: 'النقطة داخل نطاق هبوط شديد، ولن نرشّح الحفر فيها.',
  },

  assessment: {
    title: 'التوصية',
    missingPoint: 'لم تُحدَّد نقطة. اختر نقطة من الخريطة أولًا.',
    toMap: 'اذهب إلى الخريطة',
    candidatesTitle: 'المواقع المرشحة',
    none: 'لا يوجد موقع يستحق الترشيح داخل هذا النطاق حسب هذه الحزمة.',
    score: 'الدرجة',
    of100: 'من 100',
    confidence: 'الثقة',
    confidenceLow: 'منخفضة',
    confidenceMedium: 'متوسطة',
    confidenceHigh: 'عالية',
    distance: 'المسافة',
    meters: (m: number) => `${Math.round(m)} م`,
    reasons: 'الأسباب',
    gaps: 'ما ينقصها',
    report: 'التقرير العلمي',
    reportWeights: 'أوزان العوامل',
    reportLayers: 'الطبقات',
    reportSubsidence: 'الهبوط الأرضي',
    reportPermit: 'تنبيه الترخيص',
    excludedByMask: (n: number) => `استُثنيت ${n} خلية لأنها داخل نطاق هبوط شديد.`,
    searchedCells: (n: number) => `فُحصت ${n} خلية داخل نصف القطر.`,
    refusedOutside: 'الموقع خارج نطاق الحزمة',
    refusedNoDrill: 'لا تحفر هنا',
    refusedNoBaseline: 'لا يمكن إعطاء درجة',
    refusedNoLayer: 'بيانات أساسية ناقصة',
    backToMap: 'اختر نقطة أخرى',
    scaleTitle: 'مقياس هذه النتيجة',
    scaleBody: (cellM: number) =>
      `النتيجة لمنطقة لا لنقطة: الخلية نحو ${cellM} م، ومصادرها تتراوح بين تضاريس 30 م، وهبوط مقيس 640 م، وأمطار 5.6 كم، وجيولوجيا 1:3,750,000. فما تقوله يصف جوارًا بمساحة بضع مئات من الأمتار، ولا يحكم على بئر بعينه.`,
  },

  knownWells: {
    title: 'آبار معروفة قربك',
    lead: 'سجلات حقيقية، لا توقع. تُعرض كما هي مع مصدرها، ولا يدخل شيء منها في حساب الدرجة.',
    loading: 'جارٍ قراءة السجلات القريبة…',
    unavailable: 'لم نتمكن من قراءة السجلات الميدانية الآن. ما يظهر هنا من الحزمة وحدها.',
    distance: 'المسافة',
    outcome: 'النتيجة',
    depth: 'عمق الحفر',
    provenance: 'المصدر',
    unreviewed: 'بلاغ غير مراجع',
    noRecords: 'لا سجلات ميدانية داخل 5 كم من هذه النقطة. لا نقول شيئًا عن العمق هنا.',
    statementSeparated: (total: number, deepestDry: number, dryCount: number, shallowestSuccess: number, successCount: number) =>
      `في هذه البقعة ${total} سجلات: كل بئر توقف عند ${fmt(deepestDry)} م أو أقل كان جافًا (${dryCount})، وكل بئر بلغ ${fmt(shallowestSuccess)} م أو أكثر أنتج ماءً (${successCount}). هذه حقيقة عن آبار حُفرت هنا، وليست توقعًا لبئر جديد.`,
    statementMixed: (deepestDry: number, shallowestSuccess: number) =>
      `السجلات المحلية لا تفصل بعمق واحد: أعمق بئر جاف ${fmt(deepestDry)} م، وأقل بئر ناجح ${fmt(shallowestSuccess)} م.`,
    statementOneSided: (total: number, outcome: string) =>
      `في هذه البقعة ${total} سجلات بعمق، وكلها ${outcome}، فلا تقول شيئًا عن الفرق بين النجاح والجفاف.`,
    referenceTitle: 'السجل الوطني للآبار',
    referenceKnown: (depth: number, distance: string, year: string) =>
      `أقرب بئر بمنسوب مسجَّل: على ${distance}، منسوب الماء ${fmt(depth)} م. سجل ${year}، وموقعه غير موثّق بمسح ميداني.`,
    referenceUnknown: (distance: string | null) =>
      distance === null
        ? 'لا نعرف عمق الماء هنا: لا يوجد سجل بمنسوب في الطبقة المرجعية.'
        : `لا نعرف عمق الماء هنا: أقرب سجل بمنسوب على ${distance}، وهذه مسافة لا يُنقل فيها رقم.`,
  },

  sources: {
    title: 'المصادر والفجوات',
    lead: 'لكل طبقة مصدر وتاريخ. ما لا نعرفه مكتوب أنه غير معروف.',
    columns: ['الطبقة', 'المصدر', 'التاريخ', 'الفجوة'],
    caption: 'مأخوذة من الورقة المرجعية في docs/ — القسمان 4 و9.2',
  },

  footer: {
    version: (v: string) => `الإصدار ${v} — نسخة 0، فرز أولي بلا وعد بدقة`,
    note: 'الورقة المرجعية داخل docs/',
  },
} as const;
