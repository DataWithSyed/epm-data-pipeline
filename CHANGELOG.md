# Changelog

## 0.2.0 - 2026-12-01

### Added
- `epmdata.smard`: key-free SMARD.de chart-data client (Bundesnetzagentur, CC BY 4.0) for DE-LU day-ahead price (15-min and hourly), grid load, residual load, PV, wind onshore and offshore; weekly chunks cached in git-ignored `data/raw/`; MWh-per-interval converted to mean MW.
- `epmdata.reconcile`: interval-wise cross-source comparison (coverage, bias, MAE, RMSE, max diff and when, share within tolerance, correlation), per-month bias, complete-hour means, and 15-min -> hourly smoothing statistics (law-of-total-variance split, daily range, 1-MWh top-4/bottom-4 spread proxy, negative-interval shares; DST-aware complete days).
- `scripts/run_reconciliation.py`, `results/reconciliation.json`, `figures/reconciliation_monthly_bias.png`, `docs/RECONCILIATION.md`.
- 10 new tests (21 total).

### Results (Nov 2025 - Oct 2026, fetched 2026-12-01)
- 15-min DA prices identical in both sources (35,040 quarter-hours); grid load identical.
- Solar / wind onshore / residual load differ by up to 4.4 % / 2.5 % / 1.2 % in winter months, < 0.1 % from June 2026; cause not established.
- Hourly averaging: 4.27 % of price variance is within-hour; mean daily range -13.7 %; 1-MWh spread proxy -7.1 % (15-min is +7.6 % over hourly).

### Fixed
- `_parse_v2_frame` crashed on any Energy-Charts payload spanning a DST change (mixed UTC offsets parsed to object dtype). Offset-aware timestamps are now parsed via UTC.

### Changed
- Re-ran the v0.1 pipeline window with a fresh fetch: prices unchanged; residual-load mean 23,137 -> 22,888 MW, installed solar AC 120.56 -> 121.69 GW (upstream revisions); October 2026 Pink Sheet now available (gas 28.50 USD/MMBtu = 86.81 EUR/MWh_th).

## 0.1.0 - 2026-11-09

- Initial fetch / cache / validate / assemble pipeline (Energy-Charts, World Bank Pink Sheet, ECB FX, DEHSt EUA proxy).
