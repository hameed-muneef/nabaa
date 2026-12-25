import { useCallback, useEffect, useMemo, useState } from 'react';

import { hrefFor } from '../../app/router';
import { createOutbox, flushOutbox, type OutboxEntry } from '../../data/outbox';
import { useDemoPackage } from '../../data/use-package';
import { OUTCOME_LABELS, validateSubmission, type WellOutcome } from '../../domain/well-submission';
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
  const [depth, setDepth] = useState('');
  const [waterDepth, setWaterDepth] = useState('');
  const [drilledOn, setDrilledOn] = useState('');
  const [note, setNote] = useState('');
  const [errors, setErrors] = useState<string[]>([]);
  const [flash, setFlash] = useState<string | null>(null);
  const [locating, setLocating] = useState(false);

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
      drilledOn: drilledOn.trim() === '' ? null : drilledOn.trim(),
      note,
      contributorRef: null,
    });
    if (!result.ok) {
      setErrors(result.errors);
      return;
    }
    setErrors([]);
    outbox.enqueue(result.value);
    refresh();
    setFlash('حُفظ على جهازك في الانتظار. لن يظهر في الخريطة ولن يغيّر النموذج قبل مراجعة بشرية.');
    setOutcome(null);
    setDepth('');
    setWaterDepth('');
    setDrilledOn('');
    setNote('');
    void sync();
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
          <legend>النتيجة</legend>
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
            <span className="wells__label">عمق الحفر (م)</span>
            <input className="input" inputMode="decimal" value={depth} onChange={(e) => setDepth(e.target.value)} />
          </label>
          <label className="wells__field">
            <span className="wells__label">عمق الماء (م)</span>
            <input
              className="input"
              inputMode="decimal"
              value={waterDepth}
              onChange={(e) => setWaterDepth(e.target.value)}
            />
          </label>
        </div>

        <label className="wells__field">
          <span className="wells__label">تاريخ الحفر (سنة أو سنة-شهر)</span>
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
                  {OUTCOME_LABELS[entry.submission.outcome]} · {entry.submission.lat.toFixed(4)},{' '}
                  {entry.submission.lon.toFixed(4)}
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
