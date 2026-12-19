"""Route recommendation ranking.

The requirement specifies this exact order of tiebreakers:

  1. Fewest "Severe" miles  (we count Severe *and* No Travel as Severe miles)
  2. Fewest "High" miles
  3. Lowest average risk
  4. Shortest travel time
"""
from risk.engine import HIGH, NO_TRAVEL, SEVERE, SEVERITY

from .routing import MILES_PER_METER


def risk_summary(segments):
    """Count miles per risk level across a route's segments.

    `segments` is a list of dicts with 'distance_meters' and 'risk'.
    Returns {'Low': miles, 'Moderate': miles, ...} plus total miles.
    """
    summary = {"Low": 0.0, "Moderate": 0.0, "High": 0.0,
               "Severe": 0.0, "No Travel": 0.0, "total": 0.0}
    for seg in segments:
        miles = seg["distance_meters"] * MILES_PER_METER
        summary[seg["risk"]] += miles
        summary["total"] += miles
    return summary


def route_metrics(segments, duration_seconds):
    """Compute the ranking metrics for one route from its segments."""
    summary = risk_summary(segments)

    severe_miles = summary["Severe"] + summary["No Travel"]
    high_miles = summary["High"]

    # Average risk is distance-weighted: sum(miles * severity) / total miles.
    total = summary["total"] or 1.0
    weighted = 0.0
    for seg in segments:
        miles = seg["distance_meters"] * MILES_PER_METER
        weighted += miles * SEVERITY[seg["risk"]]
    avg_risk = weighted / total

    return {
        "severe_miles": severe_miles,
        "high_miles": high_miles,
        "avg_risk": avg_risk,
        "duration_seconds": duration_seconds,
        "risk_summary": summary,
    }


def rank_routes(routes):
    """Return the route indices ordered best-first.

    `routes` is a list of metric dicts (from route_metrics).
    """
    def sort_key(i):
        m = routes[i]
        return (m["severe_miles"], m["high_miles"],
                m["avg_risk"], m["duration_seconds"])

    return sorted(range(len(routes)), key=sort_key)
