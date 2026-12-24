import { evaluateSite } from '../../domain/confidence';
import { ar } from '../../i18n/ar';
import './site-screen.css';

interface LayerRow {
  readonly id: string;
  readonly label: string;
  readonly shipped: boolean;
}

/**
 * Phase 0 ships no map tiles, no geological layer and no priority grid yet, so every row is
 * unshipped and the evaluation below refuses to produce a score. That refusal is the feature:
 * the screen has to show the gap as a gap (paper §7.2), not fill it with a plausible number.
 */
const LAYERS: readonly LayerRow[] = [
  { id: 'basemap', label: 'خريطة الظل التضاريسي (نموذج 90 م)', shipped: false },
  { id: 'geology', label: 'الخريطة الجيولوجية المبسطة', shipped: false },
  { id: 'grid', label: 'شبكة الأولوية 250 م', shipped: false },
  { id: 'subsidence', label: 'طبقة الهبوط الأرضي «لا تحفر هنا»', shipped: false },
];

const EVALUATION = evaluateSite({
  layers: { geology: 'missing', wells: 'missing', grid: 'missing' },
  calibrated: false,
});

export function SiteScreen() {
  return (
    <section aria-labelledby="site-title">
      <h1 id="site-title" className="site__title">
        {ar.site.title}
      </h1>
      <p className="site__lead">{ar.site.lead}</p>

      <div className="banner" role="status">
        <span className="banner__dot" aria-hidden="true" />
        <div>
          <p className="banner__title">{ar.offline.title}</p>
          <p className="banner__body">{ar.offline.body}</p>
        </div>
      </div>

      <div className="map-placeholder" aria-label={ar.site.mapTitle}>
        <div>
          <p className="map-placeholder__label">{ar.site.mapPlaceholder}</p>
          <p className="map-placeholder__hint">{ar.site.mapHint}</p>
        </div>
      </div>

      <div className="card">
        <h2 className="card__title">{ar.site.scoreTitle}</h2>
        {EVALUATION.kind === 'refused' ? (
          <p className="score-refused">{EVALUATION.reason}</p>
        ) : (
          <p className="score-refused">
            {EVALUATION.score} — {EVALUATION.confidence}
          </p>
        )}
      </div>

      <div className="card">
        <h2 className="card__title">{ar.site.layersTitle}</h2>
        {LAYERS.map((layer) => (
          <div className="layer-row" key={layer.id}>
            <span className="layer-row__name">{layer.label}</span>
            <span className={layer.shipped ? 'badge badge--on' : 'badge'}>
              {layer.shipped ? ar.site.layerState.shipped : ar.site.layerState.missing}
            </span>
          </div>
        ))}
      </div>

      <div className="card">
        <h2 className="card__title">{ar.honesty.title}</h2>
        <ul className="plain-list">
          {ar.honesty.items.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </div>
    </section>
  );
}
