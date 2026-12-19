"""Place weather checkpoints along a route and compute ETAs and segments."""
from datetime import timedelta

from .routing import METERS_PER_MILE, haversine_meters

# Checkpoint spacing (miles) chosen by route length, per the requirements
# ("every 10, 25 or 50 miles based on route distance").
SHORT_ROUTE_MILES = 150.0   # <= this -> 10 mile spacing
LONG_ROUTE_MILES = 500.0    # > this -> 50 mile spacing (25 in between)


def checkpoint_spacing_miles(total_miles):
    """Return the checkpoint spacing (miles) for a given route length."""
    if total_miles <= SHORT_ROUTE_MILES:
        return 10.0
    if total_miles <= LONG_ROUTE_MILES:
        return 25.0
    return 50.0


def cumulative_distances(geometry):
    """Cumulative haversine distance (meters) of each vertex along a polyline."""
    cum = [0.0]
    for i in range(1, len(geometry)):
        a, b = geometry[i - 1], geometry[i]
        cum.append(cum[-1] + haversine_meters(a[0], a[1], b[0], b[1]))
    return cum


def place_checkpoints(geometry, departure, duration_seconds):
    """
    Place checkpoints along `geometry` ([[lon, lat], ...]) at the spacing
    appropriate for the route length, always including the origin and the
    destination.

    Returns a list of checkpoint dicts:
      {'index', 'latitude', 'longitude', 'distance_meters', 'eta_utc',
       'geometry_index'}
    ETA is estimated by linear interpolation of distance along the route
    (distance_fraction * total_duration).
    """
    total_m = cumulative_distances(geometry)[-1]
    total_miles = total_m * (1 / METERS_PER_MILE)
    spacing_m = checkpoint_spacing_miles(total_miles) * METERS_PER_MILE

    cum = cumulative_distances(geometry)

    def make_cp(index, dist_m, geometry_index):
        frac = (dist_m / total_m) if total_m else 0.0
        return {
            "index": index,
            "distance_meters": dist_m,
            "eta_utc": departure + timedelta(seconds=duration_seconds * frac),
            "geometry_index": geometry_index,
        }

    # Origin is checkpoint 0.
    checkpoints = [make_cp(0, 0.0, 0)]

    next_dist = spacing_m
    i = 0
    while i < len(geometry) - 1 and next_dist < total_m:
        # Advance to the segment that contains next_dist.
        while i < len(geometry) - 1 and cum[i + 1] < next_dist:
            i += 1
        seg_start, seg_end = cum[i], cum[i + 1]
        span = seg_end - seg_start
        frac = (next_dist - seg_start) / span if span > 0 else 0.0
        a, b = geometry[i], geometry[i + 1]
        lon = a[0] + (b[0] - a[0]) * frac
        lat = a[1] + (b[1] - a[1]) * frac
        cp = make_cp(len(checkpoints), next_dist, i)
        cp["latitude"] = lat
        cp["longitude"] = lon
        checkpoints.append(cp)
        next_dist += spacing_m

    # Destination is always the last checkpoint (unless we already land on it).
    last = geometry[-1]
    last_cp = make_cp(len(checkpoints), total_m, len(geometry) - 1)
    last_cp["latitude"] = last[1]
    last_cp["longitude"] = last[0]
    if checkpoints[-1]["distance_meters"] < total_m - 1.0:
        checkpoints.append(last_cp)
    else:
        checkpoints[-1] = last_cp

    # Origin / destination get their exact coordinates too.
    checkpoints[0]["latitude"] = geometry[0][1]
    checkpoints[0]["longitude"] = geometry[0][0]
    return checkpoints


def segment_geometry(geometry, cp_a, cp_b):
    """The sub-polyline of `geometry` that runs from checkpoint a to b."""
    pts = [[cp_a["longitude"], cp_a["latitude"]]]
    for k in range(cp_a["geometry_index"] + 1, cp_b["geometry_index"]):
        pts.append(geometry[k])
    pts.append([cp_b["longitude"], cp_b["latitude"]])
    return pts


def build_segments(geometry, checkpoints):
    """Build segment dicts between consecutive checkpoints (no risk yet)."""
    segments = []
    for a, b in zip(checkpoints, checkpoints[1:]):
        segments.append({
            "start_index": a["index"],
            "end_index": b["index"],
            "distance_meters": b["distance_meters"] - a["distance_meters"],
            "geometry": segment_geometry(geometry, a, b),
        })
    return segments
