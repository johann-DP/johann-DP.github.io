"""The approved profile must survive—and genuinely follow—the data refresh."""
from copy import deepcopy
from datetime import date, timedelta
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import refresh_demo2_live_data as refresh  # noqa: E402


ROOT = Path(__file__).resolve().parents[1]


def rewrite(document, mutate):
    match, payload, span, metadata, _ = refresh._pattern_document(document)
    mutate(payload, metadata)
    return refresh._replace_ranges(document, (
        (match.start(2), match.end(2), refresh._html_safe_json(payload)),
        (*span, refresh._html_safe_json(metadata)),
    ))


class DayProfileTests(unittest.TestCase):
    def setUp(self):
        self.active = (ROOT / "assets/figures/demo-2/retaining-wall-median-day.html").read_bytes()

    def test_approved_cohorts_and_solid_median(self):
        profile = refresh._pattern_document(self.active)[1]["centered_day_profile"]
        self.assertGreaterEqual(profile["cohorts"]["all"]["days"], 579)
        self.assertGreaterEqual(profile["cohorts"]["recent"]["days"], 130)
        self.assertIn(b"color:'#17775b',dash:'solid'", self.active)
        self.assertNotIn(b"border-top-style:dashed", self.active)
        self.assertNotIn("APERÇU LOCAL".encode(), self.active)
        self.assertIn(b"height:clamp(480px,66vh,760px)", self.active)
        self.assertIn(b"max-width:1520px", self.active)

    def test_new_candidate_replaces_profile_and_preserves_presentation(self):
        before = refresh._pattern_document(self.active)[1]["centered_day_profile"]
        next_date = (date.fromisoformat(before["cohorts"]["all"]["end"]) + timedelta(days=1)).isoformat()
        def append_day(payload, metadata):
            profile = payload["centered_day_profile"]
            profile["source_dates"] += 1
            profile["complete_dates"] += 1
            profile["provenance"]["snapshot_sha256"] = "b" * 64
            metadata["counts"]["source_naive_day_count_with_finite_retained_records"] += 1
            metadata["counts"]["daily_extrema_excluded_day_count"] += 1
            for cohort in profile["cohorts"].values():
                cohort["days"] += 1
                cohort["end"] = next_date
                cohort["mean_mm"][0] += .01
                gaps = [abs(mean - median) for mean, median in zip(
                    cohort["mean_mm"], cohort["median_mm"], strict=True
                )]
                cohort["max_gap_mm"] = max(gaps)
                cohort["max_gap_slot"] = gaps.index(max(gaps))
        candidate = rewrite(self.active, append_day)
        result = refresh.refresh_pattern(self.active, candidate)
        updated = refresh._pattern_document(result)[1]["centered_day_profile"]
        self.assertEqual(updated["cohorts"]["all"]["days"], before["cohorts"]["all"]["days"] + 1)
        self.assertEqual(updated["cohorts"]["recent"]["days"], before["cohorts"]["recent"]["days"] + 1)
        self.assertNotEqual(result, self.active)
        self.assertEqual(refresh.pattern_data_only_skeleton(result),
                         refresh.pattern_data_only_skeleton(self.active))

    def test_legacy_candidate_cannot_silently_revert_or_freeze_new_profile(self):
        candidate = rewrite(self.active, lambda payload, _: payload.pop("centered_day_profile"))
        with self.assertRaisesRegex(refresh.RefreshError, "REFRESH_CENTERED_DAY_PROFILE_REQUIRED"):
            refresh.refresh_pattern(self.active, candidate)

    def test_legacy_archive_without_extension_remains_readable(self):
        legacy = rewrite(self.active, lambda payload, _: payload.pop("centered_day_profile"))
        self.assertIsInstance(refresh.pattern_data_only_skeleton(legacy), bytes)

    def test_invalid_method_units_counts_and_gap_are_refused(self):
        for mutation in (
            lambda p: p.update(method_id="RAW_MEAN"),
            lambda p: p.update(conversion_factor=1),
            lambda p: p.update(complete_dates=1),
            lambda p: p["cohorts"]["all"].update(max_gap_mm=9),
            lambda p: p["cohorts"]["recent"].update(days=p["cohorts"]["all"]["days"] + 1),
            lambda p: p["provenance"].update(snapshot_sha256="not-a-hash"),
        ):
            with self.subTest(mutation=mutation):
                candidate = rewrite(self.active, lambda payload, _: mutation(payload["centered_day_profile"]))
                with self.assertRaisesRegex(refresh.RefreshError, "REFRESH_CENTERED_DAY_PROFILE_INVALID"):
                    refresh.refresh_pattern(self.active, candidate)

    def test_idempotent_refresh_and_no_thermal_model_added(self):
        refreshed = refresh.refresh_pattern(self.active, self.active)
        self.assertEqual(refreshed, self.active)
        # Retain the producer's numeric type in this protected static field.
        metadata = refresh._pattern_document(self.active)[3]
        self.assertIs(type(metadata["method"]["primary_hour_cluster"]["window_width_hours"]), float)
        self.assertEqual(refreshed, refresh.refresh_pattern(refreshed, self.active))
        payload = deepcopy(refresh._pattern_document(refreshed)[1]["centered_day_profile"])
        self.assertNotIn("thermal", json.dumps(payload))
