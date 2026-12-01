"""Unit tests for the SMARD client, the reconciliation maths and the DST parser fix."""
from __future__ import annotations

import os

import numpy as np
import pandas as pd
import pytest

from epmdata.energy_charts import _parse_v2_frame
from epmdata.reconcile import compare_series, hourly_mean, monthly_bias, smoothing_stats
from epmdata.smard import chunk_starts, fetch_series, parse_chunk

TZ = "Europe/Berlin"


def _ms(ts: str) -> int:
    return int(pd.Timestamp(ts, tz=TZ).tz_convert("UTC").value // 1_000_000)


def test_parse_v2_frame_handles_dst_change():
    payload = {
        "data": [
            {"timestamp": "2026-03-29T01:45:00+01:00", "values": {"day_ahead_price": 1.0}},
            {"timestamp": "2026-03-29T03:00:00+02:00", "values": {"day_ahead_price": 2.0}},
            {"timestamp": "2026-10-25T02:45:00+02:00", "values": {"day_ahead_price": 3.0}},
            {"timestamp": "2026-10-25T02:00:00+01:00", "values": {"day_ahead_price": 4.0}},
        ]
    }
    df = _parse_v2_frame(payload, {"day_ahead_price": "p"})
    assert isinstance(df.index, pd.DatetimeIndex)
    assert "Berlin" in str(df.index.tz)
    # 01:45 CET and 03:00 CEST are 15 minutes apart in absolute time
    assert df.index[1] - df.index[0] == pd.Timedelta(minutes=15)
    assert df.index[3] - df.index[2] == pd.Timedelta(minutes=15)


def test_parse_chunk_energy_to_mw_and_drops_nulls():
    t0 = _ms("2026-06-01 00:00")
    payload = {"series": [[t0, 1000.0], [t0 + 900_000, 1100.0], [t0 + 1_800_000, None]]}
    s = parse_chunk(payload, kind="energy", resolution="quarterhour")
    assert list(s.values) == [4000.0, 4400.0]  # MWh per 15 min x 4 = MW
    h = parse_chunk(payload, kind="energy", resolution="hour")
    assert list(h.values) == [1000.0, 1100.0]
    p = parse_chunk(payload, kind="price", resolution="quarterhour")
    assert p.iloc[0] == 1000.0


def test_chunk_starts_overlap_selection():
    weeks = [_ms(d) for d in ("2026-10-12", "2026-10-19", "2026-10-26", "2026-11-02")]
    sel = chunk_starts(weeks, "2026-10-25", "2026-10-26")
    assert sel == [weeks[1], weeks[2]]
    assert chunk_starts(weeks, "2027-01-01", "2027-01-02") == []


def test_compare_series_stats():
    idx = pd.date_range("2026-01-01", periods=5, freq="1h", tz=TZ)
    a = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0], index=idx)
    b = pd.Series([1.0, 2.0, 3.0, 4.0, 7.0], index=idx).drop(idx[0])
    r = compare_series(a, b, tol=0.01, label_a="a", label_b="b")
    assert r["n_overlap"] == 4 and r["n_only_a"] == 1 and r["n_only_b"] == 0
    assert r["bias"] == pytest.approx(-0.5)
    assert r["max_abs_diff"] == pytest.approx(2.0)
    assert r["share_within_tol_pct"] == pytest.approx(75.0)


def test_monthly_bias_pct():
    idx = pd.date_range("2026-01-31 22:00", periods=4, freq="1h", tz=TZ)
    a = pd.Series([110.0, 110.0, 90.0, 90.0], index=idx)
    b = pd.Series([100.0] * 4, index=idx)
    mb = monthly_bias(a, b)
    assert list(mb["bias_pct"].round(6)) == [10.0, -10.0]


def test_hourly_mean_drops_incomplete_hours():
    idx = pd.date_range("2026-01-01", periods=7, freq="15min", tz=TZ)
    h = hourly_mean(pd.Series(np.arange(7.0), index=idx))
    assert len(h) == 1 and h.iloc[0] == pytest.approx(1.5)


def test_smoothing_stats_constant_hours_have_no_within_hour_variance():
    idx = pd.date_range("2026-01-05", periods=96, freq="15min", tz=TZ)
    vals = np.repeat(np.arange(24.0), 4)
    st = smoothing_stats(pd.Series(vals, index=idx))
    assert st["n_days"] == 1
    assert st["within_hour_share_pct"] == pytest.approx(0.0)
    assert st["daily_range_qh_mean"] == pytest.approx(23.0)
    assert st["daily_range_hourly_mean"] == pytest.approx(23.0)
    assert st["spread_1mwh_uplift_pct"] == pytest.approx(0.0)


def test_smoothing_stats_within_hour_zigzag():
    idx = pd.date_range("2026-01-05", periods=96, freq="15min", tz=TZ)
    vals = np.tile([0.0, 10.0, 0.0, 10.0], 24)  # every hour mean 5
    st = smoothing_stats(pd.Series(vals, index=idx))
    assert st["within_hour_share_pct"] == pytest.approx(100.0)
    assert st["daily_range_hourly_mean"] == pytest.approx(0.0)
    assert st["spread_1mwh_qh_mean"] == pytest.approx(10.0)


def test_smoothing_stats_skips_incomplete_and_handles_dst_day():
    # 2026-10-25 has 25 h = 100 quarter-hours; 2026-10-26 incomplete -> dropped
    idx = pd.date_range("2026-10-25", periods=100 + 10, freq="15min", tz=TZ)
    st = smoothing_stats(pd.Series(np.arange(110.0), index=idx))
    assert st["n_days"] == 1 and st["n_quarter_hours"] == 100


@pytest.mark.skipif(os.environ.get("EPM_SKIP_LIVE") == "1", reason="EPM_SKIP_LIVE=1")
def test_live_smard_short_window():
    p = fetch_series("da_price_eur_mwh", "2026-10-01", "2026-10-02", resolution="quarterhour")
    assert len(p) == 192
    load = fetch_series("load_mw", "2026-10-01", "2026-10-01", resolution="hour")
    assert len(load) == 24 and 25_000 < load.mean() < 90_000
