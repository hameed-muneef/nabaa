import { hrefFor } from '../../app/router';
import { useDemoPackage } from '../../data/use-package';
import { SYSTEM_LABELS } from '../../data/package-format';
import { ar } from '../../i18n/ar';
import { PackageLoading } from '../package-loading/PackageLoading';
import './home-screen.css';

export function HomeScreen() {
  const state = useDemoPackage();

  return (
    <section aria-labelledby="home-title">
      <h1 id="home-title" className="home__title">
        {ar.home.title}
      </h1>
      <p className="home__lead">{ar.home.lead}</p>

      {state.status === 'ready' && state.pkg.payload.sample ? (
        <div className="banner banner--sample" role="status">
          <span className="banner__dot" aria-hidden="true" />
          <div>
            <p className="banner__title">{ar.sample.title}</p>
            <p className="banner__body">{ar.sample.body}</p>
          </div>
        </div>
      ) : null}

      {state.status === 'loading' ? <PackageLoading state={state} /> : null}

      {state.status === 'error' ? (
        <div className="card">
          <h2 className="card__title">{ar.home.loadFailed}</h2>
          <ul className="plain-list">
            {state.errors.map((error) => (
              <li key={error}>{error}</li>
            ))}
          </ul>
        </div>
      ) : null}

      {state.status === 'ready' ? (
        <>
          <div className="card">
            <h2 className="card__title">{ar.home.regionTitle}</h2>
            <dl className="kv">
              <dt>{ar.home.regionName}</dt>
              <dd>{state.pkg.payload.regionNameAr}</dd>
              <dt>{ar.home.system}</dt>
              <dd>{SYSTEM_LABELS[state.pkg.payload.system]}</dd>
              <dt>{ar.home.version}</dt>
              <dd dir="ltr">{state.pkg.payload.packageVersion}</dd>
              <dt>{ar.home.grid}</dt>
              <dd dir="ltr">
                {state.pkg.payload.grid.width}×{state.pkg.payload.grid.height} ·{' '}
                {Math.round(state.pkg.payload.grid.cellSizeDeg * 111_320)} m
              </dd>
              <dt>{ar.home.baseline}</dt>
              <dd>{ar.home.wellsCount(state.pkg.payload.wellBaseline.count)}</dd>
              <dt>{ar.home.calibration}</dt>
              <dd>
                {state.pkg.payload.calibration.calibrated
                  ? ar.home.calibrated
                  : ar.home.uncalibrated}
              </dd>
            </dl>
          </div>

          <div className="card">
            <h2 className="card__title">{ar.home.layersTitle}</h2>
            <ul className="layerlist">
              {state.pkg.payload.layers.map((layer) => (
                <li key={layer.key} className="layerlist__item">
                  <div className="layerlist__head">
                    <span className="layerlist__name">{layer.labelAr}</span>
                    <span className="layerlist__date">{layer.sourceDate}</span>
                  </div>
                  <p className="layerlist__source">{layer.source}</p>
                  {layer.gaps ? <p className="layerlist__gap">{layer.gaps}</p> : null}
                </li>
              ))}
            </ul>
          </div>
        </>
      ) : null}

      <div className="home__actions">
        <a className="button button--primary" href={hrefFor('/map')}>
          {ar.home.openMap}
        </a>
        <a className="button" href={hrefFor('/wells')}>
          {ar.home.recordSite}
        </a>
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
