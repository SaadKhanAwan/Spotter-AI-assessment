"""The main API endpoint: orchestrates routing, checkpoints, weather, risk
and recommendation, returning one JSON document the frontend renders."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from risk.engine import SEVERITY, risk_level
from routes import checkpoints, recommend, routing
from weather import openmeteo

MILES_PER_METER = routing.MILES_PER_METER

# Cap on weather API calls per route. Checkpoints are grouped to their nearest
# "anchor" location, so a long route with many checkpoints does not trigger a
# weather request for every single one.
MAX_WEATHER_POINTS_PER_ROUTE = 12
FORECAST_WORKERS = 12


def _weather_anchor_indices(num_checkpoints):
    """Indices of checkpoints to actually fetch weather for (evenly spaced)."""
    if num_checkpoints <= MAX_WEATHER_POINTS_PER_ROUTE:
        return list(range(num_checkpoints))
    step = (num_checkpoints - 1) / (MAX_WEATHER_POINTS_PER_ROUTE - 1)
    indices = {0, num_checkpoints - 1}
    for i in range(1, MAX_WEATHER_POINTS_PER_ROUTE - 1):
        indices.add(round(i * step))
    return sorted(indices)


def _nearest_anchor(anchors, index):
    """The closest anchor index to a checkpoint (checkpoints are evenly
    spaced by distance, so nearest by index ~ nearest by distance)."""
    return min(anchors, key=lambda a: abs(a - index))


def _forecast_days(departure, max_duration_seconds):
    """Days of forecast needed to cover the trip (now → departure → arrival)
    and the 0–48h heatmap slider."""
    now = datetime.now(timezone.utc)
    trip_hours = ((departure - now).total_seconds()
                  + max_duration_seconds) / 3600
    horizon_hours = max(openmeteo.HEATMAP_HOURS, trip_hours)
    days = int(horizon_hours // 24) + 2
    return max(2, min(days, openmeteo.FORECAST_DAYS))


def _parse_departure(value):
    """Parse an ISO-8601 departure string into an aware UTC datetime."""
    if isinstance(value, datetime):
        text = value.isoformat()
    else:
        text = str(value or "")
    if not text:
        raise ValueError("departure is required")
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError("departure must be a valid ISO-8601 datetime")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _gather_forecasts(points, forecast_days):
    """Fetch (and cache) forecasts for distinct locations in parallel.

    `points` maps a coord key -> (latitude, longitude).
    Returns (forecasts, any_sample) where `any_sample` is True if any location
    fell back to sample data.
    """
    results = {}
    any_sample = False
    with ThreadPoolExecutor(max_workers=FORECAST_WORKERS) as pool:
        futures = {
            key: pool.submit(openmeteo.get_forecast, lat, lon, forecast_days)
            for key, (lat, lon) in points.items()
        }
        for key, future in futures.items():
            data, is_sample = future.result()
            results[key] = data
            any_sample = any_sample or is_sample
    return results, any_sample


def _heatmap_grid(anchor_keys, forecasts, load_lbs):
    """Build a [hour][checkpoint] grid of risk levels for the 0–48h slider."""
    grid = []
    for h in range(openmeteo.HEATMAP_HOURS):
        row = []
        for key in anchor_keys:
            series = forecasts[key]
            entry = series[h] if h < len(series) else {"wind_mph": 0.0,
                                                       "rain_in": 0.0,
                                                       "snow_in": 0.0}
            row.append(risk_level(entry["wind_mph"], load_lbs,
                                  entry["rain_in"], entry["snow_in"]))
        grid.append(row)
    hours = [e["time"]
             for e in forecasts[anchor_keys[0]][:openmeteo.HEATMAP_HOURS]]
    return {"hours": hours, "grid": grid}


def _build_route(index, raw_route, load_lbs, forecasts, anchor_keys, cps):
    geometry = raw_route["geometry"]
    total_m = raw_route["distance_meters"]
    duration_s = raw_route["duration_seconds"]

    # Attach weather + ETA risk to each checkpoint (weather comes from the
    # checkpoint's nearest sampled anchor location).
    for i, cp in enumerate(cps):
        series = forecasts[anchor_keys[i]]
        wx = openmeteo.weather_at(series, cp["eta_utc"])
        cp["wind_mph"] = wx["wind_mph"]
        cp["rain_in"] = wx["rain_in"]
        cp["snow_in"] = wx["snow_in"]
        cp["risk"] = risk_level(cp["wind_mph"], load_lbs,
                                cp["rain_in"], cp["snow_in"])

    segments = checkpoints.build_segments(geometry, cps)
    for seg in segments:
        a, b = cps[seg["start_index"]], cps[seg["end_index"]]
        seg["risk"] = max((a["risk"], b["risk"]), key=lambda r: SEVERITY[r])

    metrics = recommend.route_metrics(segments, duration_s)
    heatmap = _heatmap_grid(anchor_keys, forecasts, load_lbs)

    return {
        "id": index,
        "distance_miles": round(total_m * MILES_PER_METER, 1),
        "duration_seconds": round(duration_s, 1),
        "geometry": geometry,
        "checkpoints": [
            {
                "index": cp["index"],
                "latitude": round(cp["latitude"], 5),
                "longitude": round(cp["longitude"], 5),
                "distance_miles": round(cp["distance_meters"] * MILES_PER_METER, 1),
                "eta": cp["eta_utc"].strftime("%Y-%m-%dT%H:%M:%SZ"),
                "wind_mph": cp["wind_mph"],
                "rain_in": cp["rain_in"],
                "snow_in": cp["snow_in"],
                "risk": cp["risk"],
            }
            for cp in cps
        ],
        "segments": [
            {
                "start_index": seg["start_index"],
                "end_index": seg["end_index"],
                "miles": round(seg["distance_meters"] * MILES_PER_METER, 1),
                "risk": seg["risk"],
                "geometry": seg["geometry"],
            }
            for seg in segments
        ],
        "heatmap": heatmap,
        "risk_summary": {k: round(v, 1) for k, v in
                         metrics["risk_summary"].items()},
        "severe_miles": round(metrics["severe_miles"], 1),
        "high_miles": round(metrics["high_miles"], 1),
        "avg_risk": round(metrics["avg_risk"], 2),
    }


def _recommendation_reason(routes, best_index):
    """Human-readable explanation of why `best_index` was recommended."""
    best = routes[best_index]
    others = [r for i, r in enumerate(routes) if i != best_index]
    parts = [f"Route {best_index + 1} wins because it has the "
             f"fewest severe miles ({best['severe_miles']:.0f} mi)"]
    if others:
        worst_severe = max(o["severe_miles"] for o in others)
        if worst_severe > best["severe_miles"]:
            parts.append(f"(vs {worst_severe:.0f} mi on the worst alternative)")
        parts.append(f"and {best['high_miles']:.0f} high-risk miles.")
    parts.append(f"Its average risk is {best['avg_risk']:.2f} and travel time "
                 f"is {best['duration_seconds'] / 3600:.1f} h.")
    return " ".join(parts)


@api_view(["POST"])
def trip(request):
    """POST /api/trip/ — compute and rank weather-aware routes."""
    payload = request.data or {}
    origin_name = payload.get("origin")
    dest_name = payload.get("destination")
    try:
        load_lbs = float(payload.get("load_weight_lbs", 0))
    except (TypeError, ValueError):
        load_lbs = 0.0

    if not origin_name or not dest_name:
        return Response(
            {"error": "origin and destination are required"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        departure = _parse_departure(payload.get("departure"))
    except ValueError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    try:
        origin = routing.geocode(origin_name)
        destination = routing.geocode(dest_name)
    except ValueError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    # Reject same (or nearly same) origin and destination.
    if (routing.haversine_meters(
            origin["longitude"], origin["latitude"],
            destination["longitude"], destination["latitude"]) < 1000):
        return Response(
            {"error": "Origin and destination are the same location"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    raw_routes, routes_used_sample = routing.get_routes(origin, destination, want=3)

    # Place checkpoints, then choose a coarser set of "anchor" locations to
    # fetch weather for (one API call per anchor, not per checkpoint).
    placed = []
    anchor_keys_per_route = []
    anchor_points = {}
    for raw in raw_routes:
        cps = checkpoints.place_checkpoints(
            raw["geometry"], departure, raw["duration_seconds"],
            raw["distance_meters"])
        placed.append(cps)

        anchors = _weather_anchor_indices(len(cps))
        keys = []
        for i, cp in enumerate(cps):
            anchor = cps[_nearest_anchor(anchors, i)]
            key = (round(anchor["latitude"], 2), round(anchor["longitude"], 2))
            keys.append(key)
            anchor_points.setdefault(
                key, (anchor["latitude"], anchor["longitude"]))
        anchor_keys_per_route.append(keys)

    max_duration = max((r["duration_seconds"] for r in raw_routes), default=0)
    forecast_days = _forecast_days(departure, max_duration)
    forecasts, weather_used_sample = _gather_forecasts(anchor_points, forecast_days)

    routes = [
        _build_route(i, raw, load_lbs, forecasts,
                     anchor_keys_per_route[i], placed[i])
        for i, raw in enumerate(raw_routes)
    ]

    ranking = recommend.rank_routes(
        [{"severe_miles": r["severe_miles"],
          "high_miles": r["high_miles"],
          "avg_risk": r["avg_risk"],
          "duration_seconds": r["duration_seconds"]} for r in routes]
    )
    best_index = ranking[0]

    for rank_position, route_index in enumerate(ranking):
        routes[route_index]["rank"] = rank_position + 1
        routes[route_index]["recommended"] = route_index == best_index

    routes[best_index]["recommendation_reason"] = _recommendation_reason(
        routes, best_index)

    return Response({
        "origin": origin,
        "destination": destination,
        "departure_utc": departure.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "load_weight_lbs": load_lbs,
        "recommended_route_index": best_index,
        "recommendation_reason": routes[best_index]["recommendation_reason"],
        "used_sample_data": routes_used_sample or weather_used_sample,
        "routes": routes,
    })


@api_view(["GET"])
def health(request):
    """Simple liveness check for deployment smoke tests."""
    return Response({"status": "ok"})
