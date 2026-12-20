"""Unit tests for routing, checkpoint placement, and recommendation logic."""
from datetime import datetime, timedelta, timezone

from django.test import SimpleTestCase

from .checkpoints import checkpoint_spacing_miles, place_checkpoints
from .recommend import rank_routes, route_metrics
from .routing import METERS_PER_MILE


class CheckpointSpacingTests(SimpleTestCase):
    def test_short_route_10_miles(self):
        self.assertEqual(checkpoint_spacing_miles(100), 10.0)
        self.assertEqual(checkpoint_spacing_miles(150), 10.0)

    def test_medium_route_25_miles(self):
        self.assertEqual(checkpoint_spacing_miles(151), 25.0)
        self.assertEqual(checkpoint_spacing_miles(500), 25.0)

    def test_long_route_50_miles(self):
        self.assertEqual(checkpoint_spacing_miles(501), 50.0)
        self.assertEqual(checkpoint_spacing_miles(3000), 50.0)


class CheckpointPlacementTests(SimpleTestCase):
    def setUp(self):
        self.departure = datetime(2026, 12, 20, 8, 0, tzinfo=timezone.utc)
        # A straight vertical line from lat 0.00 to 1.00 (~69 miles), which
        # is short enough to use 10-mile spacing.
        self.geometry = [[0.0, lat / 100.0] for lat in range(101)]

    def test_origin_and_destination_included(self):
        cps = place_checkpoints(self.geometry, self.departure, 7200)
        self.assertEqual(cps[0]["distance_meters"], 0.0)
        self.assertAlmostEqual(cps[0]["latitude"], 0.0)
        self.assertEqual(cps[-1]["longitude"], 0.0)
        self.assertAlmostEqual(cps[-1]["latitude"], 1.0)
        self.assertAlmostEqual(
            cps[-1]["distance_meters"],
            cps[-2]["distance_meters"] + 1.0,
            delta=20000,  # last gap is <= spacing, just sanity-check order
        )

    def test_checkpoints_spaced_by_10_miles(self):
        cps = place_checkpoints(self.geometry, self.departure, 7200)
        spacing_m = 10.0 * METERS_PER_MILE
        gaps = [b["distance_meters"] - a["distance_meters"]
                for a, b in zip(cps, cps[1:])]
        # All gaps except the final one are exactly one spacing.
        for gap in gaps[:-1]:
            self.assertAlmostEqual(gap, spacing_m, delta=1.0)
        self.assertLessEqual(gaps[-1], spacing_m + 1.0)

    def test_eta_is_monotonic_and_bounds_trip(self):
        cps = place_checkpoints(self.geometry, self.departure, 7200)
        self.assertEqual(cps[0]["eta_utc"], self.departure)
        self.assertEqual(cps[-1]["eta_utc"],
                         self.departure + timedelta(seconds=7200))
        for a, b in zip(cps, cps[1:]):
            self.assertGreaterEqual(b["eta_utc"], a["eta_utc"])

    def test_uses_authoritative_total_distance(self):
        # The routing engine's distance may differ from the geometry length
        # (a simplified polyline is shorter). Checkpoints must span the
        # authoritative total so segment miles add up to the real distance.
        cps = place_checkpoints(self.geometry, self.departure, 7200,
                                total_meters=200_000)
        self.assertEqual(cps[0]["distance_meters"], 0.0)
        self.assertEqual(cps[-1]["distance_meters"], 200_000)
        self.assertEqual(cps[-1]["eta_utc"],
                         self.departure + timedelta(seconds=7200))
        self.assertTrue(all(c["distance_meters"] <= 200_000 for c in cps))


class RecommendationTests(SimpleTestCase):
    def test_prefers_fewest_severe_miles(self):
        routes = [
            {"severe_miles": 10.0, "high_miles": 0.0, "avg_risk": 1.0,
             "duration_seconds": 100},
            {"severe_miles": 0.0, "high_miles": 0.0, "avg_risk": 1.0,
             "duration_seconds": 200},
        ]
        self.assertEqual(rank_routes(routes), [1, 0])

    def test_then_prefers_fewest_high_miles(self):
        routes = [
            {"severe_miles": 0.0, "high_miles": 30.0, "avg_risk": 1.0,
             "duration_seconds": 100},
            {"severe_miles": 0.0, "high_miles": 10.0, "avg_risk": 1.0,
             "duration_seconds": 200},
        ]
        self.assertEqual(rank_routes(routes), [1, 0])

    def test_then_prefers_lowest_avg_risk(self):
        routes = [
            {"severe_miles": 0.0, "high_miles": 0.0, "avg_risk": 2.0,
             "duration_seconds": 100},
            {"severe_miles": 0.0, "high_miles": 0.0, "avg_risk": 1.0,
             "duration_seconds": 300},
        ]
        self.assertEqual(rank_routes(routes), [1, 0])

    def test_then_prefers_shortest_time(self):
        routes = [
            {"severe_miles": 0.0, "high_miles": 0.0, "avg_risk": 1.0,
             "duration_seconds": 500},
            {"severe_miles": 0.0, "high_miles": 0.0, "avg_risk": 1.0,
             "duration_seconds": 100},
        ]
        self.assertEqual(rank_routes(routes), [1, 0])

    def test_full_ordering_combines_all_tiebreakers(self):
        routes = [
            {"severe_miles": 5.0, "high_miles": 0.0, "avg_risk": 1.0,
             "duration_seconds": 100},  # worst (severe)
            {"severe_miles": 0.0, "high_miles": 5.0, "avg_risk": 1.0,
             "duration_seconds": 100},  # 2nd (high)
            {"severe_miles": 0.0, "high_miles": 0.0, "avg_risk": 0.5,
             "duration_seconds": 100},  # best
        ]
        self.assertEqual(rank_routes(routes), [2, 1, 0])


class RouteMetricsTests(SimpleTestCase):
    def test_severe_and_high_miles_counted(self):
        segments = [
            {"distance_meters": METERS_PER_MILE, "risk": "Severe"},
            {"distance_meters": METERS_PER_MILE, "risk": "No Travel"},
            {"distance_meters": METERS_PER_MILE, "risk": "High"},
            {"distance_meters": METERS_PER_MILE, "risk": "Low"},
        ]
        m = route_metrics(segments, 3600)
        self.assertAlmostEqual(m["severe_miles"], 2.0, places=2)
        self.assertAlmostEqual(m["high_miles"], 1.0, places=2)

    def test_avg_risk_is_distance_weighted(self):
        segments = [
            {"distance_meters": METERS_PER_MILE, "risk": "Low"},    # severity 0
            {"distance_meters": METERS_PER_MILE, "risk": "Severe"},  # severity 3
        ]
        m = route_metrics(segments, 3600)
        self.assertAlmostEqual(m["avg_risk"], 1.5, places=2)
