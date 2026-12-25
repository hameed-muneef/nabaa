import { useCallback, useEffect, useState } from 'react';

import { hrefFor } from '../../app/router';
import { apiBase } from '../../data/outbox';
import { OUTCOME_LABELS, type WellOutcome } from '../../domain/well-submission';
import './review-screen.css';

interface PendingRow {
  readonly id: number;
  readonly lat: number;
  readonly lon: number;
  readonly outcome: string;
  readonly depth_m: number | null;
  readonly static_level_m: number | null;
  readonly water_level_date: string | null;
  readonly yield_lps: number | null;
  readonly rock_type: string | null;
  readonly information_source: string | null;
  readonly coordinate_type: string;
  readonly source: string | null;
  readonly notes: string | null;
}

const VERIFICATION_OPTIONS = [
  { key: 'witnessed', label: 'مشهود' },
  { key: 'documented', label: 'موثّق' },
] as const;

function labelOf(outcome: string): string {
  return OUTCOME_LABELS[outcome as WellOutcome] ?? outcome;
}

/**
 * شاشة المشرف: كل بئر ينتظر قرارًا. لا يدخل الحساب إلا ما يُعتمد هنا.
 * الاعتماد يحتاج درجة إثبات (مشهود أو موثّق)، ولا يكفي «ادعاء».
 */
export function ReviewScreen() {
  const [token, setToken] = useState('');
  const [rows, setRows] = useState<readonly PendingRow[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [flash, setFlash] = useState<string | null>(null);
  const [busy, setBusy] = useState<number | null>(null);

  const base = apiBase();

  const load = useCallback(async () => {
    if (!base) {
      setError('لا يوجد عنوان خادم مضبوط (VITE_API_BASE). شاشة المشرف تحتاج الخادم.');
      return;
    }
    setError(null);
    try {
      const response = await fetch(`${base}/api/v1/admin/wells/pending`, {
        headers: { 'X-Admin-Token': token },
      });
      if (response.status === 403) {
        setError('رمز المشرف غير صحيح.');
        return;
      }
      if (!response.ok) {
        setError(`تعذّر قراءة قائمة المراجعة (${response.status}).`);
        return;
      }
      const body = (await response.json()) as { pending?: PendingRow[] };
      setRows(body.pending ?? []);
    } catch {
      setError('تعذّر الوصول إلى الخادم. المراجعة تحتاج اتصالًا.');
    }
  }, [base, token]);

  useEffect(() => {
    if (token.trim() !== '') void load();
  }, [token, load]);

  async function decide(row: PendingRow, verification: 'witnessed' | 'documented') {
    setBusy(row.id);
    setFlash(null);
    try {
      const response = await fetch(`${base}/api/v1/admin/wells/${row.id}/verify`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Admin-Token': token },
        body: JSON.stringify({
          reviewer: 'supervisor',
          outcome: row.outcome,
          verification,
          note: null,
        }),
      });
      if (!response.ok) {
        const detail = (await response.json().catch(() => ({}))) as { detail?: string };
        setFlash(detail.detail ?? `فشل الاعتماد (${response.status}).`);
        return;
      }
      setFlash(`اعتُمد السجل ${row.id} بدرجة «${verification === 'witnessed' ? 'مشهود' : 'موثّق'}». صار يدخل الحساب.`);
      await load();
    } catch {
      setFlash('تعذّر إرسال القرار. لم يُعتمد شيء.');
    } finally {
      setBusy(null);
    }
  }

  return (
    <section aria-labelledby="review-title">
      <h1 id="review-title" className="review__title">
        مراجعة الآبار
      </h1>
      <p className="review__lead">
        لا يدخل أي بئر الحساب قبل قرار هنا. الاعتماد يحتاج درجة إثبات: مشهود أو موثّق. البلاغ وحده لا يكفي.
      </p>

      <label className="review__field">
        <span>رمز المشرف</span>
        <input
          className="input"
          type="password"
          value={token}
          onChange={(event) => setToken(event.target.value)}
          placeholder="NABAA_ADMIN_TOKEN"
        />
      </label>

      {error && (
        <p className="review__error" role="alert">
          {error}
        </p>
      )}
      {flash && <p className="review__flash">{flash}</p>}

      {rows.length === 0 && !error ? (
        <p className="review__hint">لا سجل ينتظر المراجعة الآن.</p>
      ) : (
        <ul className="review__list">
          {rows.map((row) => (
            <li key={row.id} className="review__item">
              <div className="review__head">
                <span className="review__id">#{row.id}</span>
                <span className="chip">{labelOf(row.outcome)}</span>
                <span className="review__coords" dir="ltr">
                  {row.lat.toFixed(5)}, {row.lon.toFixed(5)}
                </span>
              </div>
              <dl className="review__facts">
                <div>
                  <dt>العمق</dt>
                  <dd dir="ltr">{row.depth_m ?? '—'}</dd>
                </div>
                <div>
                  <dt>المنسوب الساكن</dt>
                  <dd dir="ltr">{row.static_level_m ?? '—'}</dd>
                </div>
                <div>
                  <dt>تاريخ القياس</dt>
                  <dd dir="ltr">{row.water_level_date ?? '—'}</dd>
                </div>
                <div>
                  <dt>الإنتاجية (ل/ث)</dt>
                  <dd dir="ltr">{row.yield_lps ?? '—'}</dd>
                </div>
                <div>
                  <dt>الصخور</dt>
                  <dd>{row.rock_type ?? '—'}</dd>
                </div>
                <div>
                  <dt>مصدر المعلومة</dt>
                  <dd>{row.information_source ?? '—'}</dd>
                </div>
                <div>
                  <dt>إسناد الإحداثيات</dt>
                  <dd>{row.coordinate_type === 'read_from_map' ? 'قراءة من خريطة' : row.coordinate_type}</dd>
                </div>
                <div>
                  <dt>المُبلّغ</dt>
                  <dd>{row.source ?? '—'}</dd>
                </div>
              </dl>
              {row.notes && <p className="review__notes">{row.notes}</p>}
              <div className="review__actions">
                {VERIFICATION_OPTIONS.map((option) => (
                  <button
                    key={option.key}
                    type="button"
                    className="button button--primary"
                    disabled={busy === row.id || token.trim() === ''}
                    onClick={() => void decide(row, option.key)}
                  >
                    اعتمد · {option.label}
                  </button>
                ))}
              </div>
            </li>
          ))}
        </ul>
      )}

      <p className="review__hint">
        <a href={hrefFor('/wells')}>العودة إلى تسجيل الآبار</a>
      </p>
    </section>
  );
}
