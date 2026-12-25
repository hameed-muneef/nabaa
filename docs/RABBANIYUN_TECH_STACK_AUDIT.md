# تدقيق الستاك التقني في RABBANIYUN

مرجع التدقيق: `https://github.com/hameed-muneef/MRI-APP`، مستنسخ محليًا، `HEAD = 8952d44` بتاريخ 2026-12-22، الرسالة «chore(version): bump version to 1.0.11». المستودع العام يحتوي 1335 ملفًا متعقّبًا، و`package.json` يسمّي المشروع `al-rabbaniyyun-mvp` بإصدار `1.0.11`.

كل ادعاء في هذا المستند مربوط بالملف الذي قرأته. ما لم أقرأه لا أذكره.

**حدود التدقيق:** المسار المحلي الذي ذكره Fateh (`/Documents/projects/MRI-APP`) غير متاح لأي جهة هنا، فالمدقَّق هو المستودع على GitHub. لا أستطيع أن أثبت أن نسخته العاملة مطابقة لهذا المستودع بايتًا ببايت. ما أستطيعه: المستودع يبدو مستودع عمل حقيقيًا لا مرآة، فيه `AGENTS.md`، وسكربتات QA مؤقتة في الجذر (`qa-*.mjs`)، و7 workflows، و47 ترحيل قاعدة بيانات. لو كانت نسخته المحلية متقدمة على `main`، فالفروق ستكون في الكود لا في الستاك، لأن الستاك مثبّت في `package.json` و`capacitor.config.ts` و`android/`.

## 1. اللغات

- TypeScript 5.7 (`"typescript": "~5.7.3"`) بوضع strict كامل: `strict`, `noUnusedLocals`, `noUnusedParameters` في `tsconfig.json`، و`target: ES2020`، و`moduleResolution: Bundler`، و`noEmit: true` (البناء عبر Vite لا tsc).
- React 19 (`react` و`react-dom` بـ`^19.0.0`).
- JavaScript مسموح في السكربتات فقط: `scripts/*.mjs` و`tests/*.test.mjs`، وأحد plugins داخل Vite مكتوب JS.
- لا Python، ولا Kotlin، ولا Java في المشروع، إلا Java المولّدة من Capacitor (`android/app/src/main/java/.../MainActivity.java`).

## 2. إطار الواجهة ومعمارية المكوّنات

- لا مكتبة مكوّنات جاهزة (لا MUI ولا shadcn ولا Ant). المكوّنات مكتوبة يدويًا في `src/components/` (7 ملفات: `BottomSheet`, `LocationQuickModal`, `MiniAudioPlayer`, `ProgressSummaryCard`, `ScrollToTopFab`, `TaskAlertControls`) وفي `src/features/<area>/`.
- الأيقونات من `lucide-react` (`^0.468.0`)، وتُستورد منفردة داخل المكوّنات، مثال `src/features/app-shell/AppShell.tsx`.
- التنسيق CSS عادي مكتوب يدويًا، بملف لكل مجال (`home-cards.css`, `quran.css`, `mosques.css`, `notifications.css` ...) فوق أساس مشترك: `src/design-tokens.css` و`src/design-system.css` و`src/styles.css`. لا Tailwind ولا CSS-in-JS.
- `src/design-tokens.css` يوثّق نسب التباين WCAG لكل لون في تعليق جانبي، ويُصرّح أن التحقق جرى بسكربت لا بالمتصفح. تقليد يستحق النسخ.
- بنية المجالات: `src/features/` فيه 14 مجالًا (`account`, `achievement`, `app-shell`, `coach`, `haramain`, `home`, `mosques`, `planners`, `qibla`, `quran`, `reflection`, `settings`, `tasks`, `wirds`)، و`src/views/` فيه 70 ملفًا لشاشات قديمة النمط، و`src/` الجذر فيه ملفات مجال مسطّحة (`hijri.ts`, `day-timing.ts`, `wird-periods.ts`, `goal-plan.ts`). أي: انتقال جارٍ من شاشات مسطّحة إلى مجالات، لا معمارية واحدة نظيفة.
- `AppShell` يستقبل كائن سياق واحد `AppShellContext` بدل عشرات الـprops، ويصرّح في أوله: «لا منطق هنا: عرض فقط».

## 3. package.json وسكربتات البناء

- `dev`: `vite --host 0.0.0.0 --port 3000`.
- `build`: `tsc -b && vite build`، و`build:android`: `node scripts/build-android.mjs`، و`cap:sync`: `npx cap sync android`.
- `lint` ليس ESLint: هو `tsc --noEmit`. **لا ESLint ولا Prettier في المستودع**، لا ملف إعداد ولا حزمة في `package.json`.
- اختبارات بثلاثة عدّادات: `test` = `node --test` على `tests/*.test.mjs`، و`test:unit` = `vitest run src`، و`test:e2e` = `playwright test`.
- سكربتات محتوى وبناء مخصصة: `quran:generate`, `quran:check`, `hadith:generate`, `mosques:build`, `icons:generate`, `cap:assets`، و`check:bundle` و`check:css` لميزانيتي حجم الحزمة والـCSS.
- `overrides` لتثبيت `glob` و`minimatch` داخل `workbox-build`، وهو أثر تعارض تبعيات معروف في `vite-plugin-pwa`.

## 4. إعدادات Vite وPWA

`vite.config.ts` هو أهم ملف في الستاك، وفيه قرارات غير معتادة:

- `target: ['chrome64', 'es2017']` للبناء. أي أن الحد الأدنى هو WebView قديم.
- ثلاثة تحويلات CSS مخصصة تعمل قبل Vite: `scripts/expand-selectors.mjs` (توسيع `:is()` و`:where()` و`:not(a,b)` لأنها غير مدعومة قبل Chrome 69)، و`scripts/legacy-has.mjs` (`:has()` قبل Chrome 105 يتحول لصنف يضيفه `src/lib/legacy-has.ts` وقت التشغيل)، و`scripts/legacy-values.mjs` (قيم احتياطية لـ`clamp()`/`min()`/`max()` قبل Chrome 79). هذا يعني أنهم يستهدفون فعلًا Android 9 فما فوق، لا Android 7.
- `vite-plugin-pwa` بوضع `autoUpdate`، مع `injectRegister: null` وتسجيل يدوي في `src/sw-register.ts` وإعادة تحميل عند `controllerchange`.
- استراتيجية كاش: نص القرآن يُدخل قائمة precache بمراجعة محسوبة من محتوى الملف (`scripts/quran-revision.mjs`)، والملفات الكبيرة (كتب الحديث ~18MB) تُستثنى من precache وتُخدم بـ`StaleWhileRevalidate` عبر `runtimeCaching` لمسارات `/quran/` و`/hadith/` و`/data/`.
- plugin يحذف من `dist` مجلدات أصول خام غير مستخدمة وقت التشغيل (`public/assets/aistudio`, `public/play-store`).
- الإصدار يُقرأ من `package.json` ويُحقن كـ`__APP_VERSION__`، ويوجد اختبار `tests/version-consistency.test.mjs` يحرس التطابق.

## 5. إعداد Android Gradle

- `android/` ملتزم في المستودع، ومولّد بـCapacitor (ليس مكتوبًا يدويًا).
- `android/variables.gradle`: `minSdkVersion = 26`، `compileSdkVersion = 36`، `targetSdkVersion = 36`.
- `android/app/build.gradle`: `namespace = "com.alrabbaniyoon.app"` و`applicationId "com.alrabbaniyoon.app"`.
- `android/build.gradle`: AGP `8.13.2`. و`gradle-wrapper.properties`: Gradle `8.14.9`.
- `AndroidManifest.xml` يطلب: `BILLING`, `INTERNET`, `RECORD_AUDIO`, `MODIFY_AUDIO_SETTINGS`, `ACCESS_COARSE_LOCATION`, `ACCESS_FINE_LOCATION`, `POST_NOTIFICATIONS`, `SCHEDULE_EXACT_ALARM`, `RECEIVE_BOOT_COMPLETED`, `WAKE_LOCK`.
- لا إعداد توقيع إصدار (release signing) في الملفات المقرؤة. البناء المنشور على CI هو debug.

## 6. إضافات Capacitor والتكامل الأصلي

من `package.json` و`capacitor.config.ts`:

- `@capacitor/core` و`@capacitor/android` و`@capacitor/cli` بـ`^8.6.2`.
- `@capacitor/app` (أحداث دورة الحياة والرابط الخلفي)، `@capacitor/app-launcher`، `@capacitor/geolocation`، `@capacitor/local-notifications`.
- `capacitor.config.ts`: `appId: 'com.alrabbaniyoon.app'`، `appName: 'الربانيون'`، `webDir: 'dist'`، `allowMixedContent: false`، ولون خلفية إقلاع `#173F35`، وإعداد `LocalNotifications` بأيقونة `ic_stat_icon_config_sample` ولون `#D4B678` وصوت `adhan_almulla.ogg`.
- إضافة أصلية مخصصة مكتوبة في الواجهة: `LocalePlugin` يُسجَّل من `src/i18n/locale.ts` بـ`registerPlugin('LocalePlugin')` لقراءة لغة الجهاز وضبطها.
- لا توجد إضافة ملفات، ولا SQLite، ولا خرائط، ولا كاميرا في التبعيات.

## 7. التنقل

- **لا مكتبة توجيه.** لا react-router ولا أي بديل في `package.json`.
- التنقل عبر حالة: `View` نوع اتحادي في `src/app-state.ts`، ويوزّعه `src/features/app-shell/ViewRouter.tsx`، والأقسام في `src/navigation/sections.ts`.
- زر الرجوع في أندرويد مُدار يدويًا: `src/navigation/back-stack.ts` يحتفظ بمكدس معالجات LIFO مع نافذة تأكيد خروج (`EXIT_CONFIRM_WINDOW_MS`)، و`useBackHandler.ts` و`useAppBackButton.ts` يربطانه بـ`@capacitor/app`. وللملف اختبار `back-stack.test.ts`.
- `useFocusTrap.ts` و`useScrollLock.ts` للـmodals، ولكل منهما اختبار.
- الشاشات المسحوبة تُعاد إلى الرئيسية: `retiredViews` في `src/App.tsx`.

## 8. إدارة الحالة

- **لا Redux ولا Zustand ولا MobX ولا Jotai.** لا شيء منها في `package.json`.
- مخزن واحد مكتوب يدويًا: `src/store/use-app-store.ts`، دالة `useAppStore({user, onStorageError})` تُرجع `{storageKey, state, setState, update}`. الحالة كائن `State` واحد من `src/app-state.ts` داخل `useState`.
- المفتاح `rabbani-v1` في الوضع المحلي، و`rabbani-v1-user-<id>` عند وجود مستخدم.
- الآثار الجانبية في `src/store/use-app-effects.ts`. أخطاء الحفظ تُبلَّغ مرة واحدة عبر `storage-error-report.ts` مع رسالة عربية للمستخدم.
- تعليق الملف صريح: «كل البيانات محلية على الجهاز؛ لا يوجد مسار سحابي».

## 9. التخزين والترحيلات

- `localStorage` فقط. لا IndexedDB، ولا SQLite، ولا نظام ملفات.
- `src/storage/versioned.ts` يضيف طبقة إصدار مخطط: مفتاح `rabbani-schema-v1` يحمل رقم إصدار لكل مفتاح تخزين، والترحيلات تُشغَّل مرة واحدة عند اختلاف الإصدار، والشكل المحفوظ لكل قيمة لا يتغير. تعليق الملف يذكر أنه بديل عن «92 موضعًا يقرأ localStorage مباشرة».
- `src/local-backup.ts` للتصدير والنسخ الاحتياطي، وله 4 ملفات اختبار (`local-backup.test.ts`, `local-backup-keys.test.ts`, `local-backup-clear.test.ts`, `local-data-delete.test.ts`).
- `requestPersistentStorage` يُطلب من المتصفح/الـWebView لحماية التخزين من الطرد.

## 10. الشبكة والمصادقة

- `@supabase/supabase-js` `^2.118.0`، والعميل في `src/auth.ts`: `createClient(url,key)` فقط إذا كان `!LOCAL_ONLY` وكان المفتاح والعنوان موجودين، وإلا `null`.
- `src/config.ts` يعلن `LOCAL_ONLY = true`، أي أن التطبيق في وضعه الحالي يعمل بلا شبكة ولا حساب. و`VITE_LOCAL_ONLY` يمرَّر في بناء CI.
- يوجد مسار اشتراك كامل: `SUBSCRIPTION_PHASE` (`test` أو `enforced`) من `VITE_SUBSCRIPTIONS_PHASE`، و`src/subscription/` بـ14 ملفًا، و`com.android.vending.BILLING` في المانيفست.
- الخادم في المستودع موجود كترحيلات ووظائف Supabase: 47 ملف SQL في `supabase/migrations/`، ووظيفتان في `supabase/functions/` منها `payment-webhook`. لا خادم Python ولا FastAPI ولا PostGIS في أي مكان.

## 11. إصدارات أندرويد المدعومة

- `minSdk 26` (Android 8.0)، `targetSdk 36`، `compileSdk 36`.
- الستاك يخدم ما قبل ذلك جزئيًا: هدف بناء `chrome64` وتوسيع محددات CSS لـChrome 69 يشيران إلى أن الواجهة تتحمل WebView قديمًا، لكن `minSdk 26` هو الحد الفعلي للتثبيت.

## 12. المكوّنات القابلة لإعادة الاستخدام والتقاليد

- مكوّنات مشتركة قليلة ومقصودة في `src/components/`، والباقي داخل مجاله.
- تقليد قوي ومفيد: `AGENTS.md` في الجذر يفرض دورة عمل صريحة: اقرأ `docs/RABBANIYYUN_IMPLEMENTATION_PLAN.md`، راجع الحالة الفعلية، حدّد المهمة المعتمدة، نفّذها بمعايير قبولها، شغّل الاختبارات، حدّث حالة المهمة، وثّق. وفيه: «لا تُعلن مهمة مكتملة بلا تحقق».
- تقليد ثانٍ: `docs/` فيه 45 مستندًا، منها خطط تنفيذ مرحلية وتدقيقات جاهزية (`PRODUCTION_READINESS_AUDIT.md`, `GOOGLE_PLAY_READINESS_AUDIT.md`, `LOCALIZATION_AUDIT_REPORT.md`).
- تقليد ثالث: كل قاعدة CSS معقدة تُشرح بتعليق يذكر سبب وجودها والـWebView الذي تحل مشكلته.

## 13. الاختبار والأدوات

- Vitest 5 (`^5.1.1`) للوحدات، `include: ['src/**/*.test.{ts,tsx}']`، والاختبار بجانب الملف المُختبَر. العدد: 155 ملف اختبار داخل `src/`.
- `node --test` لملفات `tests/*.test.mjs` (139 ملفًا في `tests/` إجمالًا)، ومنفصل عن Vitest عمدًا بتعليق في `vitest.config.ts`.
- Playwright `^1.65.0` للرحلات: `tests/e2e`، locale `ar-EG`، مشروعا `desktop-light` و`mobile-light`، `trace: retain-on-failure`. عدد ملفات e2e: 59.
- سكربتات QA يدوية في الجذر (`qa-*.mjs`) و`tests/manual/`.
- CI: سبعة workflows في `.github/workflows/`: `ci.yml`, `android-build.yml`, `android-compile-check.yml`, `android-debug-apk.yml`, `android-debug-branch.yml`, `android-emulator-smoke.yml`, `e2e-nightly-check.yml`.
- `android-debug-apk.yml` هو الأقرب لما نحتاجه: `workflow_dispatch`، node 22 مع كاش npm، `npm ci`، `npm run build:android` مع `VITE_LOCAL_ONLY=true`، Java 21، `gradle/actions/setup-gradle@v4`، ثم `./android/gradlew -p android assembleDebug --no-daemon`، ثم فحص الـAPK بـ`aapt2 dump badging` و`apksigner verify` و`sha256sum`، ثم `actions/upload-artifact@v4`. **لا ينشر Release**، ولا يثبّت Android SDK يدويًا، أي أن صورة `ubuntu-latest` تكفي لـcompileSdk 36 كما هي.

## 14. التوطين

- `src/i18n/` بترجمتين كاملتين: `translations/ar.ts` و`translations/en.ts`، ونوع `TranslationKey` يفرض أن لكل مفتاح ترجمة في اللغتين.
- `src/i18n/locale.ts`: لغة نشطة `'ar'` افتراضيًا، مفتاح تخزين `rb.locale.v1`، حدث `rb:locale-change`، و`LocalePlugin` لقراءة لغة الجهاز.
- `src/i18n/dom-bridge.ts` يضبط `dir`/`lang` على الوثيقة، و`ltr.css` لتنسيق الإنجليزية.
- التطبيق يتبع لغة الجهاز في أول تشغيل، ثم لغة المستخدم المختارة.

## 15. ما لا يوجد في المستودع (بصراحة)

هذه ليست انتقادات، بل حدود الستاك الحالي بالنسبة لتطبيق نبع:

- **لا شيء جغرافي**: لا مكتبة خرائط، ولا بلاطات، ولا PostGIS، ولا نموذج إحداثيات، ولا CRS، ولا أي معالجة raster.
- **لا قاعدة بيانات على الجهاز**: `localStorage` يحمل JSON صغيرًا. لا يحمل شبكة 250 م ولا بلاطات ولا ملايين الخلايا.
- **لا طبقة مزامنة**: لا outbox، ولا طابور إرسال، ولا حل تعارضات، ولا حالة مزامنة مرئية. التصميم محلي بالكامل عن قصد.
- **لا خادم تطبيقي**: Supabase فقط (ترحيلات + وظيفتان)، لا FastAPI ولا Python ولا GDAL.
- **لا نموذج بيانات للمستخدمين المُساهمين**: لا جدول مساهمات، ولا تحقق من إدخال ميداني.
- **لا توقيع إصدار**: debug فقط.
- **لا ESLint ولا Prettier**: لا فحص أسلوب، ولا تنسيق آلي.
- **لا تحقق من دعم الأرقام العربية الهندية**: لم أقرأ ملفًا يطبّع الأرقام، فلا أزعم أنها مدعومة أو غير مدعومة.

## 16. مطابقة scaffold نبع للستاك، ومخالفته

| البند             | RABBANIYUN                                  | نبع اليوم (`fc7afb9`)           | الحكم                                           |
| ----------------- | ------------------------------------------- | ------------------------------- | ----------------------------------------------- |
| اللغة             | TypeScript 5.7 strict                       | TypeScript 5.7 strict           | مطابق                                           |
| الواجهة           | React 19                                    | React 19                        | مطابق                                           |
| البناء            | Vite 6.0.5 + plugin-react 4.3.4             | Vite 6.0.5 + plugin-react 4.3.4 | مطابق                                           |
| PWA               | vite-plugin-pwa 2.0.0 + Workbox             | vite-plugin-pwa 2.0.0 + Workbox | مطابق                                           |
| هدف البناء        | `['chrome64','es2017']`                     | `['chrome64','es2017']`         | مطابق                                           |
| Capacitor         | 8.6.2 + android + cli                       | 8.6.2 + android + cli           | مطابق                                           |
| minSdk            | 26                                          | 24                              | **مخالف**                                       |
| compile/targetSdk | 36 / 36                                     | 36 / 36                         | مطابق                                           |
| AGP / Gradle      | 8.13.2 / 8.14.9                             | 8.13.0 / 8.14.3                 | مطابق عمليًا، مختلف في الأرقام                   |
| appId             | `com.alrabbaniyoon.app`                     | `com.nabaa.app`                 | مختلف عن قصد                                    |
| الخطوط            | IBM Plex Sans Arabic + Noto Naskh Arabic    | Tajawal                         | **مخالف**                                       |
| التنقل            | حالة `View` + ViewRouter، بلا مكتبة         | hash router مكتوب يدويًا         | مختلف في الأسلوب، متفق في المبدأ (لا مكتبة)     |
| إدارة الحالة      | مخزن hook واحد + localStorage               | لا مخزن بعد                     | ناقص عندنا                                      |
| التخزين           | localStorage + ترحيلات إصدار                | لا شيء بعد                      | ناقص عندنا، ويجب أن يكون SQLite لا localStorage |
| التوطين           | ar/en بمفاتيح مقيّدة بالنوع + LocalePlugin   | عربي فقط، بلا مفاتيح مقيّدة      | ناقص عندنا                                      |
| الاختبار          | Vitest + node:test + Playwright             | Vitest + Playwright             | ناقص عندنا node:test                            |
| الأسلوب           | لا ESLint ولا Prettier                      | ESLint 9 + Prettier 3           | **زيادة عندنا**                                 |
| CI أندرويد        | 7 workflows، منها بناء APK debug بـartifact | workflow واحد، ينشر Release     | زيادة عندنا في النشر، ناقص في الفحص             |

**الحكم:** scaffold نبع يطابق الستاك الأساسي المطلوب (Vite + React 19 + TS strict + Capacitor 8 + PWA + Vitest + Playwright + npm بقفل واحد + هدف بناء محافظ). المخالفات الحقيقية ثلاث: `minSdk` (24 عندنا و26 عنده)، والخط (Tajawal عندنا)، وغياب طبقة الحالة والتوطين عندنا. والزيادة الوحيدة عندنا هي ESLint + Prettier، وهي زيادة لا تخالف الستاك، لكنها تعني أن أي كود يُنقل من RABBANIYUN إلى نبع سيمر بفحص أسلوب لم يمر به هناك.
