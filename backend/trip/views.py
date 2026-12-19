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


def _gather_forecasts(routes_checkpoints):
    """Fetch (and cache) forecasts for every distinct checkpoint location,
    in parallel, so N routes do not make Nx redundant API calls."""
    points = {}
    for cps in routes_checkpoints:
        for cp in cps:
            key = (round(cp["latitude"], 2), round(cp["longitude"], 2))
            points.setdefault(key, (cp["latitude"], cp["longitude"]))

    results = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {
            key: pool.submit(openmeteo.get_forecast, lat, lon)
            for key, (lat, lon) in points.items()
        }
        for key, future in futures.items():
            results[key] = future.result()
    return results


def _heatmap_grid(checkpoints, forecasts, load_lbs):
    """Build a [hour][checkpoint] grid of risk levels for the 0–48h slider."""
    hours = []
    grid = []
    for h in range(openmeteo.HEATMAP_HOURS):
        row = []
        for cp in checkpoints:
            key = (round(cp["latitude"], 2), round(cp["longitude"], 2))
            series = forecasts[key]
            entry = series[h] if h < len(series) else {"wind_mph": 0.0,
                                                       "rain_in": 0.0,
                                                       "snow_in": 0.0}
            row.append(risk_level(entry["wind_mph"], load_lbs,
                                  entry["rain_in"], entry["snow_in"]))
        grid.append(row)
    # Use the first checkpoint's series for the shared hour axis.
    first_key = (round(checkpoints[0]["latitude"], 2),
                 round(checkpoints[0]["longitude"], 2))
    hours = [e["time"] for e in forecasts[first_key][:openmeteo.HEATMAP_HOURS]]
    return {"hours": hours, "grid": grid}


def _build_route(index, raw_route, departure, load_lbs, forecasts):
    geometry = raw_route["geometry"]
    total_m = raw_route["distance_meters"]
    duration_s = raw_route["duration_seconds"]

    cps = checkpoints.place_checkpoints(geometry, departure, duration_s)

    # Attach weather + ETA risk to each checkpoint.
    for cp in cps:
        key = (round(cp["latitude"], 2), round(cp["longitude"], 2))
        series = forecasts[key]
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
    heatmap = _heatmap_grid(cps, forecasts, load_lbs)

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

    raw_routes = routing.get_routes(origin, destination, want=3)

    # Place checkpoints first so we can batch the weather fetch.
    placed = []
    for raw in raw_routes:
        cps = checkpoints.place_checkpoints(
            raw["geometry"], departure, raw["duration_seconds"])
        placed.append(cps)

    forecasts = _gather_forecasts(placed)

    routes = [
        _build_route(i, raw, departure, load_lbs, forecasts)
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
        "routes": routes,
    })


@api_view(["GET"])
def health(request):
    """Simple liveness check for deployment smoke tests."""
    return Response({"status": "ok"})
