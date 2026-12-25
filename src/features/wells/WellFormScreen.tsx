import { useCallback, useEffect, useMemo, useState } from 'react';

import { hrefFor } from '../../app/router';
import { createOutbox, flushOutbox, type OutboxEntry } from '../../data/outbox';
import { useDemoPackage } from '../../data/use-package';
import {
  INFORMATION_SOURCE_LABELS,
  OUTCOME_LABELS,
  ROCK_TYPES,
  validateSubmission,
  type InformationSource,
  type WellOutcome,
} from '../../domain/well-submission';
import { parseWellsCsv, wellsToCsv, type CsvParseResult } from '../../domain/wells-csv';
import './wells-screen.css';

const STATE_LABEL: Record<OutboxEntry['state'], string> = {
  queued: 'في الانتظار',
  sent: 'اتُرفع',
  rejected: 'مرفوض',
};

function parseNumber(raw: string): number | null {
  const trimmed = raw.trim();
  if (trimmed === '') return null;
  const value = Number(trimmed.replace(/[٠-٩]/g, (digit) => String('٠١٢٣٤٥٦٧٨٩'.indexOf(digit))));
  return Number.isFinite(value) ? value : null;
}

export function WellFormScreen() {
  const state = useDemoPackage();
  const outbox = useMemo(() => createOutbox(), []);
  const [entries, setEntries] = useState<OutboxEntry[]>(() => outbox.list());
  const [outcome, setOutcome] = useState<WellOutcome | null>(null);
  const [lat, setLat] = useState('');
  const [lon, setLon] = useState('');
  const [accuracy, setAccuracy] = useState<number | null>(null);
  // كيف أُخذ الموقع: من الهاتف قياس، ومن كتابة قراءة من خريطة. لا يُخلطان.
  const [coordinateType, setCoordinateType] = useState<'measured_gps' | 'read_from_map'>('read_from_map');
  const [depth, setDepth] = useState('');
  const [waterDepth, setWaterDepth] = useState('');
  const [waterLevelDate, setWaterLevelDate] = useState('');
  const [yieldLps, setYieldLps] = useState('');
  const [rockType, setRockType] = useState('');
  const [informationSource, setInformationSource] = useState<InformationSource | ''>('');
  const [drilledOn, setDrilledOn] = useState('');
  const [note, setNote] = useState('');
  const [errors, setErrors] = useState<string[]>([]);
  const [flash, setFlash] = useState<string | null>(null);
  const [locating, setLocating] = useState(false);
  const [importResult, setImportResult] = useState<CsvParseResult | null>(null);
  const [importFlash, setImportFlash] = useState<string | null>(null);

  const refresh = useCallback(() => setEntries(outbox.list()), [outbox]);

  useEffect(() => {
    refresh();
    const onOnline = () => void sync();
    if (typeof window !== 'undefined') window.addEventListener('online', onOnline);
    return () => {
      if (typeof window !== 'undefined') window.removeEventListener('online', onOnline);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [refresh]);

  async function sync() {
    const result = await flushOutbox(outbox);
    refresh();
    if (result.skipped) setFlash('لا شبكة الآن. كل ما في الانتظار محفوظ وسيُرسل عند عودتها.');
    else if (result.sent > 0) setFlash(`أُرسل ${result.sent} إلى المراجعة. لا يغيّر هذا الخريطة ولا النموذج.`);
    else if (result.failed > 0) setFlash('تعذّر إرسال بعض السجلات، وبقيت في الانتظار مع سببها.');
  }

  function takeGps() {
    if (typeof navigator === 'undefined' || !navigator.geolocation) {
      setErrors(['هذا الجهاز لا يعطي موقعًا. أدخل الإحداثيات يدويًا.']);
      return;
    }
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setLat(position.coords.latitude.toFixed(6));
        setLon(position.coords.longitude.toFixed(6));
        setAccuracy(Math.round(position.coords.accuracy));
        setCoordinateType('measured_gps');
        setLocating(false);
      },
      () => {
        setErrors(['تعذر أخذ الموقع. أدخل الإحداثيات يدويًا أو أعد المحاولة في مكان مكشوف.']);
        setLocating(false);
      },
      { enableHighAccuracy: true, timeout: 15000 },
    );
  }

  function submit(event: React.FormEvent) {
    event.preventDefault();
    const result = validateSubmission({
      outcome,
      lat: parseNumber(lat),
      lon: parseNumber(lon),
      accuracyM: accuracy,
      depthM: parseNumber(depth),
      waterDepthM: parseNumber(waterDepth),
      waterLevelDate: waterLevelDate.trim() === '' ? null : waterLevelDate.trim(),
      yieldLps: parseNumber(yieldLps),
      rockType: rockType === '' ? null : rockType,
      informationSource: informationSource === '' ? null : informationSource,
      drilledOn: drilledOn.trim() === '' ? null : drilledOn.trim(),
      note,
      contributorRef: null,
      coordinateType,
    });
    if (!result.ok) {
      setErrors([...result.errors]);
      return;
    }
    setErrors([]);
    outbox.enqueue(result.value);
    refresh();
    setFlash('حُفظ على جهازك في الانتظار. لن يظهر في الخريطة ولن يغيّر النموذج قبل مراجعة بشرية.');
    setOutcome(null);
    setDepth('');
    setWaterDepth('');
    setWaterLevelDate('');
    setYieldLps('');
    setRockType('');
    setInformationSource('');
    setDrilledOn('');
    setNote('');
    void sync();
  }

  function exportCsv() {
    // سجل بلا موقع لا يُكتب في الملف: لا يُخترع له موقع، ولا يُسقط بصمت.
    const located = entries.flatMap((entry) => {
      const { lat, lon } = entry.submission;
      return lat === null || lon === null ? [] : [{ ...entry.submission, lat, lon }];
    });
    const csv = wellsToCsv(
      located.map((submission) => ({
        lat: submission.lat,
        lon: submission.lon,
        outcome: submission.outcome,
        depthM: submission.depthM,
        waterDepthM: submission.waterDepthM,
        waterLevelDate: submission.waterLevelDate,
        yieldLps: submission.yieldLps,
        rockType: submission.rockType,
        drilledOn: submission.drilledOn,
        note: submission.note,
        accuracyM: submission.accuracyM,
        informationSource: submission.informationSource,
      })),
    );
    if (typeof document === 'undefined') return;
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = 'nabaa-wells.csv';
    link.click();
    URL.revokeObjectURL(url);
  }

  async function importCsv(file: File | null) {
    if (!file) return;
    const text = await file.text();
    const result = parseWellsCsv(text);
    setImportResult(result);
    let queued = 0;
    for (const row of result.rows) {
      if (!row.value) continue;
      outbox.enqueue(row.value);
      queued += 1;
    }
    refresh();
    setImportFlash(
      `قُرئ ${result.rows.length} صفًا: ${queued} دخلت الانتظار، و${result.rejected} مرفوضة بأسبابها تحت. لا شيء منها يُحتسب قبل المراجعة.`,
    );
  }

  return (
    <section aria-labelledby="wells-title">
      <h1 id="wells-title" className="wells__title">
        سجّل بئرًا تعرفه
      </h1>
      <p className="wells__lead">
        سجل الآبار هو ما يحوّل الترتيب إلى ثقة. كل ما تسجّله يبقى على جهازك حتى يُرسل، ثم يُراجع قبل أن يُحتسب.
      </p>

      <form className="card wells__form" onSubmit={submit}>
        <fieldset className="wells__field">
          <legend>حالة البئر</legend>
          <div className="wells__outcomes">
            {(Object.keys(OUTCOME_LABELS) as WellOutcome[]).map((key) => (
              <button
                key={key}
                type="button"
                className={`chip ${outcome === key ? 'chip--on' : ''}`}
                aria-pressed={outcome === key}
                onClick={() => setOutcome(key)}
              >
                {OUTCOME_LABELS[key]}
              </button>
            ))}
          </div>
        </fieldset>

        <div className="wells__field">
          <span className="wells__label">الموقع</span>
          <div className="wells__row">
            <input
              className="input"
              inputMode="decimal"
              placeholder="خط العرض"
              value={lat}
              onChange={(event) => setLat(event.target.value)}
            />
            <input
              className="input"
              inputMode="decimal"
              placeholder="خط الطول"
              value={lon}
              onChange={(event) => setLon(event.target.value)}
            />
          </div>
          <button type="button" className="button" onClick={takeGps} disabled={locating}>
            {locating ? 'جارٍ أخذ الموقع…' : 'خذ الموقع من الهاتف'}
          </button>
          <p className="wells__hint">
            {accuracy !== null
              ? `دقة الموقع نحو ${accuracy} متر.`
              : 'الدقة تُعرض لك بعد أخذ الموقع، وتُحفظ مع السجل.'}
          </p>
        </div>

        <div className="wells__row">
          <label className="wells__field">
            <span className="wells__label">العمق الكلي (م)</span>
            <input className="input" inputMode="decimal" value={depth} onChange={(e) => setDepth(e.target.value)} />
          </label>
          <label className="wells__field">
            <span className="wells__label">المنسوب الساكن (م)</span>
            <input
              className="input"
              inputMode="decimal"
              value={waterDepth}
              onChange={(e) => setWaterDepth(e.target.value)}
            />
          </label>
        </div>

        <div className="wells__row">
          <label className="wells__field">
            <span className="wells__label">تاريخ قياس المنسوب</span>
            <input
              className="input"
              placeholder="2024"
              value={waterLevelDate}
              onChange={(e) => setWaterLevelDate(e.target.value)}
            />
          </label>
          <label className="wells__field">
            <span className="wells__label">الإنتاجية (لتر/ثانية)</span>
            <input
              className="input"
              inputMode="decimal"
              value={yieldLps}
              onChange={(e) => setYieldLps(e.target.value)}
            />
          </label>
        </div>

        <div className="wells__row">
          <label className="wells__field">
            <span className="wells__label">نوع الصخور</span>
            <select className="input" value={rockType} onChange={(e) => setRockType(e.target.value)}>
              <option value="">غير محدد</option>
              {ROCK_TYPES.map((rock) => (
                <option key={rock} value={rock}>
                  {rock}
                </option>
              ))}
            </select>
          </label>
          <label className="wells__field">
            <span className="wells__label">مصدر المعلومة</span>
            <select
              className="input"
              value={informationSource}
              onChange={(e) => setInformationSource(e.target.value as InformationSource | '')}
            >
              <option value="">غير محدد</option>
              {(Object.keys(INFORMATION_SOURCE_LABELS) as InformationSource[]).map((key) => (
                <option key={key} value={key}>
                  {INFORMATION_SOURCE_LABELS[key]}
                </option>
              ))}
            </select>
          </label>
        </div>

        <label className="wells__field">
          <span className="wells__label">سنة الحفر (سنة أو سنة-شهر)</span>
          <input className="input" placeholder="2024" value={drilledOn} onChange={(e) => setDrilledOn(e.target.value)} />
        </label>

        <label className="wells__field">
          <span className="wells__label">ملاحظة</span>
          <textarea
            className="input wells__note"
            rows={3}
            placeholder="ما رأيته: لون الماء، ملاحظة الحفّار، أي شيء يساعد المراجعة."
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
        </label>

        {errors.length > 0 && (
          <ul className="wells__errors" role="alert">
            {errors.map((error) => (
              <li key={error}>{error}</li>
            ))}
          </ul>
        )}

        <button type="submit" className="button button--primary">
          احفظ في الانتظار
        </button>
      </form>

      <div className="card wells__csv">
        <h2 className="card__title">استيراد وتصدير CSV</h2>
        <p className="wells__hint">
          نفس الأعمدة في الاتجاهين: lat, lon, status, depth_m, water_level_m, water_level_date, yield_lps,
          rock_type, salinity_ec, drilled_on, information_source, accuracy_m, note.
        </p>
        <div className="wells__row">
          <label className="button">
            استورد ملفًا
            <input
              type="file"
              accept=".csv,text/csv"
              className="wells__file"
              onChange={(event) => void importCsv(event.target.files?.[0] ?? null)}
            />
          </label>
          <button type="button" className="button" onClick={exportCsv} disabled={entries.length === 0}>
            صدّر ما على الجهاز
          </button>
        </div>
        {importFlash && <p className="wells__flash">{importFlash}</p>}
        {importResult && importResult.rows.length > 0 && (
          <table className="wells__csv-table">
            <thead>
              <tr>
                <th scope="col">السطر</th>
                <th scope="col">الحكم</th>
                <th scope="col">السبب</th>
              </tr>
            </thead>
            <tbody>
              {importResult.rows.map((row) => (
                <tr key={row.line} className={row.value ? 'wells__csv-ok' : 'wells__csv-bad'}>
                  <td dir="ltr">{row.line}</td>
                  <td>{row.value ? 'مقبول' : 'مرفوض'}</td>
                  <td>{row.value ? 'دخل الانتظار، ويُراجع قبل الاحتساب.' : row.errors.join(' ')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <div className="card">
        <h2 className="card__title">صندوق الإرسال</h2>
        <p className="wells__hint">
          الحالات: في الانتظار، اتُرفع، مرفوض. لا يُحذف سجل مهما فشل، والفشل يبقى في الانتظار مع سببه.
        </p>
        {entries.length === 0 ? (
          <p className="wells__hint">لا سجلات بعد.</p>
        ) : (
          <ul className="plain-list wells__outbox">
            {entries.map((entry) => (
              <li key={entry.id} className={`wells__entry wells__entry--${entry.state}`}>
                <span className="wells__badge">{STATE_LABEL[entry.state]}</span>
                <span>
                  {OUTCOME_LABELS[entry.submission.outcome]} ·{' '}
                  {entry.submission.lat === null || entry.submission.lon === null
                    ? 'بلا موقع'
                    : `${entry.submission.lat.toFixed(4)}, ${entry.submission.lon.toFixed(4)}`}
                  {entry.submission.depthM ? ` · ${entry.submission.depthM} م` : ''}
                </span>
                {entry.lastError && <span className="wells__error-text">{entry.lastError}</span>}
                {entry.remoteId !== null && <span className="wells__hint">رقم المراجعة {entry.remoteId}</span>}
              </li>
            ))}
          </ul>
        )}
        <button type="button" className="button" onClick={() => void sync()}>
          أرسل ما في الانتظار
        </button>
        {flash && <p className="wells__flash">{flash}</p>}
      </div>

      <div className="card wells__honest">
        <h2 className="card__title">ما يعنيه الإرسال</h2>
        <ul className="plain-list">
          <li>السجل يذهب إلى منطقة استقبال للمراجعة، لا إلى الحساب.</li>
          <li>لا يغيّر الخريطة ولا الترتيب ولا الثقة بذاته.</li>
          <li>لا يُحتسب إلا بعد أن يراجعه إنسان ويؤكد النتيجة.</li>
        </ul>
      </div>

      <p className="wells__hint">
        الحزمة المحمّلة: {state.status === 'ready' ? state.pkg.payload.regionNameAr : 'غير محمّلة'} ·{' '}
        <a href={hrefFor('/')}>العودة إلى الرئيسية</a>
      </p>
    </section>
  );
}
