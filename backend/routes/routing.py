"""Routing: geocoding + OSRM route fetching, with a sample fallback.

Uses OSRM's free public server (no API key). If it is unreachable or returns
no usable routes, we fall back to deterministic sample routes so the demo
never shows an empty screen.
"""
import math
import os

import requests

# OSRM public demo server (free, no key). Overridable for tests/self-hosting.
OSRM_URL = os.environ.get(
    "OSRM_URL", "https://router.project-osrm.org/route/v1/driving"
)

# Open-Meteo geocoding (free, no key).
GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"

USER_AGENT = "spotter-ai-assessment/1.0 (demo)"

MILES_PER_METER = 0.000621371
METERS_PER_MILE = 1609.344

# A tiny fallback dictionary so offline geocoding still resolves common cities.
KNOWN_CITIES = {
    "new york": ("New York, NY", -74.0060, 40.7128),
    "nyc": ("New York, NY", -74.0060, 40.7128),
    "los angeles": ("Los Angeles, CA", -118.2437, 34.0522),
    "la": ("Los Angeles, CA", -118.2437, 34.0522),
    "chicago": ("Chicago, IL", -87.6298, 41.8781),
    "houston": ("Houston, TX", -95.3698, 29.7604),
    "denver": ("Denver, CO", -104.9903, 39.7392),
    "salt lake city": ("Salt Lake City, UT", -111.8910, 40.7608),
    "dallas": ("Dallas, TX", -96.7970, 32.7767),
    "seattle": ("Seattle, WA", -122.3321, 47.6062),
    "san francisco": ("San Francisco, CA", -122.4194, 37.7749),
    "sf": ("San Francisco, CA", -122.4194, 37.7749),
    "phoenix": ("Phoenix, AZ", -112.0740, 33.4484),
    "miami": ("Miami, FL", -80.1918, 25.7617),
    "atlanta": ("Atlanta, GA", -84.3880, 33.7490),
    "boston": ("Boston, MA", -71.0589, 42.3601),
}


def geocode(place):
    """Resolve a place name to {'name', 'latitude', 'longitude'}.

    Uses Open-Meteo geocoding, then falls back to a small city dictionary,
    so the demo still works offline. "City, State" is normalised to the city
    name when matching the dictionary.
    """
    place = (place or "").strip()
    candidates = [place.lower(), place.lower().split(",")[0].strip()]
    for key in candidates:
        if key in KNOWN_CITIES:
            name, lon, lat = KNOWN_CITIES[key]
            return {"name": name, "latitude": lat, "longitude": lon}

    try:
        params = {"name": place, "count": 1, "language": "en", "format": "json"}
        resp = requests.get(
            GEOCODE_URL, params=params, timeout=10,
            headers={"User-Agent": USER_AGENT},
        )
        resp.raise_for_status()
        results = resp.json().get("results") or []
        if results:
            r = results[0]
            return {
                "name": r.get("name", place),
                "latitude": r["latitude"],
                "longitude": r["longitude"],
            }
    except Exception:
        pass

    raise ValueError(
        f"Couldn't find a location for '{place}'. "
        "Please check the spelling or try a nearby city."
    )


def _request_routes(origin, destination):
    """Call OSRM and return its route list (raw)."""
    coords = (
        f"{origin['longitude']},{origin['latitude']};"
        f"{destination['longitude']},{destination['latitude']}"
    )
    params = {
        "alternatives": "3",
        "overview": "simplified",
        "geometries": "geojson",
        "steps": "false",
    }
    resp = requests.get(f"{OSRM_URL}/{coords}", params=params, timeout=20)
    resp.raise_for_status()
    data = resp.json()
    if data.get("code") != "Ok":
        raise ValueError(f"OSRM error: {data.get('code')}")
    return data.get("routes") or []


def _request_route_via(origin, destination, via):
    """Call OSRM through an intermediate waypoint (returns one route)."""
    coords = (
        f"{origin['longitude']},{origin['latitude']};"
        f"{via['longitude']},{via['latitude']};"
        f"{destination['longitude']},{destination['latitude']}"
    )
    params = {
        "overview": "simplified",
        "geometries": "geojson",
        "steps": "false",
    }
    resp = requests.get(f"{OSRM_URL}/{coords}", params=params, timeout=20)
    resp.raise_for_status()
    data = resp.json()
    if data.get("code") != "Ok" or not data.get("routes"):
        return None
    return data["routes"][0]


def _to_route_dict(raw):
    return {
        "geometry": raw["geometry"]["coordinates"],
        "distance_meters": raw["distance"],
        "duration_seconds": raw["duration"],
    }


def _waypoints(origin, destination, count):
    """Generate `count` detour waypoints, offset left/right of the direct line."""
    ox, oy = origin["longitude"], origin["latitude"]
    dx, dy = destination["longitude"], destination["latitude"]
    vx, vy = dx - ox, dy - oy
    length = math.hypot(vx, vy) or 1.0
    px, py = -vy / length, vx / length  # unit perpendicular vector

    # Offset magnitude scales with distance but has a floor so short routes
    # still detour visibly.
    offset = max(0.4, length * 0.08)
    signs = [1.0, -1.0, 1.5, -1.5]
    midx, midy = (ox + dx) / 2, (oy + dy) / 2

    waypoints = []
    for i in range(count):
        sign = signs[i % len(signs)]
        lon = midx + px * offset * sign
        lat = midy + py * offset * sign
        waypoints.append({"longitude": lon, "latitude": lat})
    return waypoints


def get_routes(origin, destination, want=3):
    """Return (routes, used_sample) — up to `want` route dicts, plus a flag
    indicating whether sample (fallback) routes were used.

    OSRM's public server often returns only one route for long distances, so
    we (1) ask for alternatives, then (2) fill any remaining slots by routing
    through offset waypoints, and finally (3) fall back to sample routes.
    """
    routes = []
    used_sample = False

    # 1. Ask for alternatives (may return 1–3 routes).
    try:
        routes = [_to_route_dict(r)
                  for r in _request_routes(origin, destination)[:want]]
    except Exception:
        routes = []

    # 2. Fill remaining slots via offset waypoints.
    if len(routes) < want:
        try:
            for via in _waypoints(origin, destination, want - len(routes)):
                raw = _request_route_via(origin, destination, via)
                if raw:
                    candidate = _to_route_dict(raw)
                    if not _is_duplicate(routes, candidate):
                        routes.append(candidate)
                if len(routes) >= want:
                    break
        except Exception:
            pass

    # 3. Last resort: sample routes so the demo is never empty.
    if len(routes) < want:
        used_sample = True
        routes.extend(sample_routes(origin, destination, want - len(routes)))

    return routes[:want], used_sample


def _is_duplicate(existing, candidate, tol_m=200):
    """True if `candidate` is essentially the same route as one we already have."""
    for r in existing:
        if abs(r["distance_meters"] - candidate["distance_meters"]) < tol_m:
            return True
    return False


# --- Sample (offline) routes ------------------------------------------------

def sample_routes(origin, destination, want=3):
    """Deterministic straight-ish routes with a perpendicular bend."""
    o = (origin["longitude"], origin["latitude"])
    d = (destination["longitude"], destination["latitude"])
    routes = []
    offsets = [0.0, 0.07, -0.07]
    for i in range(want):
        geometry = _sample_polyline(o, d, offsets[i % len(offsets)])
        dist_m = polyline_length_meters(geometry)
        # Assume ~60 mph average speed for the sample fallback.
        duration_s = dist_m / (60 * 0.44704)  # 60 mph in m/s
        routes.append({
            "geometry": geometry,
            "distance_meters": dist_m,
            "duration_seconds": duration_s,
        })
    return routes


def _sample_polyline(o, d, offset_fraction, n=32):
    """A straight line with a perpendicular sinusoidal bend in the middle."""
    ox, oy = o
    dx, dy = d
    vx, vy = dx - ox, dy - oy
    length = math.hypot(vx, vy) or 1.0
    px, py = -vy / length, vx / length  # unit perpendicular vector
    pts = []
    for i in range(n + 1):
        t = i / n
        lon = ox + vx * t
        lat = oy + vy * t
        bend = math.sin(math.pi * t) * offset_fraction
        lon += px * bend
        lat += py * bend
        pts.append([lon, lat])
    return pts


# --- Geometry helpers -------------------------------------------------------

def haversine_meters(lon1, lat1, lon2, lat2):
    """Great-circle distance between two lon/lat points, in meters."""
    radius = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (math.sin(dlat / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(dlon / 2) ** 2)
    return 2 * radius * math.asin(math.sqrt(a))


def polyline_length_meters(coords):
    """Total length of a [[lon, lat], ...] polyline, in meters."""
    total = 0.0
    for a, b in zip(coords, coords[1:]):
        total += haversine_meters(a[0], a[1], b[0], b[1])
    return total
