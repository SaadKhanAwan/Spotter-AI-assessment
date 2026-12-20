"""Open-Meteo forecast client with in-memory caching and a sample fallback.

Open-Meteo is free and needs no API key. We request wind speed in mph
directly (wind_speed_unit=mph) and convert rain (mm) and snowfall (cm) to
inches per hour so the risk engine's thresholds line up.

We fetch the maximum forecast window (16 days) in one call so a single
series covers BOTH the 0–48h heatmap AND each checkpoint's ETA (which can be
several days out). If the API is unreachable, we return deterministic sample
data so the demo never shows an empty screen.
"""
import hashlib
import time as _time
from datetime import datetime, timedelta, timezone

import requests

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

FORECAST_DAYS = 16          # max window Open-Meteo offers for free
HEATMAP_HOURS = 49          # 0–48 hour slider (inclusive) -> 49 columns

MM_TO_IN = 1 / 25.4   # rain is reported in millimetres
CM_TO_IN = 1 / 2.54   # snowfall is reported in centimetres

# In-memory cache: key -> (fetched_at_epoch, list of hourly dicts).
_CACHE = {}
_CACHE_TTL_SECONDS = 300  # 5 minutes


def get_forecast(latitude, longitude, forecast_days=FORECAST_DAYS):
    """Return (series, is_sample) for the forecast at (lat, lon).

    `forecast_days` (1–16) controls how far out the forecast reaches; the
    caller passes only what the trip actually needs so responses stay small
    and fast. Each entry: {'time': 'YYYY-MM-DDTHH:MM' (UTC), 'wind_mph':
    float, 'rain_in': float, 'snow_in': float}. `is_sample` is True when the
    deterministic sample fallback was used (API unreachable).
    """
    forecast_days = max(1, min(int(forecast_days), FORECAST_DAYS))
    key = (round(latitude, 2), round(longitude, 2), forecast_days)
    now = _time.time()
    cached = _CACHE.get(key)
    if cached and now - cached[0] < _CACHE_TTL_SECONDS:
        return cached[1], cached[2]

    try:
        data = _fetch(latitude, longitude, forecast_days)
        _CACHE[key] = (now, data, False)
        return data, False
    except Exception:
        sample = sample_forecast(latitude, longitude)
        _CACHE[key] = (now, sample, True)
        return sample, True


def _fetch(latitude, longitude, forecast_days):
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "hourly": "windspeed_10m,rain,snowfall",
        "wind_speed_unit": "mph",
        "timezone": "UTC",
        "forecast_days": forecast_days,
    }
    resp = requests.get(FORECAST_URL, params=params, timeout=15)
    resp.raise_for_status()
    hourly = resp.json().get("hourly", {})

    times = hourly.get("time", [])
    wind = hourly.get("windspeed_10m", [])
    rain = hourly.get("rain", [])
    snow = hourly.get("snowfall", [])

    out = []
    for i, t in enumerate(times):
        out.append({
            "time": t,
            "wind_mph": float(wind[i]) if i < len(wind) else 0.0,
            "rain_in": (float(rain[i]) if i < len(rain) else 0.0) * MM_TO_IN,
            "snow_in": (float(snow[i]) if i < len(snow) else 0.0) * CM_TO_IN,
        })
    return out


def weather_at(forecast, when):
    """Return the forecast entry at or just after `when` (aware UTC datetime).

    ISO timestamps of equal length sort lexicographically, so we can compare
    them as strings. Returns the first future hour, or the last available hour
    if `when` is beyond the forecast window.
    """
    if not forecast:
        return {"wind_mph": 0.0, "rain_in": 0.0, "snow_in": 0.0}
    target = when.strftime("%Y-%m-%dT%H")
    last = forecast[-1]
    for entry in forecast:
        if entry["time"][:13] >= target:
            return entry
        last = entry
    return last


# --- Deterministic sample data ---------------------------------------------

def _rand(seed):
    """Deterministic pseudo-random float in [0, 1) from an integer seed."""
    digest = hashlib.md5(str(seed).encode("utf-8")).hexdigest()
    return int(digest[:8], 16) / 0xFFFFFFFF


def sample_forecast(latitude, longitude):
    """Deterministic synthetic forecast so the demo works offline.

    Values vary by location and hour, producing a realistic mix of Low /
    Moderate / High / Severe / No Travel so every map color is represented.
    """
    base = int(hashlib.md5(
        f"{round(latitude, 1)},{round(longitude, 1)}".encode("utf-8")
    ).hexdigest()[:8], 16)

    start = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    out = []
    for h in range(FORECAST_DAYS * 24):
        t = start + timedelta(hours=h)
        seed = base + h * 7

        wind = 6.0 + 55.0 * _rand(seed)          # 6–61 mph
        if _rand(seed + 3) < 0.20:               # some calm stretches
            wind = max(0.0, wind - 40.0)

        rain = max(0.0, _rand(seed + 5) - 0.55) * 0.9   # patchy, up to ~0.4 in/hr
        snow = max(0.0, _rand(seed + 9) - 0.72) * 0.8   # patchy, up to ~0.2 in/hr

        out.append({
            "time": t.strftime("%Y-%m-%dT%H:%M"),
            "wind_mph": round(wind, 1),
            "rain_in": round(rain, 3),
            "snow_in": round(snow, 3),
        })
    return out
