"""Cross-source reconciliation: Energy-Charts vs SMARD (both CC BY 4.0).

Two questions, answered with real data only:

1. **Do the two public sources agree?** Interval-by-interval comparison of the
   Energy-Charts series used in the hourly panel with the SMARD (Bundesnetzagentur)
   series of the same concept: coverage (timestamps only in one source), bias,
   MAE, RMSE, max |diff| (and when), share of intervals within a tolerance,
   Pearson correlation, and a per-month bias table.
2. **What does the 15-min -> hourly mean step (limitation 4) throw away?**
   Law-of-total-variance split of the 15-min price variance into between-hour and
   within-hour parts, daily max-min spread at 15-min vs hourly, negative-interval
   counts, and a simple 1-MWh spread indicator (mean of the 4 highest minus the 4
   lowest quarter-hours vs highest minus lowest hour per day). The indicator is a
   *non-contiguous upper-bound proxy*, not a dispatch optimisation.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

TZ = "Europe/Berlin"


def compare_series(a: pd.Series, b: pd.Series, *, tol: float, label_a: str = "a", label_b: str = "b") -> dict:
    """Interval-wise comparison of two Berlin-indexed series. diff = a - b."""
    a = a.dropna()
    b = b.dropna()
    both = a.index.intersection(b.index)
    out: dict = {
        f"n_{label_a}": int(len(a)),
        f"n_{label_b}": int(len(b)),
        "n_overlap": int(len(both)),
        f"n_only_{label_a}": int(len(a.index.difference(b.index))),
        f"n_only_{label_b}": int(len(b.index.difference(a.index))),
        "tolerance": tol,
    }
    if len(both) == 0:
        return out
    x = a.loc[both].astype(float)
    y = b.loc[both].astype(float)
    d = x - y
    i_max = d.abs().idxmax()
    out.update(
        {
            f"mean_{label_a}": float(x.mean()),
            f"mean_{label_b}": float(y.mean()),
            "bias": float(d.mean()),
            "bias_pct_of_mean": float(100 * d.mean() / y.mean()) if y.mean() != 0 else float("nan"),
            "mae": float(d.abs().mean()),
            "rmse": float(np.sqrt((d**2).mean())),
            "max_abs_diff": float(d.abs().max()),
            "max_abs_diff_at": str(i_max),
            "share_within_tol_pct": float(100 * (d.abs() <= tol).mean()),
            "corr": float(np.corrcoef(x, y)[0, 1]) if len(both) > 2 and x.std() > 0 and y.std() > 0 else float("nan"),
        }
    )
    return out


def monthly_bias(a: pd.Series, b: pd.Series) -> pd.DataFrame:
    """Per-month mean of a, b and bias (a - b) on the overlapping intervals."""
    both = a.dropna().index.intersection(b.dropna().index)
    df = pd.DataFrame({"a": a.loc[both], "b": b.loc[both]})
    df["month"] = df.index.tz_localize(None).to_period("M") if df.index.tz is None else df.index.tz_convert(TZ).tz_localize(None).to_period("M")
    g = df.groupby("month")
    res = pd.DataFrame({"mean_a": g["a"].mean(), "mean_b": g["b"].mean(), "n": g.size()})
    res["bias"] = res["mean_a"] - res["mean_b"]
    res["bias_pct"] = 100 * res["bias"] / res["mean_b"]
    return res


def hourly_mean(s: pd.Series) -> pd.Series:
    """Mean of complete hours only (4 quarter-hours); incomplete hours are dropped."""
    g = s.dropna().resample("1h")
    m, n = g.mean(), g.count()
    return m[n == 4]


def smoothing_stats(price_qh: pd.Series) -> dict:
    """What hourly averaging of a 15-min price series removes (complete days only)."""
    p = price_qh.dropna().astype(float)
    days = p.index.tz_convert(TZ).normalize()
    counts = p.groupby(days).size()
    # calendar arithmetic: DST days have 23 or 25 hours (92 / 100 quarter-hours)
    hours_per_day = pd.Series(
        [(d.tz_localize(None) + pd.Timedelta(days=1)).tz_localize(TZ) - d for d in counts.index], index=counts.index
    ).dt.total_seconds() / 3600
    complete = counts.index[counts.values == (hours_per_day * 4).astype(int).values]
    p = p[days.isin(complete)]
    hour = p.index.tz_convert("UTC").floor("1h")  # Berlin offsets are whole hours
    h_mean = p.groupby(hour).transform("mean")
    total_var = float(p.var(ddof=0))
    within_var = float(((p - h_mean) ** 2).mean())
    hourly = p.groupby(hour).mean()

    def _daily(s: pd.Series, k: int) -> pd.DataFrame:
        d = s.index.tz_convert(TZ).normalize()
        srt = s.groupby(d).apply(lambda v: np.sort(v.values))
        return pd.DataFrame(
            {
                "range": srt.apply(lambda v: v[-1] - v[0]),
                "topk_minus_botk": srt.apply(lambda v: v[-k:].mean() - v[:k].mean()),
            }
        )

    dq = _daily(p, 4)
    dh = _daily(hourly, 1)
    return {
        "n_days": int(len(complete)),
        "n_quarter_hours": int(len(p)),
        "total_variance": total_var,
        "within_hour_variance": within_var,
        "within_hour_share_pct": 100 * within_var / total_var if total_var > 0 else float("nan"),
        "mean_within_hour_std": float(p.groupby(hour).std(ddof=0).mean()),
        "max_within_hour_range": float((p.groupby(hour).max() - p.groupby(hour).min()).max()),
        "daily_range_qh_mean": float(dq["range"].mean()),
        "daily_range_hourly_mean": float(dh["range"].mean()),
        "daily_range_lost_pct": float(100 * (1 - dh["range"].mean() / dq["range"].mean())),
        "spread_1mwh_qh_mean": float(dq["topk_minus_botk"].mean()),
        "spread_1mwh_hourly_mean": float(dh["topk_minus_botk"].mean()),
        "spread_1mwh_uplift_pct": float(100 * (dq["topk_minus_botk"].mean() / dh["topk_minus_botk"].mean() - 1)),
        "negative_qh_share_pct": float(100 * (p < 0).mean()),
        "negative_hour_share_pct": float(100 * (hourly < 0).mean()),
        "max_qh": float(p.max()),
        "max_hourly": float(hourly.max()),
        "min_qh": float(p.min()),
        "min_hourly": float(hourly.min()),
    }
