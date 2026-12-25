# نبع — تطبيق فرز مواقع الحفر

> الاسم: **نبع** — `nabaa` في الحزمة، و`com.nabaa.app` كمعرّف. لو تغيّر الاسم لاحقًا، فـ`scripts/rename.mjs` يغيّره في كل المواضع دفعة واحدة؛ قائمة المواضع في آخر هذا الملف.

تطبيق أندرويد يساعد على **فرز** مواقع حفر آبار المياه الجوفية في شمال اليمن، لا على تحديد بئر.

الوعد الصادق الذي بُني عليه التطبيق: «هذه أفضل 3–5 مواقع في نطاق 1–3 كم، بدرجة ثقة محددة، ومعها أسبابها، وهذا ما ينقصها».
أما «احفر هنا وسجد الماء» فوعد كاذب ومكلف ومضر.

## ما هو

- يقسّم شمال اليمن إلى **أربعة أنظمة هيدروجيولوجية** لا أربع محافظات: المرتفعات البركانية، السهل الساحلي (تهامة)، الهضبة الشرقية وأودية الأطراف الصحراوية، والأحواض المغلقة داخل المرتفعات. لكل نظام ما تبحث عنه، وبأي جهاز، وبأي عمق.
- يرتّب المواقع داخل منطقة صغيرة، ويعرض **الثقة والأسباب**، لا درجة مجردة.
- يعرض طبقة **«لا تحفر هنا»**: الهبوط الأرضي الناتج عن الضخ، وهو أعلى قيمة من الترشيح نفسه.
- يعمل **دون شبكة**: الطبقات المشتقة تُحسب مرة على الخادم وتُشحن صغيرة، والهاتف يعرض ويحسب ويسجّل.

## ما لا يعد به

- لا يقول «احفر هنا»، ولا يضمن وجود ماء.
- لا يعد بعمق ماء، ولا بتكلفة حفر، ولا برسوم ترخيص أو مدته.
- لا يعطي درجة في منطقة لا توجد فيها بيانات أساسية: الفراغ يظهر فراغًا.
- لا يغني عن القياس الجيوفيزيائي الأرضي (VES) ولا عن بئر اختباري. الهاتف لا يقيس المقاومية ولا يحفر.
- لا يعرض «عمر الخزان المتبقي» بلا ذكر السيناريو الذي بُني عليه الرقم.

## الحالة: أول شريحة رأسية

ما يعمل اليوم، كاملًا وبلا شبكة:

- **حزمة المنطقة**: صيغة معرَّفة في الكود (`src/data/package-format.ts`)، ومحمّل يتحقق من الشكل ومن تجزئة SHA-256 (`src/data/package-loader.ts`)، موثّقة في `docs/REGION_PACKAGE_FORMAT.md`.
- **محرك الترتيب**: دوال صرفة في `src/domain/ranking.ts`، تعطي 3–5 مواقع مرشحة بدرجة وثقة وأسباب وفجوات، وترفض الحكم بلا بيانات أساسية أو داخل نطاق هبوط شديد.
- **ثلاث شاشات**: الرئيسية (حزمة المنطقة وطبقاتها ومصادرها)، الخريطة (شبكة الحزمة، اختيار بالنقر أو بالإحداثيات أو بالـGPS)، والتوصية (المرشحون والأسباب والفجوات والتقرير العلمي القابل للطي). الآبار والإعدادات شاشتان معلنتان كغير مبنيتين.
- **حزمة تجريبية**: `public/packages/ye-demo-01.nabaa.json`، 40×40 خلية، تُولَّد بـ`npm run demo:package`، ومعلَّمة `sample: true` ويظهر ذلك في الواجهة.

ما لا يعمل بعد: بلاطات خرائط حقيقية، وطبقة جيولوجية منقولة من مصدر، وتسجيل المواقع وإرسالها، والمزامنة، والخادم. انظر `issues/phase-1.md` والمستندات المعمارية في `docs/`.

## التشغيل

```bash
npm ci
npm run dev            # http://localhost:3000
npm run typecheck      # tsc --noEmit
npm run lint           # eslint
npm run format:check   # prettier
npm run test:unit      # vitest
npm run test:e2e       # playwright (يحتاج npx playwright install chromium مرة واحدة)
npm run build          # فحص الأنواع ثم حزمة الإنتاج
```

## الحصول على APK

الطريق الأسهل، ولا يحتاج حساب GitHub على الهاتف: البناء يجري على GitHub Actions وينشر الـAPK في صفحة Releases، وهي صفحة تُفتح وتُنزَّل بلا تسجيل دخول.

1. افتح `Actions` في المستودع، اختر **Android APK**، ثم **Run workflow** على `main`.
2. بعد نحو خمس دقائق، افتح `Releases` ونزّل `nabaa-apk-<رقم>.apk` من آخر إصدار.
3. افتح الملف على الهاتف لتثبيته (سيطلب السماح بالتثبيت من مصدر غير معروف)، أو ثبّته من الحاسوب بأمر `adb install -r nabaa-apk-<رقم>.apk`.

الوسم `v0.1.0` يعمل كذلك: `git tag v0.1.0 && git push origin v0.1.0` يبني وينشر إصدارًا باسم الوسم. وفي كل الحالات يُرفع الـAPK أيضًا كـartifact في صفحة التشغيل نفسها (يبقى 30 يومًا).

**ما معنى نسخة debug:** التطبيق موقّع بمفتاح debug الذي يولّده CI، وليس بمفتاح إصدار. هذا يعني:

- يُثبَّت على أي هاتف بفتح الملف، ولا يحتاج متجرًا ولا مراجعة.
- لا يصلح للنشر في Google Play، ولا يُحدَّث فوق نسخة إصدار موقّعة بمفتاح آخر.
- الحجم أكبر وأبطأ قليلًا من نسخة release، وهذا متوقع.
- لا يحتوي أي بيانات أو مفاتيح سرية، وكل ما فيه هو ما في هذا المستودع.

### بناء محلي

```bash
npm run build:android  # vite build ثم cap sync android
cd android && ./gradlew assembleDebug
```

المخرج: `android/app/build/outputs/apk/debug/app-debug.apk`. يحتاج JDK 21 وAndroid SDK بـcompileSdk 36. المشروع `android/` مُولَّد بـ`npx cap add android` ومُلتزَم في المستودع: `minSdk 24`، و`targetSdk`/`compileSdk` 36، و`applicationId` هو `com.nabaa.app`.

## البنية

| المسار                 | ما فيه                                                         |
| ---------------------- | -------------------------------------------------------------- |
| `src/app/`             | الهيكل، التوجيه بالـhash، جدول المسارات                        |
| `src/features/<area>/` | شاشة لكل مجال                                                  |
| `src/domain/`          | القواعد الصرفة (الثقة، وفيما بعد الدرجة والحساب) مع اختباراتها |
| `src/i18n/`            | النص العربي                                                    |
| `src/styles/`          | التوكنز والأساس                                                |
| `docs/`                | الورقة المرجعية والمعمارية                                     |
| `issues/`              | نصوص المرحلة الأولى                                            |
| `android/`             | مشروع Capacitor المُولَّد، مُلتزَم في المستودع                      |

## قرارات الستاك

Vite + React 19 + TypeScript (strict) + Capacitor Android، عربي RTL من البداية، PWA/Workbox للعمل دون شبكة، Vitest للوحدات، Playwright للرحلات، ESLint + Prettier، npm بقفل واحد، توجيه بالـhash، وهدف بناء يفهمه WebView القديم. نفس ستاك `qayyed-web`.

## تغيير الاسم

الاسم الحالي: `nabaa` في الحزمة، و«نبع» على الشاشة، و`com.nabaa.app` كمعرّف. لو تغيّر الاسم مرة أخرى، فالسكربت يغيّر الثلاثة معًا في ملف واحد من المصدر ويترك النصوص التي تذكر المياه الجوفية كموضوع (يحتاج تعديل ثوابت `PLACEHOLDER_*` في أعلى السكربت قبل تشغيله).

```bash
node scripts/rename.mjs --name mawrid --name-ar مورد --app-id com.mawrid.app
```

المواضع التي يلمسها السكربت:

| الملف                                          | ما فيه الاسم                                      |
| ---------------------------------------------- | ------------------------------------------------- |
| `package.json`                                 | `name`                                            |
| `package-lock.json`                            | `name` في الجذر وفي `packages[""]`                |
| `capacitor.config.ts`                          | `appId`, `appName`                                |
| `vite.config.ts`                               | `manifest.name`, `short_name`                     |
| `index.html`                                   | `<title>`, `apple-mobile-web-app-title`           |
| `public/favicon.svg`                           | `aria-label`                                      |
| `src/i18n/ar.ts`                               | `appName`                                         |
| `README.md`, `docs/ARCHITECTURE.md`, `issues/` | عنوان المستندات                                   |
| `android/app/build.gradle`                     | `namespace`, `applicationId`                      |
| `android/app/src/main/res/values/strings.xml`  | `app_name`, `title_activity_main`, `package_name` |
| `android/app/src/main/java/<appId as a path>/` | مسار مجلد الحزمة و`MainActivity.java`             |

## English

An Android app (Vite + React 19 + TypeScript + Capacitor) that helps people in northern Yemen **rank** candidate groundwater well sites inside a small area, with an explicit confidence level and the reasons behind it. It never says "drill here", never promises water, depth, cost or licence fees, and shows a gap as a gap when the underlying data does not exist.

It splits the north into four hydrogeological systems (volcanic highlands, Tihama coastal plain, eastern plateau and desert-margin wadis, and closed basins inside the highlands) because the target, the method and the risk differ in each. It also ships a "do not drill here" subsidence layer, which is worth more than the ranking.

Phase 0 is a skeleton: the shell, Arabic RTL, the confidence rules and their tests, and the Capacitor wiring. Map tiles, the geological layer, the 250 m priority grid, scoring, site recording and GeoJSON export are open issues in `issues/phase-1.md`.

The app name is a placeholder; `node scripts/rename.mjs` renames it everywhere in one pass.
