import { useMemo, useState } from 'react';

import { hrefFor } from '../../app/router';
import {
  LANGUAGE_LABELS,
  UNIT_LABELS,
  readSettings,
  writeSettings,
  type Language,
  type Units,
} from '../../data/settings';
import { useDemoPackage } from '../../data/use-package';
import { ar } from '../../i18n/ar';
import './settings-screen.css';

export function SettingsScreen() {
  const state = useDemoPackage();
  const [settings, setSettings] = useState(() => readSettings());
  const [saved, setSaved] = useState(false);

  const pkg = state.status === 'ready' ? state.pkg : null;
  const honesty = useMemo(() => ar.honesty.items, []);

  function update(next: { language?: Language; units?: Units }) {
    const merged = { ...settings, ...next };
    setSettings(merged);
    writeSettings(merged);
    setSaved(true);
  }

  return (
    <section aria-labelledby="settings-title">
      <h1 id="settings-title" className="settings__title">
        الإعدادات
      </h1>

      <div className="card settings__block">
        <h2 className="card__title">اللغة</h2>
        <div className="settings__choices">
          {(Object.keys(LANGUAGE_LABELS) as Language[]).map((key) => (
            <button
              key={key}
              type="button"
              className={`chip ${settings.language === key ? 'chip--on' : ''}`}
              aria-pressed={settings.language === key}
              onClick={() => update({ language: key })}
            >
              {LANGUAGE_LABELS[key]}
            </button>
          ))}
        </div>
        <p className="settings__hint">
          الواجهة عربية الآن. اختيار الإنجليزية يُحفظ لكنه لا يترجم الشاشات بعد، والتطبيق يبقى عربيًا حتى تكتمل
          الترجمة.
        </p>
      </div>

      <div className="card settings__block">
        <h2 className="card__title">الوحدات</h2>
        <div className="settings__choices">
          {(Object.keys(UNIT_LABELS) as Units[]).map((key) => (
            <button
              key={key}
              type="button"
              className={`chip ${settings.units === key ? 'chip--on' : ''}`}
              aria-pressed={settings.units === key}
              onClick={() => update({ units: key })}
            >
              {UNIT_LABELS[key]}
            </button>
          ))}
        </div>
        {saved && <p className="settings__hint">حُفظ الاختيار على هذا الجهاز.</p>}
      </div>

      <div className="card settings__block">
        <h2 className="card__title">حزمة المنطقة المثبَّتة</h2>
        {pkg ? (
          <ul className="plain-list settings__meta">
            <li>المنطقة: {pkg.payload.regionNameAr}</li>
            <li>المعرّف: {pkg.payload.regionId}</li>
            <li>الإصدار: <span dir="ltr">{pkg.payload.packageVersion}</span></li>
            <li>بُنيت في: <span dir="ltr">{pkg.payload.builtAt}</span></li>
            <li>التجزئة: <span dir="ltr">{pkg.checksum.slice(0, 16)}…</span></li>
            <li>الشبكة: {pkg.payload.grid.width} × {pkg.payload.grid.height} خلية</li>
            <li>{pkg.payload.sample ? 'بيانات تجريبية' : 'بيانات حقيقية، مصادرها في شاشة المصادر'}</li>
          </ul>
        ) : (
          <p className="settings__hint">لا حزمة محمّلة الآن.</p>
        )}
        <a className="button" href={hrefFor('/sources')}>
          مصادر الطبقات
        </a>
      </div>

      <div className="card settings__block">
        <h2 className="card__title">جمع السجلات في الميدان</h2>
        <p className="settings__hint">
          ورقة واحدة فيها الحقول نفسها التي يستوردها التطبيق، وترتيبها ووحداتها، وما يُكتب عند
          الجهل بالقيمة. تُطبع على صفحة واحدة، وتُفتح على الهاتف بلا شبكة.
        </p>
        <a className="button" href={`${import.meta.env.BASE_URL}templates/field-sheet-ar.pdf`} target="_blank" rel="noreferrer">
          ورقة الميدان (PDF)
        </a>{' '}
        <a className="button" href={`${import.meta.env.BASE_URL}templates/nabaa-field-sheet-example.csv`} download>
          مثال ملف CSV
        </a>
      </div>

      <div className="card settings__block">
        <h2 className="card__title">{ar.honesty.title}</h2>
        <ul className="plain-list">
          {honesty.map((item) => (
            <li key={item}>{item}</li>
          ))}
          <li>هذه نتيجة فرز إقليمي غير معاير، وتحتاج فحص VES ميدانيًا قبل أي حفر.</li>
          <li>لا يُحتسب أي بئر تسجّله قبل مراجعة بشرية تؤكد نتيجته.</li>
        </ul>
      </div>
    </section>
  );
}
