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


def place_checkpoints(geometry, departure, duration_seconds, total_meters=None):
    """
    Place checkpoints along `geometry` ([[lon, lat], ...]) at the spacing
    appropriate for the route length, always including the origin and the
    destination.

    `total_meters` is the authoritative route distance (from the routing
    engine). If omitted, it is estimated from the geometry. Checkpoints are
    positioned as a fraction of `total_meters` and mapped onto the polyline
    using normalized cumulative distance, so checkpoint distances always add
    up to the true route length (a simplified polyline is shorter than the
    real road distance).

    Returns a list of checkpoint dicts:
      {'index', 'latitude', 'longitude', 'distance_meters', 'eta_utc',
       'geometry_index'}
    ETA is estimated by linear interpolation of distance along the route
    (distance_fraction * total_duration).
    """
    cum = cumulative_distances(geometry)
    geom_length = cum[-1]
    if total_meters is None:
        total_meters = geom_length

    # Normalized position (0..1) of each vertex along the polyline.
    fracs = [c / geom_length for c in cum] if geom_length else [0.0] * len(cum)

    total_miles = total_meters / METERS_PER_MILE
    spacing_m = checkpoint_spacing_miles(total_miles) * METERS_PER_MILE

    def make_cp(index, dist_m, geometry_index):
        frac = (dist_m / total_meters) if total_meters else 0.0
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
    while i < len(geometry) - 1 and next_dist < total_meters:
        target_frac = next_dist / total_meters
        # Advance to the segment that contains target_frac.
        while i < len(geometry) - 1 and fracs[i + 1] < target_frac:
            i += 1
        f0, f1 = fracs[i], fracs[i + 1]
        span = f1 - f0
        between = (target_frac - f0) / span if span > 0 else 0.0
        a, b = geometry[i], geometry[i + 1]
        lon = a[0] + (b[0] - a[0]) * between
        lat = a[1] + (b[1] - a[1]) * between
        cp = make_cp(len(checkpoints), next_dist, i)
        cp["latitude"] = lat
        cp["longitude"] = lon
        checkpoints.append(cp)
        next_dist += spacing_m

    # Destination is always the last checkpoint (unless we already land on it).
    last = geometry[-1]
    last_cp = make_cp(len(checkpoints), total_meters, len(geometry) - 1)
    last_cp["latitude"] = last[1]
    last_cp["longitude"] = last[0]
    if checkpoints[-1]["distance_meters"] < total_meters - 1.0:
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
