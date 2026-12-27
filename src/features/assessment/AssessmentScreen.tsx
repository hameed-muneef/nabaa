import { useEffect, useMemo, useState } from 'react';

import { hrefFor } from '../../app/router';
import { KnownWellsPanel } from './KnownWellsPanel';
import { createSavedSites } from '../../data/saved-sites';
import { syncApprovedWells } from '../../data/approved-wells';
import type { ApprovedWell } from '../../domain/approved-wells';
import { SYSTEM_LABELS, findLayer } from '../../data/package-format';
import { useDemoPackage } from '../../data/use-package';
import { assess, type Candidate, type RefusalCode } from '../../domain/ranking';
import { ar } from '../../i18n/ar';
import { PackageLoading } from '../package-loading/PackageLoading';
import { parseCoordinate } from '../../lib/arabic-digits';
import './assessment-screen.css';

const CONFIDENCE_LABEL: Record<Candidate['confidence'], string> = {
  low: ar.assessment.confidenceLow,
  medium: ar.assessment.confidenceMedium,
  high: ar.assessment.confidenceHigh,
};

const REFUSAL_TITLE: Record<RefusalCode, string> = {
  outside: ar.assessment.refusedOutside,
  'no-drill': ar.assessment.refusedNoDrill,
  'no-baseline': ar.assessment.refusedNoBaseline,
  'no-layer': ar.assessment.refusedNoLayer,
};

export interface AssessmentScreenProps {
  readonly query: URLSearchParams;
}

export function AssessmentScreen({ query }: AssessmentScreenProps) {
  const state = useDemoPackage();
  const savedSites = useMemo(() => createSavedSites(), []);
  const [approvedWells, setApprovedWells] = useState<readonly ApprovedWell[]>([]);

  useEffect(() => {
    let alive = true;
    void syncApprovedWells().then((result) => {
      if (alive) setApprovedWells(result.wells);
    });
    return () => {
      alive = false;
    };
  }, []);
  const [savedFlash, setSavedFlash] = useState<string | null>(null);
  const point = useMemo(() => {
    const lat = parseCoordinate(query.get('lat') ?? '', 90);
    const lon = parseCoordinate(query.get('lon') ?? '', 180);
    return lat !== null && lon !== null ? { lat, lon } : null;
  }, [query]);

  const result = useMemo(() => {
    if (!point || state.status !== 'ready') return null;
    return assess(point, state.pkg, { radiusM: 1500, topN: 5, approvedWells });
  }, [point, state, approvedWells]);

  if (!point) {
    return (
      <section>
        <h1 className="assess__title">{ar.assessment.title}</h1>
        <p className="assess__lead">{ar.assessment.missingPoint}</p>
        <a className="button button--primary" href={hrefFor('/map')}>
          {ar.assessment.toMap}
        </a>
      </section>
    );
  }

  if (state.status === 'loading') return <PackageLoading state={state} />;
  if (state.status === 'error') {
    return (
      <div className="card">
        <h2 className="card__title">{ar.home.loadFailed}</h2>
        <ul className="plain-list">
          {state.errors.map((error) => (
            <li key={error}>{error}</li>
          ))}
        </ul>
      </div>
    );
  }

  if (!result) return null;

  if (result.kind === 'refused') {
    return (
      <section>
        <h1 className="assess__title">{ar.assessment.title}</h1>
        <div
          className={result.code === 'no-drill' ? 'refusal refusal--danger' : 'refusal'}
          role="alert"
        >
          <p className="refusal__title">{REFUSAL_TITLE[result.code]}</p>
          <p className="refusal__body">{result.reason}</p>
        </div>
        <a className="button" href={hrefFor('/map')}>
          {ar.assessment.backToMap}
        </a>
      </section>
    );
  }

  return (
    <section>
      <h1 className="assess__title">{ar.assessment.title}</h1>
      <p className="assess__point" dir="ltr">
        {point.lat.toFixed(5)}, {point.lon.toFixed(5)}
      </p>

      {result.sample ? (
        <div className="banner banner--sample" role="status">
          <span className="banner__dot" aria-hidden="true" />
          <div>
            <p className="banner__title">{ar.sample.title}</p>
            <p className="banner__body">{ar.sample.body}</p>
          </div>
        </div>
      ) : null}

      <div className="scale-note" role="note">
        <h2 className="scale-note__title">{ar.assessment.scaleTitle}</h2>
        <p className="scale-note__body">
          {ar.assessment.scaleBody(
            Math.round(
              (findLayer(state.pkg, 'potential')?.nativeResolutionDeg ??
                state.pkg.payload.grid.cellSizeDeg) * 110574,
            ),
          )}
        </p>
      </div>

      <p className="assess__meta">
        {ar.assessment.searchedCells(result.searchedCells)}
        {result.excludedByMask > 0 ? ` ${ar.assessment.excludedByMask(result.excludedByMask)}` : ''}
      </p>

      {result.candidates.length === 0 ? (
        <div className="card">
          <p className="assess__lead">{ar.assessment.none}</p>
        </div>
      ) : (
        <ol className="candidates">
          {result.candidates.map((candidate, index) => (
            <li key={`${candidate.lat},${candidate.lon}`} className="candidate">
              <div className="candidate__head">
                <span className="candidate__rank">{index + 1}</span>
                <span className="candidate__score">
                  {candidate.score}
                  <small> من 100</small>
                </span>
                <span className={`chip chip--${candidate.confidence}`}>
                  {ar.assessment.confidence}: {CONFIDENCE_LABEL[candidate.confidence]}
                </span>
                <span className="candidate__distance">
                  {ar.assessment.distance}: {ar.assessment.meters(candidate.distanceM)}
                </span>
              </div>

              <p className="candidate__coords" dir="ltr">
                {candidate.lat.toFixed(5)}, {candidate.lon.toFixed(5)}
              </p>

              {candidate.subsidence === 'moderate' ? (
                <p className="candidate__warn">هبوط أرضي متوسط مسجّل هنا.</p>
              ) : null}

              <div className="candidate__block">
                <h3 className="candidate__subtitle">{ar.assessment.reasons}</h3>
                <ul className="plain-list">
                  {candidate.reasons.map((reason) => (
                    <li key={reason}>{reason}</li>
                  ))}
                </ul>
              </div>

              <details className="candidate__block">
                <summary>{ar.assessment.gaps}</summary>
                <ul className="plain-list">
                  {candidate.gaps.map((gap) => (
                    <li key={gap}>{gap}</li>
                  ))}
                </ul>
              </details>
            </li>
          ))}
        </ol>
      )}

      <KnownWellsPanel pkg={state.pkg} point={point} />

      <div className="card wells-confidence">
        <h2 className="card__title">{ar.wellsConfidence.title}</h2>
        <p>
          <strong>{ar.wellsConfidence[result.wellsConfidence]}</strong> — {result.wellsReason}
        </p>
        <p className="assess__meta">{ar.wellsConfidence.note}</p>
        {result.caveats.length > 0 ? (
          <ul className="plain-list">
            {result.caveats.map((caveat) => (
              <li key={caveat}>{caveat}</li>
            ))}
          </ul>
        ) : null}
      </div>

      <div className="card decline">
        <h2 className="card__title">{ar.decline.title}</h2>
        <h3 className="report__subtitle">{ar.decline.groundTitle}</h3>
        <p className="report__text">
          {ar.decline.groundBody(
            state.pkg.payload.subsidence.maxRateCmPerYear,
            state.pkg.payload.subsidence.periodAr,
            state.pkg.payload.subsidence.sourceAr,
          )}
        </p>
        <h3 className="report__subtitle">{ar.decline.waterTitle}</h3>
        <p className="report__text">{ar.decline.waterBody}</p>
        <p className="report__text">{ar.decline.waterSources}</p>
        <p className="assess__meta">{ar.decline.caution}</p>
      </div>

      <details className="card published">
        <summary className="card__title">{ar.published.title}</summary>
        <ul className="plain-list">
          {ar.published.items.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
        {state.pkg.payload.calibrationContext ? (
          <div className="survey">
            <h3 className="report__subtitle">مسح منشور 1974–1978 (منفصل عن سجلات NWRMIS وعن بلاغات المستخدمين)</h3>
            <p className="report__text">
              {`${state.pkg.payload.calibrationContext.records} سجلًا من USGS OFR 80-774، منها ${
                state.pkg.payload.calibrationContext.recordsFromTable5 ?? 0
              } من الجدول 5 و${state.pkg.payload.calibrationContext.recordsFromNarrative ?? 0} من الحفر الاختبارية.`}
            </p>
            <p className="report__text">
              <strong>
                {`ولا سجل منها بإحداثيات: ${state.pkg.payload.calibrationContext.withCoordinates ?? 0} من ${
                  state.pkg.payload.calibrationContext.records
                }.`}
              </strong>{' '}
              فالسجلات وصفية فقط، ولا يدخل أي منها أي حساب مكاني.
            </p>
            {state.pkg.payload.calibrationContext.byOutcome ? (
              <p className="report__text">
                {`الحالات كما نصّ عليها المصدر: ${state.pkg.payload.calibrationContext.byOutcome.success} ناجحة، و${state.pkg.payload.calibrationContext.byOutcome.dry} جافة، و${state.pkg.payload.calibrationContext.byOutcome.seasonalDry ?? 0} جفت موسميًا، و${state.pkg.payload.calibrationContext.byOutcome.abandoned} مهجورة، و${state.pkg.payload.calibrationContext.byOutcome.unknown} بلا حالة منصوصة.`}
              </p>
            ) : null}
            {state.pkg.payload.calibrationContext.ambiguousHeld ? (
              <p className="report__text">
                {`${state.pkg.payload.calibrationContext.ambiguousHeld} سجلًا بحالة ملتبسة تُركت بلا تصنيف بدل تخمينها.`}
              </p>
            ) : null}
          </div>
        ) : null}

        <ul className="plain-list">
          {ar.published.sources.map((source) => (
            <li key={source}>
              <a href={source} dir="ltr" rel="noreferrer noopener" target="_blank">
                {source}
              </a>
            </li>
          ))}
        </ul>
      </details>

      <details className="card report">
        <summary className="card__title">{ar.assessment.report}</summary>

        <h3 className="report__subtitle">{ar.assessment.reportWeights}</h3>
        <table className="report__table">
          <tbody>
            {state.pkg.payload.weights.map((weight) => (
              <tr key={weight.key}>
                <th scope="row">{weight.key}</th>
                <td dir="ltr">{weight.weight.toFixed(2)}</td>
              </tr>
            ))}
          </tbody>
        </table>

        <h3 className="report__subtitle">{ar.assessment.reportLayers}</h3>
        <table className="report__table">
          <tbody>
            {state.pkg.payload.layers.map((layer) => (
              <tr key={layer.key}>
                <th scope="row">{layer.labelAr}</th>
                <td>{layer.source}</td>
                <td className="report__date">{layer.sourceDate}</td>
                <td className="report__gap">{layer.gaps ?? '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>

        <h3 className="report__subtitle">{ar.assessment.reportSubsidence}</h3>
        <p className="report__text">
          {state.pkg.payload.subsidence.sourceAr} — الفترة {state.pkg.payload.subsidence.periodAr}،
          أعلى معدل {state.pkg.payload.subsidence.maxRateCmPerYear} سم/سنة، وحد الحجب{' '}
          {state.pkg.payload.subsidence.severeThresholdCmPerYear} سم/سنة.
        </p>

        <h3 className="report__subtitle">{ar.assessment.reportPermit}</h3>
        <p className="report__text">{state.pkg.payload.permitNotice.textAr}</p>

        <h3 className="report__subtitle">النظام</h3>
        <p className="report__text">{SYSTEM_LABELS[state.pkg.payload.system]}</p>
      </details>

      <div className="assess__actions">
        <button
          type="button"
          className="button button--primary"
          onClick={() => {
            if (state.status !== 'ready' || !point || result.kind !== 'ranked') return;
            const best = result.candidates[0];
            savedSites.add({
              label: '',
              lat: point.lat,
              lon: point.lon,
              score: best ? best.score : null,
              confidence: best ? best.confidence : null,
              regionId: state.pkg.payload.regionId,
              packageVersion: state.pkg.payload.packageVersion,
              packageChecksum: state.pkg.checksum,
              sample: state.pkg.payload.sample,
              note: null,
            });
            setSavedFlash('حُفظ الموقع مع إصدار الحزمة التي حُسب عليها.');
          }}
        >
          احفظ هذا الموقع
        </button>
        <a className="button" href={hrefFor('/map')}>
          {ar.assessment.backToMap}
        </a>
        <a className="button" href={hrefFor('/saved')}>
          المحفوظات
        </a>
      </div>
      {savedFlash ? <p className="assess__meta">{savedFlash}</p> : null}
    </section>
  );
}
