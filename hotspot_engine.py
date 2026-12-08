"""
Hotspot engine: cleaning, density clustering, recency weighting,
time-window scoring and patrol-unit allocation.
"""
import numpy as np
import pandas as pd
from sklearn.cluster import DBSCAN

EARTH_RADIUS_M = 6_371_000
INDIA_LAT = (6.5, 37.6)
INDIA_LON = (68.1, 97.4)

COLUMN_HINTS = {
    "lat": ["latitude", "lat", "y"],
    "lon": ["longitude", "lon", "lng", "long", "x"],
    "time": ["timestamp", "datetime", "date_time", "date", "time", "occurred_on", "incident_date"],
    "type": ["crime_type", "crime", "offence", "offense", "type", "category", "incident_type"],
    "area": ["area", "police_station", "station", "ps", "locality", "location", "beat"],
    "state": ["state", "state_name", "state_ut"],
    "district": ["district", "district_name"],
}

HIGH_SEVERITY = ("murder", "homicide", "rape", "kidnap", "robbery", "dacoity", "assault", "arson")
MEDIUM_SEVERITY = ("theft", "burglary", "cheating", "hurt", "molest", "fraud", "snatch")


def severity_for(crime: str) -> float:
    c = str(crime).lower()
    if any(k in c for k in HIGH_SEVERITY):
        return 3.0
    if any(k in c for k in MEDIUM_SEVERITY):
        return 2.0
    return 1.0


def detect_columns(raw: pd.DataFrame) -> dict:
    """Map logical field names to the uploaded column names where a hint matches."""
    normalised = {c: str(c).strip().lower().replace(" ", "_") for c in raw.columns}
    found = {}
    for key, hints in COLUMN_HINTS.items():
        for hint in hints:
            match = next((orig for orig, norm in normalised.items() if norm == hint), None)
            if match is not None:
                found[key] = match
                break
    return found


def haversine_m(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = (np.radians(np.asarray(x, dtype=float)) for x in (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_M * np.arcsin(np.sqrt(a))


def clean_incidents(raw: pd.DataFrame, mapping: dict):
    quality = {
        "rows_in": len(raw),
        "rows_kept": 0,
        "missing_or_invalid_coords": 0,
        "outside_study_area": 0,
        "bad_timestamp": 0,
        "duplicates_removed": 0,
    }

    out = pd.DataFrame(index=raw.index)
    out["lat"] = pd.to_numeric(raw[mapping["lat"]], errors="coerce")
    out["lon"] = pd.to_numeric(raw[mapping["lon"]], errors="coerce")
    out["ts"] = pd.to_datetime(raw[mapping["time"]], errors="coerce", dayfirst=True)

    if "type" in mapping:
        out["crime_type"] = raw[mapping["type"]].astype(str).str.strip().str.lower()
    else:
        out["crime_type"] = "unspecified"

    if "area" in mapping:
        out["area"] = raw[mapping["area"]].astype(str).str.strip()
    else:
        out["area"] = "Unknown area"

    for col in ("state", "district"):
        if col in mapping:
            out[col] = raw[mapping[col]].astype(str).str.strip()
        else:
            out[col] = "Unknown"
        out[col] = out[col].replace({"nan": "Unknown", "None": "Unknown", "": "Unknown"})

    out["area"] = out["area"].replace({"nan": "Unknown area", "None": "Unknown area", "": "Unknown area"})
    out["crime_type"] = out["crime_type"].replace({"nan": "unspecified", "none": "unspecified", "": "unspecified"})

    # Coordinates: missing, non-numeric, or the (0, 0) placeholder
    missing = out.lat.isna() | out.lon.isna() | ((out.lat == 0) & (out.lon == 0))
    quality["missing_or_invalid_coords"] = int(missing.sum())
    out = out[~missing]

    # Study area: points outside India are dropped
    inside = out.lat.between(*INDIA_LAT) & out.lon.between(*INDIA_LON)
    quality["outside_study_area"] = int((~inside).sum())
    out = out[inside]

    # Timestamps
    bad_ts = out.ts.isna()
    quality["bad_timestamp"] = int(bad_ts.sum())
    out = out[~bad_ts]

    # Duplicates
    before = len(out)
    out = out.drop_duplicates(subset=["lat", "lon", "ts", "crime_type"])
    quality["duplicates_removed"] = before - len(out)

    out = out.reset_index(drop=True)
    out["severity"] = out.crime_type.map(severity_for).astype(float)
    out["weight"] = out["severity"]
    out["weekday"] = out.ts.dt.day_name()
    out["hour"] = out.ts.dt.hour
    out["month"] = out.ts.dt.to_period("M").astype(str)

    quality["rows_kept"] = len(out)
    return out, quality


def _best_block(counts: np.ndarray) -> str:
    """Return the best 3-hour block as a label, e.g. '18:00-21:00'."""
    best_start, best_sum = 0, -1
    for start in range(0, 22):
        s = int(counts[start:start + 3].sum())
        if s > best_sum:
            best_start, best_sum = start, s
    return f"{best_start:02d}:00-{best_start + 3:02d}:00"


def detect_hotspots(view: pd.DataFrame, min_cluster: int, min_samples: int, half_life_days: int, eps_m: float = 800):
    labeled = view.copy()

    # Recency is measured from the latest record in the dataset, not from today
    reference = labeled.ts.max()
    age_days = (reference - labeled.ts).dt.total_seconds() / 86400
    labeled["age_days"] = age_days
    labeled["weight"] = labeled["severity"] * 0.5 ** (age_days / half_life_days)

    coords = np.radians(labeled[["lat", "lon"]].to_numpy())
    db = DBSCAN(
        eps=eps_m / EARTH_RADIUS_M,
        min_samples=int(min_samples),
        metric="haversine",
        algorithm="ball_tree",
    ).fit(coords)
    labeled["cluster"] = db.labels_

    # Clusters smaller than the minimum hotspot size are treated as noise
    sizes = labeled.loc[labeled.cluster >= 0, "cluster"].value_counts()
    too_small = sizes[sizes < min_cluster].index
    labeled.loc[labeled.cluster.isin(too_small), "cluster"] = -1

    rows = []
    for cid, g in labeled[labeled.cluster >= 0].groupby("cluster"):
        w = g.weight.to_numpy()
        lat0 = float(np.average(g.lat, weights=w))
        lon0 = float(np.average(g.lon, weights=w))
        dists = haversine_m(lat0, lon0, g.lat, g.lon)
        radius = max(250.0, float(np.percentile(dists, 90)))
        hour_counts = np.bincount(g.hour.to_numpy(), minlength=24)
        rows.append({
            "cluster": int(cid),
            "lat": lat0,
            "lon": lon0,
            "radius_m": round(radius),
            "incidents": int(len(g)),
            "recent_count": int((g.age_days <= 365).sum()),
            "weight_sum": float(w.sum()),
            "top_area": g.area.mode().iloc[0],
            "top_crime": g.crime_type.mode().iloc[0],
            "peak_window": _best_block(hour_counts),
        })

    hs = pd.DataFrame(rows)
    if hs.empty:
        return hs, labeled

    hs = hs.sort_values("weight_sum", ascending=False).reset_index(drop=True)
    hs["risk_score"] = 100 * hs.weight_sum / hs.weight_sum.max()
    hs["hotspot_id"] = [f"HS-{i + 1:02d}" for i in range(len(hs))]
    return hs, labeled


def apply_time_window(labeled: pd.DataFrame, hs: pd.DataFrame, start_h: int, end_h: int) -> pd.DataFrame:
    hs = hs.copy()
    in_window = labeled[(labeled.hour >= start_h) & (labeled.hour <= end_h)]

    win_inc, win_weight, peaks = [], [], []
    for r in hs.itertuples():
        g = in_window[in_window.cluster == r.cluster]
        win_inc.append(int(len(g)))
        win_weight.append(float(g.weight.sum()))

        counts = np.zeros(24, dtype=int)
        if len(g):
            counts = np.bincount(g.hour.to_numpy(), minlength=24)
            counts[:start_h] = 0
            counts[end_h + 1:] = 0
            peaks.append(_best_block(counts))
        else:
            peaks.append(f"{start_h:02d}:00-{end_h + 1:02d}:00")

    hs["window_incidents"] = win_inc
    hs["peak_window"] = peaks

    max_w = max(win_weight) if win_weight else 0
    hs["window_score"] = [100 * w / max_w if max_w > 0 else 0.0 for w in win_weight]
    return hs


def allocate_units(hs: pd.DataFrame, units: int, score_col: str) -> pd.DataFrame:
    hs = hs.copy()
    hs["units"] = 0
    if units <= 0 or hs.empty:
        return hs

    scores = hs[score_col].clip(lower=0).astype(float)
    total = scores.sum()
    if total <= 0:
        return hs

    quota = scores / total * units
    base = np.floor(quota).astype(int)
    remainder = int(units - base.sum())
    if remainder > 0:
        extra = (quota - base).sort_values(ascending=False).index[:remainder]
        base.loc[extra] += 1

    hs["units"] = base.values
    return hs