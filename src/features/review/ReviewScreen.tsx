import { useCallback, useEffect, useMemo, useState } from 'react';

import { hrefFor } from '../../app/router';
import { apiBase } from '../../data/outbox';
import {
  applyCorrections,
  browserStorage,
  countByAction,
  diffCorrections,
  latestByWell,
  loadDecisions,
  loadPendingSnapshot,
  loadReviewer,
  saveDecision,
  savePendingSnapshot,
  saveReviewer,
  type ReviewDecision,
  type Verification,
} from '../../data/review-store';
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
  readonly drilled_on?: string | null;
  readonly source: string | null;
  readonly notes: string | null;
}

const EDITABLE_FIELDS = ['depth_m', 'static_level_m', 'drilled_on', 'outcome', 'notes'] as const;

const FIELD_LABELS: Record<string, string> = {
  depth_m: 'العمق (م)',
  static_level_m: 'المنسوب الساكن (م)',
  drilled_on: 'تاريخ الحفر',
  outcome: 'النتيجة المعلنة',
  notes: 'ملاحظة',
};

const COORDINATE_LABELS: Record<string, string> = {
  measured_gps: 'قياس GPS',
  read_from_map: 'قراءة من خريطة',
  reported_text: 'وصف نصي',
  unknown: 'غير معروف',
};

const VERIFICATION_OPTIONS: ReadonlyArray<{ key: Verification; label: string }> = [
  { key: 'witnessed', label: 'مشهود' },
  { key: 'documented', label: 'موثّق' },
];

function labelOf(outcome: string): string {
  return OUTCOME_LABELS[outcome as WellOutcome] ?? (outcome === 'unknown' ? 'غير معروف' : outcome);
}

function correctionsPhrase(count: number): string {
  if (count <= 0) return '';
  return count === 1 ? ' مع تصحيح حقل واحد' : ` مع تصحيح ${count} حقول`;
}

function shown(value: unknown): string {
  if (value === null || value === undefined || value === '') return 'غير مسجّل';
  return String(value);
}

/**
 * شاشة المشرف: كل بئر ينتظر قرارًا، والقرار يُحفظ على الجهاز أولًا.
 *
 * لا يدخل أي سجل الحساب بلا فعل شخص: الضغط على «اعتمد» يكتب قرارًا باسم من قرّر ومتى،
 * ومعه القيم السابقة لأي حقل عُدّل. والرفض يبقي السجل ظاهرًا ويُخرجه من الأعداد.
 * الحقول المجهولة لا تمنع الاعتماد: «غير مسجّل» قيمة صحيحة، لا عقبة.
 */
export function ReviewScreen() {
  const storage = browserStorage();
  const base = apiBase();

  const [reviewer, setReviewer] = useState(() => loadReviewer(storage));
  const [token, setToken] = useState('');
  const [rows, setRows] = useState<readonly PendingRow[]>([]);
  const [snapshotAt, setSnapshotAt] = useState<string | null>(null);
  const [decisions, setDecisions] = useState<readonly ReviewDecision[]>(() => loadDecisions(storage));
  const [editing, setEditing] = useState<number | null>(null);
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [flash, setFlash] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const latest = useMemo(() => latestByWell(decisions), [decisions]);
  const counts = useMemo(() => countByAction(decisions), [decisions]);
  const unsyncedCount = useMemo(
    () => [...latest.values()].filter((decision) => !decision.synced).length,
    [latest],
  );

  // القائمة المحفوظة تُعرض فورًا، ثم تُحدَّث من الخادم إن وصل.
  useEffect(() => {
    const snapshot = loadPendingSnapshot(storage);
    if (snapshot) {
      setRows(snapshot.rows as PendingRow[]);
      setSnapshotAt(snapshot.at);
    }
  }, [storage]);

  const load = useCallback(async () => {
    if (!base) {
      setError('لا يوجد عنوان خادم مضبوط. القائمة المعروضة هي آخر قائمة محفوظة على الجهاز.');
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const response = await fetch(`${base}/api/v1/admin/wells/pending`, {
        headers: { 'X-Admin-Token': token },
      });
      if (response.status === 403) {
        setError('رمز المشرف غير صحيح. القائمة المعروضة محفوظة على الجهاز.');
        return;
      }
      if (!response.ok) {
        setError(`تعذّر قراءة قائمة المراجعة (${response.status}). القائمة المعروضة محفوظة على الجهاز.`);
        return;
      }
      const body = (await response.json()) as { pending?: PendingRow[] };
      const pending = body.pending ?? [];
      setRows(pending);
      savePendingSnapshot(pending, storage);
      setSnapshotAt(new Date().toISOString());
    } catch {
      setError('لا اتصال بالخادم. تعمل على القائمة المحفوظة، والقرارات تُحفظ على الجهاز.');
    } finally {
      setLoading(false);
    }
  }, [base, storage, token]);

  useEffect(() => {
    if (token.trim() !== '') void load();
  }, [token, load]);

  function startEdit(row: PendingRow) {
    setEditing(row.id);
    setDraft({
      depth_m: row.depth_m === null ? '' : String(row.depth_m),
      static_level_m: row.static_level_m === null ? '' : String(row.static_level_m),
      drilled_on: row.drilled_on ?? '',
      outcome: row.outcome,
      notes: row.notes ?? '',
    });
  }

  function commit(row: PendingRow, action: 'approved' | 'rejected', verification: Verification) {
    if (reviewer.trim() === '') {
      setFlash('اكتب اسم من قرّر أولًا. الاعتماد فعل شخص، ولا يُسجَّل بلا اسم.');
      return;
    }
    saveReviewer(reviewer.trim(), storage);
    const corrected =
      editing === row.id
        ? { depth_m: draft.depth_m, static_level_m: draft.static_level_m, drilled_on: draft.drilled_on, outcome: draft.outcome, notes: draft.notes }
        : {};
    const corrections = diffCorrections(
      { depth_m: row.depth_m, static_level_m: row.static_level_m, drilled_on: row.drilled_on ?? null, outcome: row.outcome, notes: row.notes },
      { depth_m: row.depth_m, static_level_m: row.static_level_m, drilled_on: row.drilled_on ?? null, outcome: row.outcome, notes: row.notes, ...corrected },
      EDITABLE_FIELDS,
    );
    const decision: ReviewDecision = {
      contributionId: row.id,
      action,
      reviewer: reviewer.trim(),
      decidedAt: new Date().toISOString(),
      verification,
      corrections,
      note: null,
      synced: false,
    };
    setDecisions(saveDecision(decision, storage));
    setEditing(null);
    setFlash(
      action === 'approved'
        ? `اعتُمد السجل #${row.id} بدرجة «${verification === 'witnessed' ? 'مشهود' : 'موثّق'}»${correctionsPhrase(corrections.length)}. محفوظ على هذا الجهاز.`
        : `رُفض السجل #${row.id}. يبقى ظاهرًا ويخرج من الأعداد. محفوظ على الجهاز.`,
    );
    void sync(row, action, verification, corrections, decision);
  }

  async function sync(
    row: PendingRow,
    action: 'approved' | 'rejected',
    verification: Verification,
    corrections: ReviewDecision['corrections'],
    decision: ReviewDecision,
  ) {
    if (!base || token.trim() === '') return;
    try {
      const path = action === 'rejected' ? 'reject' : 'verify';
      const body =
        action === 'rejected'
          ? { reviewer: decision.reviewer, note: 'مرفوض من شاشة المراجعة', corrections }
          : { reviewer: decision.reviewer, outcome: row.outcome, verification, note: null, corrections };
      const response = await fetch(`${base}/api/v1/admin/wells/${row.id}/${path}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Admin-Token': token },
        body: JSON.stringify(body),
      });
      if (!response.ok) {
        setFlash((current) => `${current ?? ''} لم يُرسل إلى الخادم؛ يبقى محفوظًا على الجهاز.`.trim());
        return;
      }
      setDecisions(saveDecision({ ...decision, synced: true }, storage));
    } catch {
      setFlash((current) => `${current ?? ''} لا اتصال: القرار محفوظ على الجهاز وسيُرسل لاحقًا.`.trim());
    }
  }

  return (
    <section aria-labelledby="review-title">
      <h1 id="review-title" className="review__title">
        مراجعة الآبار
      </h1>
      <p className="review__lead">
        لا يدخل أي سجل الحساب قبل قرار هنا. الاعتماد يحتاج درجة إثبات: مشهود أو موثّق. والقرار يُحفظ على
        الجهاز، فالعمل يستمر بلا شبكة.
      </p>

      <div className="review__summary" dir="rtl">
        <span>قيد المراجعة: {rows.filter((row) => !latest.has(row.id)).length}</span>
        <span>معتمد: {counts.approved}</span>
        <span>مرفوض: {counts.rejected}</span>
      </div>
      {unsyncedCount > 0 && (
        <p className="review__sync review__sync--pending">
          {unsyncedCount} قرار محفوظ على هذا الجهاز فقط ولم يصل إلى الخادم. الحزمة تعرض ما وصل الخادم، فقد يبقى
          عدد المعتمد فيها صفرًا حتى تُرسل.
        </p>
      )}

      <label className="review__field">
        <span>من يقرّر</span>
        <input
          className="input"
          value={reviewer}
          onChange={(event) => setReviewer(event.target.value)}
          placeholder="الاسم"
        />
      </label>

      <label className="review__field">
        <span>رمز المشرف (اختياري: بلا رمز تعمل على القائمة المحفوظة)</span>
        <input
          className="input"
          type="password"
          value={token}
          onChange={(event) => setToken(event.target.value)}
          placeholder="NABAA_ADMIN_TOKEN"
        />
      </label>

      {snapshotAt && (
        <p className="review__hint">
          آخر تحديث للقائمة: <span dir="ltr">{snapshotAt.slice(0, 16).replace('T', ' ')}</span>
          {loading ? ' — يجري التحديث…' : ''}
        </p>
      )}
      {error && (
        <p className="review__error" role="alert">
          {error}
        </p>
      )}
      {flash && <p className="review__flash">{flash}</p>}

      {rows.length === 0 ? (
        <p className="review__hint">لا سجل ينتظر المراجعة الآن. القائمة تُجلب من الخادم مرة واحدة وتُحفظ للعمل بلا شبكة.</p>
      ) : (
        <ul className="review__list">
          {rows.map((row) => {
            const decision = latest.get(row.id);
            const corrected = applyCorrections(row as unknown as Record<string, unknown>, decision) as unknown as PendingRow;
            const isEditing = editing === row.id;
            return (
              <li key={row.id} className={`review__item${decision ? ' review__item--decided' : ''}`}>
                <div className="review__head">
                  <span className="review__id">#{row.id}</span>
                  <span className="review__outcome">
                    <span className="chip">{labelOf(corrected.outcome)}</span>
                    {corrected.outcome && corrected.outcome !== 'unknown' && (
                      <span className="review__outcome-raw" dir="ltr">
                        {corrected.outcome}
                      </span>
                    )}
                  </span>
                  <span className="review__coords" dir="ltr">
                    {row.lat.toFixed(5)}, {row.lon.toFixed(5)}
                  </span>
                  {decision && (
                    <span className={`chip chip--${decision.action}`}>
                      {decision.action === 'approved' ? 'معتمد' : 'مرفوض'}
                    </span>
                  )}
                </div>

                {isEditing ? (
                  <div className="review__edit">
                    {EDITABLE_FIELDS.map((field) =>
                      field === 'outcome' ? (
                        <label key={field} className="review__field review__field--inline">
                          <span>{FIELD_LABELS[field]}</span>
                          <select
                            className="input"
                            value={draft.outcome ?? row.outcome}
                            onChange={(event) =>
                              setDraft((current) => ({ ...current, outcome: event.target.value }))
                            }
                          >
                            {(Object.keys(OUTCOME_LABELS) as WellOutcome[]).map((key) => (
                              <option key={key} value={key}>
                                {OUTCOME_LABELS[key]}
                              </option>
                            ))}
                          </select>
                          <span className="review__hint" dir="ltr">
                            القيمة المخزّنة: {draft.outcome ?? row.outcome}
                          </span>
                        </label>
                      ) : (
                        <label key={field} className="review__field review__field--inline">
                          <span>{FIELD_LABELS[field]}</span>
                          <input
                            className="input"
                            dir={field === 'notes' ? 'rtl' : 'ltr'}
                            value={draft[field] ?? ''}
                            onChange={(event) =>
                              setDraft((current) => ({ ...current, [field]: event.target.value }))
                            }
                            placeholder="اتركه فارغًا إن كان غير معروف"
                          />
                        </label>
                      ),
                    )}
                    <p className="review__hint">الحقول الفارغة تُحفظ «غير مسجّل»، ولا تمنع الاعتماد.</p>
                  </div>
                ) : (
                  <dl className="review__facts">
                    <div>
                      <dt>العمق</dt>
                      <dd dir="ltr">{shown(corrected.depth_m)}</dd>
                    </div>
                    <div>
                      <dt>المنسوب الساكن</dt>
                      <dd dir="ltr">{shown(corrected.static_level_m)}</dd>
                    </div>
                    <div>
                      <dt>تاريخ الحفر</dt>
                      <dd dir="ltr">{shown(corrected.drilled_on)}</dd>
                    </div>
                    <div>
                      <dt>تاريخ قياس المنسوب</dt>
                      <dd dir="ltr">{shown(corrected.water_level_date)}</dd>
                    </div>
                    <div>
                      <dt>الإنتاجية (ل/ث)</dt>
                      <dd dir="ltr">{shown(corrected.yield_lps)}</dd>
                    </div>
                    <div>
                      <dt>طريقة الحفر</dt>
                      <dd>{shown((corrected as unknown as Record<string, unknown>).construction)}</dd>
                    </div>
                    <div>
                      <dt>الصخور</dt>
                      <dd>{shown(corrected.rock_type)}</dd>
                    </div>
                    <div>
                      <dt>مصدر المعلومة</dt>
                      <dd>{shown(corrected.information_source)}</dd>
                    </div>
                    <div>
                      <dt>درجة الإسناد</dt>
                      <dd>{COORDINATE_LABELS[corrected.coordinate_type] ?? corrected.coordinate_type}</dd>
                    </div>
                    <div>
                      <dt>المُبلّغ</dt>
                      <dd>{shown(corrected.source)}</dd>
                    </div>
                  </dl>
                )}

                {corrected.notes && <p className="review__notes">{corrected.notes}</p>}

                {decision ? (
                  <>
                    <p className="review__decision">
                      {decision.action === 'approved' ? 'اعتُمد' : 'رُفض'} بواسطة {decision.reviewer} في{' '}
                      <span dir="ltr">{decision.decidedAt.slice(0, 16).replace('T', ' ')}</span>
                      {correctionsPhrase(decision.corrections.length)
                        ? ` —${correctionsPhrase(decision.corrections.length)} (القيم السابقة محفوظة)`
                        : ''}
                    </p>
                    {decision.synced ? (
                      <p className="review__sync review__sync--ok">هذا القرار وصل إلى الخادم.</p>
                    ) : (
                      <p className="review__sync review__sync--pending">
                        هذا القرار محفوظ على هذا الجهاز فقط ولم يصل إلى الخادم بعد. الحزمة تعرض ما وصل
                        الخادم، فقد يبقى هذا البئر غير معتمد فيها حتى تُرسل.
                      </p>
                    )}
                  </>
                ) : null}

                <div className="review__actions">
                  <button
                    type="button"
                    className="button"
                    onClick={() => (isEditing ? setEditing(null) : startEdit(row))}
                  >
                    {isEditing ? 'إلغاء التعديل' : 'عدّل قبل القرار'}
                  </button>
                  {VERIFICATION_OPTIONS.map((option) => (
                    <button
                      key={option.key}
                      type="button"
                      className="button button--primary"
                      onClick={() => commit(row, 'approved', option.key)}
                    >
                      اعتمد · {option.label}
                    </button>
                  ))}
                  <button type="button" className="button button--danger" onClick={() => commit(row, 'rejected', 'claim')}>
                    ارفض
                  </button>
                </div>
              </li>
            );
          })}
        </ul>
      )}

      <p className="review__hint">
        <a href={hrefFor('/wells')}>العودة إلى تسجيل الآبار</a>
      </p>
    </section>
  );
}
