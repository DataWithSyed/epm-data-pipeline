"""SMARD.de chart-data client (Bundesnetzagentur | SMARD.de, CC BY 4.0).

SMARD republishes ENTSO-E Transparency data for Germany (Reg. (EU) 543/2013)
and is the primary source that Energy-Charts cites for the DE-LU day-ahead
price. It is used here as an *independent second source* to reconcile the
Energy-Charts panel (see ``epmdata.reconcile``).

Endpoint pattern (public, key-free, undocumented but stable since 2018):

    https://www.smard.de/app/chart_data/{filter}/{region}/index_{res}.json
    https://www.smard.de/app/chart_data/{filter}/{region}/{filter}_{region}_{res}_{ts}.json

Each chunk covers one week starting Monday 00:00 Europe/Berlin; ``ts`` is that
instant in ms since the Unix epoch. Values are EUR/MWh for prices and **MWh per
interval** for generation/consumption (so quarter-hour energy x 4 = mean MW;
hourly energy = mean MW). Raw chunks stay in ``data/raw/`` (git-ignored).

Licence note: SMARD market data are CC BY 4.0 ("Bundesnetzagentur | SMARD.de").
SMARD states that the licensing of wholesale prices is under review in the
BNetzA HEDWIG proceeding, so this repo ships only derived reconciliation
statistics, never re-published SMARD price series.
"""
from __future__ import annotations

import json
import time

import pandas as pd

from epmdata.cache import get
from epmdata.paths import RAW

SMARD_BASE = "https://www.smard.de/app/chart_data"
TZ = "Europe/Berlin"
LICENCE = "CC BY 4.0 - Bundesnetzagentur | SMARD.de"

# filter id, region, unit kind ("price" = EUR/MWh, "energy" = MWh per interval)
SERIES: dict[str, tuple[int, str, str]] = {
    "da_price_eur_mwh": (4169, "DE-LU", "price"),
    "load_mw": (410, "DE", "energy"),            # Stromverbrauch: Netzlast
    "residual_load_mw": (4359, "DE", "energy"),  # Stromverbrauch: Residuallast
    "solar_mw": (4068, "DE", "energy"),          # Erzeugung: Photovoltaik
    "wind_onshore_mw": (4067, "DE", "energy"),   # Erzeugung: Wind Onshore
    "wind_offshore_mw": (1225, "DE", "energy"),  # Erzeugung: Wind Offshore
}
RESOLUTIONS = {"quarterhour": pd.Timedelta(minutes=15), "hour": pd.Timedelta(hours=1)}


def chunk_starts(index_ts_ms: list[int], start: str, end: str) -> list[int]:
    """Weekly chunk timestamps (ms) whose week overlaps [start, end] (Berlin dates, inclusive)."""
    s = pd.Timestamp(start, tz=TZ)
    e = pd.Timestamp(end, tz=TZ) + pd.Timedelta(days=1)
    week = pd.Timedelta(days=7, hours=1)  # +1 h tolerates the DST-autumn week
    out = []
    for t in sorted(index_ts_ms):
        a = pd.Timestamp(t, unit="ms", tz="UTC").tz_convert(TZ)
        if a < e and a + week > s:
            out.append(int(t))
    return out


def parse_chunk(payload: dict, *, kind: str, resolution: str) -> pd.Series:
    """Convert one SMARD chunk to a Berlin-indexed float series (MW or EUR/MWh)."""
    rows = payload.get("series") or []
    if not rows:
        return pd.Series(dtype=float)
    idx = pd.to_datetime([r[0] for r in rows], unit="ms", utc=True).tz_convert(TZ)
    vals = pd.Series([r[1] for r in rows], index=idx, dtype="float64")
    if kind == "energy":
        vals = vals * (pd.Timedelta(hours=1) / RESOLUTIONS[resolution])  # MWh/interval -> MW
    return vals.dropna()


def fetch_series(
    name: str,
    start: str,
    end: str,
    *,
    resolution: str = "hour",
    refresh: bool = False,
    pause_s: float = 0.2,
) -> pd.Series:
    """Fetch one SMARD series for Berlin dates [start, end] inclusive."""
    if name not in SERIES:
        raise KeyError(f"unknown SMARD series {name!r}; known: {sorted(SERIES)}")
    if resolution not in RESOLUTIONS:
        raise ValueError(f"resolution must be one of {sorted(RESOLUTIONS)}")
    fid, region, kind = SERIES[name]
    idx_url = f"{SMARD_BASE}/{fid}/{region}/index_{resolution}.json"
    idx_path = get(idx_url, RAW / f"smard_index_{fid}_{region}_{resolution}.json", refresh=True)
    stamps = json.loads(idx_path.read_text(encoding="utf-8"))["timestamps"]
    parts = []
    for ts in chunk_starts(stamps, start, end):
        url = f"{SMARD_BASE}/{fid}/{region}/{fid}_{region}_{resolution}_{ts}.json"
        dest = RAW / f"smard_{fid}_{region}_{resolution}_{ts}.json"
        cached = dest.exists() and not refresh
        path = get(url, dest, refresh=refresh)
        if not cached:
            time.sleep(pause_s)
        parts.append(parse_chunk(json.loads(path.read_text(encoding="utf-8")), kind=kind, resolution=resolution))
    if not parts:
        return pd.Series(dtype=float, name=name)
    out = pd.concat(parts).sort_index()
    out = out[~out.index.duplicated(keep="last")]
    s = pd.Timestamp(start, tz=TZ)
    e = pd.Timestamp(end, tz=TZ) + pd.Timedelta(days=1)
    out = out[(out.index >= s) & (out.index < e)]
    out.name = name
    return out


def fetch_frame(
    start: str,
    end: str,
    *,
    names: list[str] | None = None,
    resolution: str = "hour",
    refresh: bool = False,
) -> pd.DataFrame:
    names = names or list(SERIES)
    return pd.concat([fetch_series(n, start, end, resolution=resolution, refresh=refresh) for n in names], axis=1)
