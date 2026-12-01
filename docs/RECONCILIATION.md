# Cross-source reconciliation: Energy-Charts vs SMARD (v0.2.0)

**Question.** The hourly panel is built from Energy-Charts. Does an independent public source give the same numbers, and what does the 15-min → hourly mean step (limitation 4) remove?

**Second source.** [SMARD.de](https://www.smard.de) (Bundesnetzagentur), which republishes ENTSO-E Transparency data for Germany under Reg. (EU) 543/2013 and is the source Energy-Charts cites for the DE-LU price. Licence: CC BY 4.0, attribution "Bundesnetzagentur | SMARD.de" ([Datennutzung](https://www.smard.de/home/datennutzung)). SMARD notes that the licensing of wholesale prices is under review in the BNetzA HEDWIG proceeding, so **this repo ships only derived statistics, not SMARD series** (raw chunks stay in git-ignored `data/raw/`).

**Run.** `python scripts/run_reconciliation.py --start 2025-11-01 --end 2026-10-31` (data fetched 2026-12-01, Europe/Berlin). Output: `results/reconciliation.json`, `figures/reconciliation_monthly_bias.png`.

SMARD filters used: 4169 (DE-LU day-ahead price, quarter-hour and hour), 410 (grid load / Netzlast), 4359 (residual load), 4068 (PV), 4067 (wind onshore), 1225 (wind offshore). SMARD energy values are MWh per interval and are converted to mean MW. Tolerances: 0.01 €/MWh for prices (published to two decimals); 100 MW for volumes (tool choice, ~0.2 % of mean load).

## 1. Prices: identical

| Check | Intervals | Only in one source | Bias | Max abs diff | Within tolerance |
|---|---:|---:|---:|---:|---:|
| 15-min DA price, Energy-Charts vs SMARD | 35,040 | 0 / 0 | 0.000 | 0.000 €/MWh | 100.0 % |
| Hourly mean of Energy-Charts 15-min vs SMARD hourly | 8,760 | 0 / 0 | -0.0007 | 0.005 €/MWh | 100.0 % |

All 35,040 quarter-hours (365 days incl. the 23-h and 25-h DST days) agree exactly. SMARD's hourly series is the mean of its four quarter-hours rounded to two decimals (max difference 0.005 €/MWh), so the panel's hourly mean is the same concept as SMARD's hourly price. Energy-Charts' raw resolution was 15 min throughout the window.

## 2. Volumes: load identical, renewables and residual load differ in winter months

Hourly, Energy-Charts minus SMARD:

| Series | Mean EC (MW) | Mean SMARD (MW) | Bias (MW, % of SMARD) | MAE (MW) | Max abs diff (MW, at) | Within 100 MW |
|---|---:|---:|---:|---:|---:|---:|
| load_mw | 53,558 | 53,558 | -0.0 (-0.00 %) | 0.0 | 4 (2026-06-25 18:00) | 100.0 % |
| residual_load_mw | 27,788 | 27,703 | 85.6 (0.31 %) | 126.4 | 1,434 (2025-11-13 11:00) | 69.4 % |
| solar_mw | 9,659 | 9,679 | -20.2 (-0.21 %) | 20.2 | 976 (2025-11-05 11:00) | 95.3 % |
| wind_onshore_mw | 12,727 | 12,789 | -62.1 (-0.49 %) | 103.8 | 1,121 (2026-01-01 16:00) | 71.9 % |
| wind_offshore_mw | 3,384 | 3,388 | -3.4 (-0.10 %) | 3.4 | 40 (2025-12-30 00:00) | 100.0 % |

Monthly bias, % of the SMARD monthly mean:

| month | load | residual_load | solar | wind_onshore | wind_offshore |
|---|---:|---:|---:|---:|---:|
| 2025-11 | -0.00 | +1.23 | -3.49 | -2.38 | -0.49 |
| 2025-12 | -0.00 | +0.77 | -4.38 | -0.88 | -0.49 |
| 2026-01 | +0.00 | +1.17 | -0.16 | -2.48 | +0.00 |
| 2026-02 | +0.00 | -0.03 | -0.08 | +0.08 | +0.00 |
| 2026-03 | +0.00 | -0.79 | -0.04 | +1.91 | +0.00 |
| 2026-04 | -0.00 | +0.26 | -0.03 | -0.54 | -0.00 |
| 2026-05 | +0.00 | +0.11 | -0.04 | -0.27 | -0.00 |
| 2026-06 | -0.00 | +0.05 | -0.06 | +0.00 | +0.00 |
| 2026-07 | +0.00 | +0.04 | -0.05 | -0.00 | -0.00 |
| 2026-08 | +0.00 | +0.03 | -0.05 | -0.00 | +0.00 |
| 2026-09 | +0.00 | -0.00 | -0.00 | +0.00 | -0.00 |
| 2026-10 | +0.00 | +0.00 | -0.00 | -0.00 | +0.00 |

![monthly bias](../figures/reconciliation_monthly_bias.png)

Reading:

- **Load** (Energy-Charts `load` vs SMARD Netzlast) is the same series (max 3.8 MW difference, rounding).
- **Solar and wind onshore** are up to 4.4 % and 2.5 % *lower* in Energy-Charts in Nov 2025 - Jan 2026, and wind onshore 1.9 % higher in Mar 2026; from Jun 2026 the two sources agree to < 0.1 %. **Residual load** inherits this (+1.23 % in Nov 2025). The pattern (older months differ, recent months agree) is consistent with the two platforms holding different revision vintages of the TSO generation data, but this was **not verified** - neither API exposes a revision timestamp. Treat winter-2025/26 renewable volumes as uncertain at the ~1-4 % level.
- A related observation: re-running the v0.1 three-month pipeline window today (fresh fetch) moved the Aug - 15 Oct 2026 residual-load mean from 23,137 to 22,888 MW and DE installed solar (start-2026 stock) from 120.56 to 121.69 GW, while prices did not change. Upstream volume data are revised after publication; prices are not.

## 3. What hourly averaging removes (15-min price, SMARD = Energy-Charts)

| Metric | 15-min | Hourly mean |
|---|---:|---:|
| Mean daily max - min (€/MWh) | 167.0 | 144.1 |
| 1-MWh spread indicator: mean(top-4 quarter-hours) - mean(bottom-4) vs max hour - min hour (€/MWh/day) | 155.1 | 144.1 |
| Max / min price (€/MWh) | 747.10 / -499.99 | 697.31 / -499.00 |
| Share of negative intervals | 5.31 % | 5.41 % |

- Only **4.27 %** of the 15-min price variance is within-hour (law of total variance; mean within-hour std 8.99 €/MWh), but it sits at the extremes: the hourly mean cuts the average daily range by **13.7 %** and the largest single within-hour range was 460 €/MWh.
- The 1-MWh spread indicator is **7.6 %** higher on 15-min prices. It picks the 4 best and worst quarter-hours anywhere in the day (non-contiguous, no efficiency, no SoC path), so it is an **upper-bound proxy, not a dispatch result**. A 1-hour battery valued on the hourly panel is biased low by roughly this order; use the 15-min raw data for short-duration storage.
- Negative-price share is slightly *higher* hourly (5.41 % vs 5.31 %): an hour can average below zero although not all its quarter-hours are negative.

## Bug found and fixed while doing this

`energy_charts._parse_v2_frame` (v0.1.0) crashed on any month containing a DST change: Energy-Charts returns `+01:00` and `+02:00` offsets in one payload, pandas parsed them to `object` dtype and `.dt.tz` failed. The v0.1 run window (1 Aug - 15 Oct 2026) never crossed a DST change, so this was not visible. Offset-aware timestamps are now parsed via UTC and converted to Europe/Berlin; unit and live tests cover the March and October changes.

## Limits

- One year (Nov 2025 - Oct 2026), Germany / DE-LU only, as fetched on 2026-12-01; both sources can revise later.
- The 100 MW volume tolerance is a tool choice.
- The cause of the winter renewable differences is not established (see above).

Attribution: Energy-Charts.info (Fraunhofer ISE), CC BY 4.0; Bundesnetzagentur | SMARD.de, CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Statistics derived and modified by this repository.
