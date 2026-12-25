# Layer: subsidence_los_rate (Amran pilot)

Line-of-sight ground velocity from Sentinel-1, produced by the Nabaa pipeline team, 2026-12-25.

## Files

| File | Content | Units |
| --- | --- | --- |
| `subsidence_los_rate_mm_yr.tif` | LOS velocity, NaN = no data | mm/yr |
| `subsidence_los_rate_sigma_mm_yr.tif` | 1-sigma of the linear fit | mm/yr |
| `subsidence_coverage_fraction.tif` | fraction of the 88 pairs coherent in each cell | 0-1 |
| `subsidence_manifest.json` | machine-readable version of this file | - |

## Grid and conventions

- CRS: EPSG:32638 (WGS 84 / UTM zone 38N), 640 m cells, 163 x 91, origin at 326400 E / 1802800 N.
- No data: NaN.
- Sign: positive = displacement away from the satellite = subsidence. Negative = toward the satellite.
- Measured quantity: LOS velocity, not vertical. Vertical is about LOS / cos(incidence); incidence is 32-34 degrees over the pilot cores.

## Period and geometry

- Period: 2024-01-23 to 2026-12-09, 89 acquisitions, 88 consecutive pairs.
- Orbit: Sentinel-1 path 6, frame 539, DESCENDING.
- Bursts: `006_011721_IW1` (Khamir, Kharif), `006_011720_IW1` (Bani Suraim).
- Processor: ASF HyP3 `INSAR_ISCE_MULTI_BURST`, ISCE2 2.6.5, 20x4 looks (80 m), VV, 80 m then multilooked 8x8.

## Method

Per-pair spatial reference to the median of coherent pixels, per-pair planar ramp removed, coherent mask (coherence >= 0.4 and connected component > 0 in every pair), least-squares inversion of consecutive pairs onto date-wise displacement, linear rate per pixel, sigma from the fit residual. 51.7% of cells are coherent through all 88 pairs.

## Results at the pilot cores

| Core | LOS rate | 1 sigma | Significance | Reading |
| --- | --- | --- | --- | --- |
| Kharif | +4.0 mm/yr | 0.5 | 8.6 sigma | Real subsidence. Indicative vertical ~4.8 mm/yr if purely vertical (order of magnitude). |
| Khamir | +2.4 mm/yr | 1.3 | 1.8 sigma | No detectable motion above the noise floor (about +/- 3 mm/yr). |
| Bani Suraim | +1.7 mm/yr | 1.1 | 1.5 sigma | No detectable motion above the noise floor (about +/- 3 mm/yr). |

## Caveats

1. Per-pair planar ramp removed, so these are differential rates relative to a plane across the tile. Broad regional subsidence is removed by construction; this measures local, settlement-scale motion.
2. Single descending geometry. LOS mixes vertical and horizontal; splitting them needs the ascending track (path 43, bursts 23229930/31/32).
3. The formal 1-sigma assumes white noise. Inflating it several-fold for temporal correlation still leaves Kharif above 2 sigma, but the number is better read as "about 4 mm/yr, low single-digit" than as four decimal places.
4. The rate map still shows broad patches of +/-10 mm/yr away from the cores. Those are atmosphere and unwrapping residual, not ground motion - worth looking at so nobody mistakes them for a hazard layer.

## Credit

Contains modified Copernicus Sentinel data 2024-2026, processed by ESA. InSAR products processed by ASF DAAC HyP3 (`hyp3_isce2` 4.1.4, ISCE 2.6.5).
