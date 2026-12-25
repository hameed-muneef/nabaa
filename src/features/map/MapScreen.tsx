import { useMemo, useState } from 'react';

import { hrefFor } from '../../app/router';
import {
  cellCenter,
  cellOf,
  findLayer,
  packageCovers,
  valueAt,
  type GeoPoint,
  type RegionPackage,
} from '../../data/package-format';
import { useDemoPackage } from '../../data/use-package';
import { ar } from '../../i18n/ar';
import { parseCoordinate } from '../../lib/arabic-digits';
import './map-screen.css';

const CELL_PX = 12;

function mix(from: number, to: number, t: number): number {
  return Math.round(from + (to - from) * t);
}

/** تدرّج من الرملي (أولوية منخفضة) إلى الأخضر المزرق (أولوية عالية). */
function potentialColor(value: number): string {
  const t = Math.max(0, Math.min(1, value / 100));
  const r = mix(246, 15, t);
  const g = mix(244, 118, t);
  const b = mix(239, 110, t);
  return `rgb(${r}, ${g}, ${b})`;
}

interface GridProps {
  readonly pkg: RegionPackage;
  readonly selected: GeoPoint | null;
  readonly onPick: (point: GeoPoint) => void;
}

function GridCanvas({ pkg, selected, onPick }: GridProps) {
  const { width, height } = pkg.payload.grid;
  const potential = findLayer(pkg, 'potential');
  const mask = findLayer(pkg, 'subsidence');

  const cells = useMemo(() => {
    const out: { key: string; x: number; y: number; fill: string; mask: number }[] = [];
    for (let row = 0; row < height; row += 1) {
      for (let col = 0; col < width; col += 1) {
        const value = potential ? valueAt(potential, pkg.payload.grid, { row, col }) : 0;
        const maskValue = mask ? valueAt(mask, pkg.payload.grid, { row, col }) : 0;
        out.push({
          key: `${row}:${col}`,
          x: col * CELL_PX,
          y: row * CELL_PX,
          fill: potentialColor(value),
          mask: maskValue,
        });
      }
    }
    return out;
  }, [pkg, potential, mask, width, height]);

  const selectedCell = selected ? cellOf(pkg, selected) : null;

  return (
    <svg
      className="grid"
      viewBox={`0 0 ${width * CELL_PX} ${height * CELL_PX}`}
      role="img"
      aria-label={ar.map.title}
      onClick={(event) => {
        const box = event.currentTarget.getBoundingClientRect();
        const x = ((event.clientX - box.left) / box.width) * width * CELL_PX;
        const y = ((event.clientY - box.top) / box.height) * height * CELL_PX;
        const col = Math.floor(x / CELL_PX);
        const row = Math.floor(y / CELL_PX);
        if (row < 0 || col < 0 || row >= height || col >= width) return;
        onPick(cellCenter(pkg, { row, col }));
      }}
    >
      {cells.map((cell) => (
        <rect
          key={cell.key}
          x={cell.x}
          y={cell.y}
          width={CELL_PX}
          height={CELL_PX}
          fill={cell.fill}
        />
      ))}
      {cells
        .filter((cell) => cell.mask > 0)
        .map((cell) => (
          <rect
            key={`m-${cell.key}`}
            x={cell.x}
            y={cell.y}
            width={CELL_PX}
            height={CELL_PX}
            className={cell.mask >= 2 ? 'grid__mask grid__mask--severe' : 'grid__mask'}
          />
        ))}
      {selectedCell ? (
        <rect
          x={selectedCell.col * CELL_PX}
          y={selectedCell.row * CELL_PX}
          width={CELL_PX}
          height={CELL_PX}
          className="grid__selected"
        />
      ) : null}
    </svg>
  );
}

export function MapScreen() {
  const state = useDemoPackage();
  const [point, setPoint] = useState<GeoPoint | null>(null);
  const [latText, setLatText] = useState('');
  const [lonText, setLonText] = useState('');
  const [message, setMessage] = useState<string | null>(null);
  const [locating, setLocating] = useState(false);

  if (state.status === 'loading') {
    return <p className="map__muted">{ar.home.loading}</p>;
  }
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

  const pkg = state.pkg;
  const selectedCell = point ? cellOf(pkg, point) : null;
  const mask = findLayer(pkg, 'subsidence');
  const selectedMask = selectedCell && mask ? valueAt(mask, pkg.payload.grid, selectedCell) : 0;

  const pick = (next: GeoPoint) => {
    setPoint(next);
    setLatText(next.lat.toFixed(5));
    setLonText(next.lon.toFixed(5));
    setMessage(null);
  };

  const useGps = () => {
    if (!('geolocation' in navigator)) {
      setMessage(ar.map.gpsUnsupported);
      return;
    }
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setLocating(false);
        const next = { lat: position.coords.latitude, lon: position.coords.longitude };
        if (!packageCovers(pkg, next)) {
          setMessage(ar.map.outside);
          return;
        }
        pick(next);
      },
      () => {
        setLocating(false);
        setMessage(ar.map.gpsDenied);
      },
      { enableHighAccuracy: true, timeout: 8000, maximumAge: 30000 },
    );
  };

  const applyManual = () => {
    const lat = parseCoordinate(latText, 90);
    const lon = parseCoordinate(lonText, 180);
    if (lat === null || lon === null) {
      setMessage(ar.map.invalid);
      return;
    }
    const next = { lat, lon };
    if (!packageCovers(pkg, next)) {
      setMessage(ar.map.outside);
      return;
    }
    pick(next);
  };

  return (
    <section aria-labelledby="map-title">
      <h1 id="map-title" className="map__title">
        {ar.map.title}
      </h1>
      <p className="map__lead">{ar.map.lead}</p>

      <div className="map__canvas">
        <GridCanvas pkg={pkg} selected={point} onPick={pick} />
      </div>

      <div className="map__legend" aria-label={ar.map.legend}>
        <span className="map__legend-item">
          <i className="map__swatch map__swatch--high" aria-hidden="true" /> {ar.map.legendHigh}
        </span>
        <span className="map__legend-item">
          <i className="map__swatch map__swatch--low" aria-hidden="true" /> {ar.map.legendLow}
        </span>
        <span className="map__legend-item">
          <i className="map__swatch map__swatch--severe" aria-hidden="true" /> {ar.map.legendSevere}
        </span>
        <span className="map__legend-item">
          <i className="map__swatch map__swatch--moderate" aria-hidden="true" />{' '}
          {ar.map.legendModerate}
        </span>
      </div>

      <p className="map__note">
        {ar.map.gridNote(Math.round(pkg.payload.grid.cellSizeDeg * 111_320))}
      </p>

      <div className="card">
        <div className="map__fields">
          <label className="map__field">
            <span>{ar.map.lat}</span>
            <input
              inputMode="decimal"
              value={latText}
              onChange={(event) => setLatText(event.target.value)}
              placeholder="15.35200"
              dir="ltr"
            />
          </label>
          <label className="map__field">
            <span>{ar.map.lon}</span>
            <input
              inputMode="decimal"
              value={lonText}
              onChange={(event) => setLonText(event.target.value)}
              placeholder="44.20500"
              dir="ltr"
            />
          </label>
        </div>

        <div className="map__actions">
          <button type="button" className="button" onClick={applyManual}>
            {ar.map.applyCoords}
          </button>
          <button type="button" className="button" onClick={useGps} disabled={locating}>
            {locating ? ar.map.locating : ar.map.useGps}
          </button>
        </div>

        {message ? (
          <p className="map__message" role="alert">
            {message}
          </p>
        ) : null}

        {point ? (
          <p className="map__selected" dir="ltr">
            {point.lat.toFixed(5)}, {point.lon.toFixed(5)}
          </p>
        ) : null}

        {selectedMask >= 2 ? <p className="map__warning">{ar.map.inSevere}</p> : null}
      </div>

      {point ? (
        <div className="map__cta">
          <a
            className="button button--primary"
            href={hrefFor('/assessment', {
              lat: point.lat.toFixed(5),
              lon: point.lon.toFixed(5),
            })}
          >
            {ar.map.calculate}
          </a>
        </div>
      ) : null}
    </section>
  );
}
