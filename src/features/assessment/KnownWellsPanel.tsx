import { useEffect, useState } from 'react';

import type { GeoPoint, RegionPackage } from '../../data/package-format';
import {
  fetchNearbyFieldRecords,
  localDepthFinding,
  referenceDepth,
  type NearbyFieldRecord,
} from '../../data/known-wells';
import { ar } from '../../i18n/ar';

export interface KnownWellsPanelProps {
  readonly pkg: RegionPackage;
  readonly point: GeoPoint;
}

const OUTCOME_LABEL: Record<string, string> = {
  dry: 'جاف',
  success: 'منتج للماء',
  salty: 'مالح',
  unknown: 'غير معروفة',
};

function metres(value: number): string {
  return value >= 1000 ? `${(value / 1000).toFixed(1)} كم` : `${Math.round(value)} م`;
}

/**
 * آبار معروفة قرب النقطة: السجلات الميدانية أولًا، ثم أقرب بئر في السجل الوطني.
 * لا استيفاء ولا عمق متوقع، ولا رقم عمق بلا سجل قريب.
 */
export function KnownWellsPanel({ pkg, point }: KnownWellsPanelProps) {
  const [records, setRecords] = useState<readonly NearbyFieldRecord[] | null>(null);
  const [state, setState] = useState<'loading' | 'ready' | 'unavailable'>('loading');

  useEffect(() => {
    let active = true;
    setState('loading');
    fetchNearbyFieldRecords(point).then((rows) => {
      if (!active) return;
      setRecords(rows);
      setState(rows === null ? 'unavailable' : 'ready');
    });
    return () => {
      active = false;
    };
  }, [point.lat, point.lon]);

  const finding = records ? localDepthFinding(records) : null;
  const reference = referenceDepth(pkg, point);
  const shown = (records ?? []).slice(0, 6);

  return (
    <section className="known-wells" aria-labelledby="known-wells-title">
      <h2 className="known-wells__title" id="known-wells-title">
        {ar.knownWells.title}
      </h2>
      <p className="known-wells__lead">{ar.knownWells.lead}</p>

      {state === 'loading' ? <p className="known-wells__muted">{ar.knownWells.loading}</p> : null}
      {state === 'unavailable' ? (
        <p className="known-wells__muted">{ar.knownWells.unavailable}</p>
      ) : null}

      {finding ? (
        <p className="known-wells__statement">
          {finding.kind === 'separated'
            ? ar.knownWells.statementSeparated(
                finding.total,
                finding.deepestDry,
                finding.dryCount,
                finding.shallowestSuccess,
                finding.successCount,
              )
            : null}
          {finding.kind === 'mixed'
            ? ar.knownWells.statementMixed(finding.deepestDry, finding.shallowestSuccess)
            : null}
          {finding.kind === 'one-sided'
            ? ar.knownWells.statementOneSided(
                finding.total,
                finding.outcome === 'dry' ? 'جافة' : 'منتجة للماء',
              )
            : null}
        </p>
      ) : null}
      {state === 'ready' && shown.length === 0 ? (
        <p className="known-wells__muted">{ar.knownWells.noRecords}</p>
      ) : null}

      {shown.length > 0 ? (
        <table className="known-wells__table">
          <thead>
            <tr>
              <th scope="col">{ar.knownWells.distance}</th>
              <th scope="col">{ar.knownWells.outcome}</th>
              <th scope="col">{ar.knownWells.depth}</th>
              <th scope="col">{ar.knownWells.provenance}</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((record) => (
              <tr key={record.id}>
                <td dir="ltr">{metres(record.distance_m)}</td>
                <td>{OUTCOME_LABEL[record.outcome] ?? record.outcome}</td>
                <td dir="ltr">
                  {record.depth_m === null ? '—' : `${record.depth_m.toLocaleString('en-US')} م`}
                </td>
                <td className="known-wells__prov">
                  {record.source ?? 'غير معروف'}، {record.coordinate_type === 'read_from_map' ? 'قراءة من خريطة' : record.coordinate_type}
                  {record.status === 'pending' ? `، ${ar.knownWells.unreviewed}` : ''}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}

      <div className="known-wells__reference">
        <h3 className="known-wells__subtitle">{ar.knownWells.referenceTitle}</h3>
        {reference.kind === 'known' ? (
          <p>
            {ar.knownWells.referenceKnown(reference.depthM, metres(reference.distanceM), reference.year)}
          </p>
        ) : (
          <p className="known-wells__unknown">
            {ar.knownWells.referenceUnknown(
              reference.nearestDistanceM === null ? null : metres(reference.nearestDistanceM),
            )}
          </p>
        )}
      </div>
    </section>
  );
}
