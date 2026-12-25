import { useMemo, useState } from 'react';

import { hrefFor } from '../../app/router';
import { createSavedSites, isCurrent, type SavedSite } from '../../data/saved-sites';
import { useDemoPackage } from '../../data/use-package';
import './saved-screen.css';

const CONFIDENCE_LABEL: Record<NonNullable<SavedSite['confidence']>, string> = {
  low: 'منخفضة',
  medium: 'متوسطة',
  high: 'عالية',
};

export function SavedScreen() {
  const state = useDemoPackage();
  const store = useMemo(() => createSavedSites(), []);
  const [sites, setSites] = useState<SavedSite[]>(() => store.list());

  const regionId = state.status === 'ready' ? state.pkg.payload.regionId : null;
  const packageVersion = state.status === 'ready' ? state.pkg.payload.packageVersion : null;
  const checksum = state.status === 'ready' ? state.pkg.checksum : null;

  function remove(id: string) {
    store.remove(id);
    setSites(store.list());
  }

  return (
    <section aria-labelledby="saved-title">
      <h1 id="saved-title" className="saved__title">
        المواقع المحفوظة
      </h1>
      <p className="saved__lead">
        كل موقع محفوظ يحمل درجته وثقته وإصدار الحزمة التي حُسب منها. إن تغيّرت الحزمة يظهر السجل قديمًا، ولا يبدو
        كأنه نتيجة اليوم.
      </p>

      {sites.length === 0 ? (
        <div className="card">
          <p className="saved__empty">لا مواقع محفوظة بعد. افتح الخريطة، اختر نقطة، ثم احفظ التوصية.</p>
          <a className="button button--primary" href={hrefFor('/map')}>
            افتح الخريطة
          </a>
        </div>
      ) : (
        <ul className="plain-list saved__list">
          {sites.map((site) => {
            const current =
              regionId !== null && packageVersion !== null && checksum !== null
                ? isCurrent(site, regionId, packageVersion, checksum)
                : false;
            return (
              <li key={site.id} className="card saved__item">
                <div className="saved__head">
                  <strong>{site.label || 'موقع بلا اسم'}</strong>
                  <span className={`saved__flag ${current ? 'saved__flag--ok' : 'saved__flag--stale'}`}>
                    {current ? 'مطابق للحزمة الحالية' : 'محسوب على حزمة أقدم'}
                  </span>
                </div>
                <p className="saved__meta">
                  {site.lat.toFixed(5)}, {site.lon.toFixed(5)}
                  {site.score !== null ? ` · الدرجة ${site.score} من 100` : ' · بلا درجة'}
                  {site.confidence ? ` · الثقة ${CONFIDENCE_LABEL[site.confidence]}` : ''}
                </p>
                <p className="saved__meta">
                  الحزمة: {site.regionId} · {site.packageVersion} · {site.packageChecksum.slice(0, 8)}
                  {site.sample ? ' · بيانات تجريبية' : ''}
                </p>
                {site.note && <p className="saved__note">{site.note}</p>}
                <div className="saved__actions">
                  <a
                    className="button"
                    href={hrefFor('/assessment', { lat: site.lat.toFixed(6), lon: site.lon.toFixed(6) })}
                  >
                    أعد الحساب الآن
                  </a>
                  <button type="button" className="button" onClick={() => remove(site.id)}>
                    احذف
                  </button>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
