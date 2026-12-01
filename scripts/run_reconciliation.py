"""Reconcile the Energy-Charts panel inputs with SMARD and quantify 15-min -> hourly smoothing.

    python scripts/run_reconciliation.py --start 2025-11-01 --end 2026-10-31
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from epmdata import __version__  # noqa: E402
from epmdata.energy_charts import fetch_day_ahead_prices, fetch_public_power  # noqa: E402
from epmdata.paths import ROOT, RESULTS  # noqa: E402
from epmdata.reconcile import compare_series, hourly_mean, monthly_bias, smoothing_stats  # noqa: E402
from epmdata.smard import LICENCE, fetch_series  # noqa: E402

VOLUME_COLS = ["load_mw", "residual_load_mw", "solar_mw", "wind_onshore_mw", "wind_offshore_mw"]
PRICE_TOL = 0.01  # EUR/MWh: prices are published to 2 decimals
VOLUME_TOL = 100.0  # MW, tool choice (~0.2 % of mean DE load)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2025-11-01")
    ap.add_argument("--end", default="2026-10-31")
    ap.add_argument("--refresh", action="store_true")
    args = ap.parse_args()
    s, e = args.start, args.end

    ec_p = fetch_day_ahead_prices(s, e, refresh=args.refresh)["da_price_eur_mwh"].astype(float)
    ec_pw = fetch_public_power(s, e, refresh=args.refresh)
    sm_pq = fetch_series("da_price_eur_mwh", s, e, resolution="quarterhour", refresh=args.refresh)
    sm_ph = fetch_series("da_price_eur_mwh", s, e, resolution="hour", refresh=args.refresh)

    res: dict = {
        "version": __version__,
        "window": {"start": s, "end": e, "timezone": "Europe/Berlin"},
        "sources": {
            "energy_charts": "api.energy-charts.info v2 (CC BY 4.0; DE-LU price attributed to Bundesnetzagentur | SMARD.de)",
            "smard": LICENCE,
        },
        "tolerances": {"price_eur_mwh": PRICE_TOL, "volume_mw": VOLUME_TOL, "volume_note": "tool choice"},
        "price": {},
        "volumes": {},
        "monthly_bias_pct": {},
        "smoothing": {},
    }
    # Energy-Charts raw resolution check
    step = ec_p.index.to_series().diff().dropna().dt.total_seconds().div(60).value_counts().to_dict()
    res["price"]["energy_charts_step_minutes_counts"] = {str(int(k)): int(v) for k, v in step.items()}

    res["price"]["qh_ec_vs_smard"] = compare_series(ec_p, sm_pq, tol=PRICE_TOL, label_a="ec", label_b="smard")
    ec_h = hourly_mean(ec_p)
    res["price"]["hourly_ec_mean_vs_smard_hour"] = compare_series(ec_h, sm_ph, tol=PRICE_TOL, label_a="ec", label_b="smard")
    res["price"]["hourly_smard_qh_mean_vs_smard_hour"] = compare_series(
        hourly_mean(sm_pq), sm_ph, tol=PRICE_TOL, label_a="smard_qh_mean", label_b="smard_hour"
    )

    ec_pw_h = ec_pw[[c for c in VOLUME_COLS if c in ec_pw.columns]].astype(float).resample("1h").mean()
    for col in VOLUME_COLS:
        sm = fetch_series(col, s, e, resolution="hour", refresh=args.refresh)
        if col not in ec_pw_h.columns:
            res["volumes"][col] = {"error": "not in Energy-Charts public_power"}
            continue
        a = ec_pw_h[col].dropna()
        res["volumes"][col] = compare_series(a, sm, tol=VOLUME_TOL, label_a="ec", label_b="smard")
        mb = monthly_bias(a, sm)
        res["monthly_bias_pct"][col] = {str(k): round(float(v), 2) for k, v in mb["bias_pct"].items()}

    res["smoothing"]["smard_qh"] = smoothing_stats(sm_pq)
    res["smoothing"]["energy_charts_qh"] = smoothing_stats(ec_p)

    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "reconciliation.json").write_text(json.dumps(res, indent=2, default=float), encoding="utf-8")
    _figure(ec_pw_h, s, e)
    print(json.dumps(res, indent=2, default=float))
    return 0


def _figure(ec_pw_h: pd.DataFrame, s: str, e: str) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    js = json.loads((RESULTS / "reconciliation.json").read_text())
    mb = js["monthly_bias_pct"]
    fig, ax = plt.subplots(figsize=(9, 4.2))
    for col, d in mb.items():
        if not d:
            continue
        ax.plot(list(d.keys()), list(d.values()), marker="o", label=col.replace("_mw", ""))
    ax.axhline(0, color="k", lw=0.8)
    ax.set_ylabel("Energy-Charts minus SMARD, % of SMARD mean")
    ax.set_title(f"Monthly bias Energy-Charts vs SMARD (hourly, DE), {s} to {e}")
    ax.tick_params(axis="x", rotation=45)
    ax.legend(fontsize=8, ncol=3)
    ax.grid(alpha=0.3)
    fig.text(0.01, 0.01, "Data: Energy-Charts.info (CC BY 4.0); Bundesnetzagentur | SMARD.de (CC BY 4.0)", fontsize=7)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    out = ROOT / "figures" / "reconciliation_monthly_bias.png"
    out.parent.mkdir(exist_ok=True)
    fig.savefig(out, dpi=130)


if __name__ == "__main__":
    raise SystemExit(main())
