# epm-data-pipeline

**Step 1** of the [European Power Market Lab](https://github.com/DataWithSyed/eu-power-market-lab).

Reproducible **fetch → cache → validate → assemble** pipeline for public European power-market inputs used by the rest of the lab:

| Stream | Source | Licence / attribution |
|---|---|---|
| DE-LU day-ahead price, DE public net generation / load / residual load, installed power | [Energy-Charts](https://api.energy-charts.info) v2 (Fraunhofer ISE); DE-LU prices from Bundesnetzagentur \| SMARD.de | **CC BY 4.0** — attribute as required; non-CC BY bidding zones are refused |
| Natural gas Europe (TTF proxy), SA thermal coal, Brent | World Bank Pink Sheet monthly | **CC BY 4.0** — World Bank Commodity Price Data |
| USD per EUR | ECB Data Portal `EXR/M.USD.EUR.SP00.A` | ECB free reuse with attribution |
| EUA carbon **proxy** | German primary-auction VWAP (`data/reference/eua_dehst_annual.csv`) | Official DEHSt / EEX public figures (not futures) |

Raw API payloads stay in `data/raw/` (**git-ignored**). This repo ships fetch scripts + a small attributed EUA reference table, not a wholesale redistribution of restricted feeds.

## New in v0.2.0: cross-source reconciliation with SMARD

`python scripts/run_reconciliation.py --start 2025-11-01 --end 2026-10-31` checks every Energy-Charts input against the Bundesnetzagentur's SMARD.de (CC BY 4.0) and measures what the 15-min → hourly step removes. Full write-up: [`docs/RECONCILIATION.md`](docs/RECONCILIATION.md).

| Check (Nov 2025 – Oct 2026, fetched 2026-12-01) | Result |
|---|---|
| 15-min DE-LU DA price, 35,040 quarter-hours | **identical** (max diff 0.000 €/MWh); SMARD hourly = mean of 4 quarter-hours (≤ 0.005) |
| Grid load, 8,760 h | **identical** (max diff 3.8 MW) |
| Solar / wind onshore | annual bias −0.21 % / −0.49 %, but **−3.5 % / −4.4 % (solar, Nov/Dec 2025)** and **−2.5 % … +1.9 % (wind onshore)** in winter months; < 0.1 % from Jun 2026 |
| Residual load | +0.31 % (+85.6 MW) overall, up to +1.23 % in a month; only 69.4 % of hours within 100 MW |
| 15-min vs hourly price | within-hour variance only **4.27 %** of total, but hourly averaging cuts the mean daily range **13.7 %** (167.0 → 144.1 €/MWh) and a 1-MWh top-4/bottom-4 spread proxy is **+7.6 %** on 15-min prices (upper-bound indicator, not a dispatch result) |

**Fixed:** v0.1.0 crashed on any month containing a DST change (mixed `+01:00`/`+02:00` offsets); the v0.1 window happened not to cross one. Cause of the winter renewable differences is **not established** (consistent with different revision vintages; neither API exposes revision times).

## Measured results (real run, 2026-08-01 → 2026-10-15; re-run 2026-12-01)

All figures below come from `python scripts/run_pipeline.py --start 2026-08-01 --end 2026-10-15`, first run 2026-11-09 and re-run with a fresh fetch on 2026-12-01. None are invented. Prices did not change between the two runs; upstream volumes and installed capacity were revised (residual-load mean 23,137 → 22,888 MW, solar AC 120.56 → 121.69 GW), and the October 2026 Pink Sheet values are now published.

| Fact | Value |
|---|---|
| Hourly panel rows | **1,824** (76 days × 24 h) |
| DE-LU DA price mean | **140.48 €/MWh** |
| DA price min / max | **−19.00 / 697.31 €/MWh** |
| Share of hours with negative DA price | **5.15 %** (94 h) |
| Residual load mean / min / max | **22,888 / −12,891 / 59,478 MW** (v0.1 run: 23,137 / −13,991 / 59,478) |
| Sep 2026 mean DA price | **144.82 €/MWh** |
| Sep 2026 World Bank gas Europe | **25.42 USD/MMBtu** ≈ **75.34 €/MWh_th** (ECB FX) |
| EUA proxy (DEHSt H1-2026 VWAP) | **76.02 €/tCO₂** |
| DE installed solar (AC), latest yearly stock (Energy-Charts period 2026-01-01) | **121.69 GW** |
| DE installed wind onshore, same period | **72.46 GW** |

Monthly drivers (pipeline output):

| month | DA mean €/MWh | gas USD/MMBtu | gas €/MWh_th | coal USD/t | EUA €/t |
|---|---:|---:|---:|---:|---:|
| 2026-08 | 126.89 | 21.11 | 62.13 | 96.8 | 76.02 |
| 2026-09 | 144.82 | 25.42 | 75.34 | 98.2 | 76.02 |
| 2026-10 | 159.89 | 28.50 | 86.81 | 100.0 | 76.02 |

See `results/summary.json` and `results/measured_facts.md` for the machine-readable dump.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python scripts/run_pipeline.py --start 2026-08-01 --end 2026-10-15
python scripts/run_reconciliation.py --start 2025-11-01 --end 2026-10-31   # v0.2.0, ~370 SMARD + 24 Energy-Charts requests
pytest -q
```

Outputs:

- `data/processed/hourly_panel.csv` (+ `.parquet`)
- `data/processed/monthly_drivers.csv`
- `data/processed/installed_power_de_yearly.csv`
- `results/summary.json`
- `results/reconciliation.json`, `figures/reconciliation_monthly_bias.png` (v0.2.0)

## Tests

`pytest -q` — **21 passed** (schema / EUA reference / validators / Energy-Charts parser incl. DST changes / SMARD chunk parsing / reconciliation maths / live short-window fetches / full pipeline). Set `EPM_SKIP_LIVE=1` to skip network tests.

## Package layout

```
src/epmdata/
  energy_charts.py   # v2 price, public_power, installed_power (+ CC BY licence gate)
  smard.py           # SMARD.de chart-data client (second source, v0.2.0)
  reconcile.py       # cross-source comparison + 15-min smoothing stats (v0.2.0)
  world_bank.py      # Pink Sheet fuels
  ecb.py             # USD/EUR
  eua.py             # DEHSt auction-average proxy
  assemble.py        # hourly panel + monthly drivers
  validate.py        # data-quality reports
  schema.py          # column contracts + SourceMeta
scripts/run_pipeline.py
scripts/run_reconciliation.py
tests/
docs/sources.md
docs/limitations.md
docs/RECONCILIATION.md
```

## Related work (not duplicated)

- [eu-power-market-lab](https://github.com/DataWithSyed/eu-power-market-lab) — umbrella roadmap
- [clean-spreads-fuel-switching-de](https://github.com/DataWithSyed/clean-spreads-fuel-switching-de) — SRMC / switching price study (reuses same public sources)
- [de-day-ahead-price-forecasting](https://github.com/DataWithSyed/de-day-ahead-price-forecasting) — forecast models that will consume this panel in step 5

## Limitations

Read [`docs/limitations.md`](docs/limitations.md). Short version: EUA is an **auction-average proxy** (not futures); fuels are **monthly** Pink Sheet benchmarks; 15-min data is averaged to hours; no ENTSO-E token; Energy-Charts rate limits apply.

## Licence

MIT for code. Upstream data keep their own licences — always attribute (Energy-Charts.info / Bundesnetzagentur | SMARD.de / World Bank / ECB / DEHSt). SMARD series are not redistributed; only derived reconciliation statistics are committed.
