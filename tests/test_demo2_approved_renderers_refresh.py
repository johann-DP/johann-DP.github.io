"""Prove the approved renderers survive actual, data-only publication refreshes.

Future acquisitions below are in-memory TEST fixtures, never site candidates.
The old fitted traces/KDE remain governed transport data; the public renderers
must calculate from the refreshed observations, not those legacy summaries.
Only public site files and existing portable refit fixture helpers are used.
"""
from __future__ import annotations

from datetime import datetime, timedelta
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
FIGURES = ROOT / "assets/figures/demo-2"
sys.path.insert(0, str(ROOT / "scripts"))
import refresh_demo2_live_data as refresh  # noqa: E402


def fixture_helpers():
    spec = importlib.util.spec_from_file_location(
        "approved_renderers_manual_fixtures", ROOT / "tests/test_refresh_demo2_manual_models.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def next_manual_acquisition(active: bytes) -> bytes:
    """Append after the current master, so this test survives later live updates."""
    helpers = fixture_helpers()
    data = refresh._json_assignment(active, b"data")[0]
    count = len(data[0]["x"])
    next_date = (datetime.fromisoformat(data[0]["x"][-1]) + timedelta(days=7)).isoformat()
    candidate = refresh._manual_refit_marker(active, data, "Mesures récentes")

    def change(traces):
        traces[0]["x"].append(next_date)
        traces[0]["y"].append(float(traces[0]["y"][-1]) + 0.025)
        # Preserve the upstream exponential transport contract with the existing
        # site's deterministic fixture model; it is NOT the new public model.
        traces[3]["x"] = helpers.daily(traces[3]["x"][0], next_date)
        traces[3]["y"] = [helpers.recent_ordinate(i) for i in range(len(traces[3]["x"]))]
        lookup = dict(zip(traces[3]["x"], traces[3]["y"]))
        traces[13]["y"] = [lookup[day] for day in traces[13]["x"]]

    candidate = helpers.assignment(candidate, b"data", change)
    candidate = candidate.replace(f"{count} mesures".encode(), f"{count + 1} mesures".encode())
    return helpers.marker(helpers.expand_ranges(candidate))


def pattern_pair() -> dict[str, bytes]:
    return {name: (FIGURES / name).read_bytes() for name in refresh.PATTERN_TARGETS}


def next_pattern_day(active: dict[str, bytes]) -> dict[str, bytes]:
    """Add one complete, distinct TEST day with coherent pair counts/date blocks.

    Legacy KDE/CI values deliberately stay fixed: this makes a stale public
    calculation detectable while leaving the existing transport schema intact.
    """
    result = {}
    record_keys = (
        "source_record_count", "eligible_timestamp_and_finite_value_record_count",
        "finite_source_value_record_count", "timestamp_analyzable_record_count",
        "timestamp_records_before_legacy_thinning", "timestamp_records_after_legacy_thinning",
        "finite_records_after_legacy_thinning", "profile_day_slot_cell_count",
    )
    day_keys = (
        "source_naive_day_count_with_finite_retained_records", "daily_extrema_accepted_day_count",
        "minimum_primary_cluster_day_count", "maximum_primary_cluster_day_count",
    )
    for name, document in active.items():
        match, payload, metadata_span, metadata, _ = refresh._pattern_document(document)
        for key in record_keys:
            metadata["counts"][key] += 48
        for key in day_keys:
            metadata["counts"][key] += 1
        blocks = metadata["bootstrap"]["blocks"]
        last_date = max(day for block in blocks for day in block["source_naive_dates"])
        next_date = datetime.fromisoformat(last_date) + timedelta(days=7)
        year, week, weekday = next_date.isocalendar()
        blocks.append({
            "calendar_week": f"{year}-W{week:02d}", "day_count": 1,
            "source_naive_dates": [next_date.date().isoformat()],
            "source_naive_week_start": (next_date - timedelta(days=weekday - 1)).date().isoformat(),
        })
        for key in ("calendar_week_block_count", "calendar_week_nonempty_block_count"):
            metadata["bootstrap"][key] += 1
        if name == refresh.PATTERN_MEDIAN:
            payload["day_count"] = [count + 1 for count in payload["day_count"]]
            profile = payload["centered_day_profile"]
            profile["source_dates"] += 1
            profile["complete_dates"] += 1
            profile["provenance"]["snapshot_sha256"] = "a" * 64
            for cohort in profile["cohorts"].values():
                cohort["days"] += 1
                cohort["end"] = next_date.date().isoformat()
                cohort["mean_mm"][0] += .01
                gaps = [abs(mean - median) for mean, median in zip(
                    cohort["mean_mm"], cohort["median_mm"], strict=True
                )]
                cohort["max_gap_mm"] = max(gaps)
                cohort["max_gap_slot"] = gaps.index(max(gaps))
        else:
            for kind in ("minimum", "maximum"):
                item = payload[kind]
                hour = item["timing"]["central_time_hours"]
                item["hours"].append(hour)
                item["retained_hours"].append(hour)
                item["timing"]["day_count"] += 1
                item["timing"]["primary_cluster_day_count"] += 1
                item["primary_hour_cluster"]["retained_day_count"] += 1
        result[name] = refresh._replace_ranges(document, (
            (match.start(2), match.end(2), refresh._canonical_json(payload)),
            (*metadata_span, refresh._canonical_json(metadata)),
        ))
    return result


class ApprovedRendererRefreshTests(unittest.TestCase):
    def assert_hook(self, document: bytes, renderer: str):
        tag = f'<script src="/assets/js/demo2-{renderer}-analysis.js"></script>'.encode()
        self.assertEqual(document.count(tag), 1)
        self.assertLess(document.index(tag), document.index(b"Plotly.newPlot("))

    def node(self, renderer: str, source: str, values):
        result = subprocess.run(
            ["node", "-e", source, str(ROOT / f"assets/js/demo2-{renderer}-analysis.js")],
            input=json.dumps(values), text=True, capture_output=True, timeout=60, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def test_current_manual_refresh_is_idempotent_and_keeps_approved_hook(self):
        active = (FIGURES / "fissure-recente-meme-format.html").read_bytes()
        updated = refresh.refresh_manual(active, active)
        self.assertEqual(updated, active)
        self.assert_hook(updated, "crack")

    def test_future_manual_refresh_recalculates_from_every_new_observation(self):
        active = (FIGURES / "fissure-recente-meme-format.html").read_bytes()
        candidate = next_manual_acquisition(active)
        updated = refresh.refresh_manual(active, candidate)
        self.assertEqual(updated, candidate)
        self.assertEqual(refresh.refresh_manual(updated, updated), updated)
        self.assert_hook(updated, "crack")
        before = refresh._json_assignment(active, b"data")[0]
        after = refresh._json_assignment(updated, b"data")[0]
        self.assertEqual(after[0]["x"][:-1], before[0]["x"])
        self.assertEqual(after[0]["y"][:-1], before[0]["y"])
        rendered = self.node("crack", """
            const api = require(process.argv[1]);
            const inputs = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
            console.log(JSON.stringify(inputs.map(data => {
              const model = api.analyze(api.sourceMeasurements(data));
              const plot = api.figureSpec(model);
              return {source: model.source, x: plot.data[1].x, y: plot.data[1].y,
                names: plot.data.map(trace => trace.name),
                retained: model.models.robust_plateaus.variants.medium.metrics.retained_observations,
                fitted: {x: plot.data[0].x, y: plot.data[0].y}};
            })));
        """, [before, after])
        old, new = rendered
        self.assertEqual(new["source"]["sample_count"], old["source"]["sample_count"] + 1)
        self.assertEqual(new["source"]["last_observation"], after[0]["x"][-1])
        self.assertEqual(new["x"], after[0]["x"])
        self.assertEqual(new["y"], after[0]["y"])
        self.assertEqual(new["retained"], len(after[0]["x"]))
        # A robust plateau's level may correctly stay unchanged after one point;
        # its observed endpoint must nevertheless advance to the new acquisition.
        self.assertNotEqual(new["fitted"], old["fitted"])
        self.assertEqual(new["fitted"]["x"][-2], after[0]["x"][-1])
        self.assertFalse(any("exponent" in name.lower() for name in new["names"]))

    def test_manual_refresh_rejects_silently_losing_the_approved_hook(self):
        active = (FIGURES / "fissure-recente-meme-format.html").read_bytes()
        candidate = next_manual_acquisition(active).replace(
            b'<script src="/assets/js/demo2-crack-analysis.js"></script>', b""
        )
        with self.assertRaisesRegex(refresh.RefreshError, "SKELETON_DIVERGED"):
            refresh.refresh_manual(active, candidate)

    def test_current_pattern_refresh_is_idempotent_and_keeps_approved_hook(self):
        active = pattern_pair()
        updated = refresh.refresh_pattern_pair(active, active)
        self.assertEqual(refresh.refresh_pattern_pair(updated, active), updated)
        self.assert_hook(updated[refresh.PATTERN_EXTREMA], "extrema")
        for name in refresh.PATTERN_TARGETS:
            self.assertEqual(refresh._pattern_document(updated[name])[1],
                             refresh._pattern_document(active[name])[1])

    def test_future_pattern_pair_preserves_hook_and_recalculates_descriptors(self):
        active = pattern_pair()
        candidate = next_pattern_day(active)
        # Upstream HTML does not own the public presentation or its new adapter.
        candidate[refresh.PATTERN_EXTREMA] = candidate[refresh.PATTERN_EXTREMA].replace(
            b'<script src="/assets/js/demo2-extrema-analysis.js"></script>', b""
        )
        updated = refresh.refresh_pattern_pair(active, candidate)
        self.assertEqual(refresh.refresh_pattern_pair(updated, candidate), updated)
        self.assert_hook(updated[refresh.PATTERN_EXTREMA], "extrema")
        previous_profile, next_profile = (
            refresh._pattern_document(pair[refresh.PATTERN_MEDIAN])[1]["centered_day_profile"]
            for pair in (active, updated)
        )
        for key in ("all", "recent"):
            self.assertEqual(next_profile["cohorts"][key]["days"],
                             previous_profile["cohorts"][key]["days"] + 1)
            self.assertNotEqual(next_profile["cohorts"][key]["mean_mm"],
                                previous_profile["cohorts"][key]["mean_mm"])
        self.assertEqual(refresh.pattern_data_only_skeleton(updated[refresh.PATTERN_MEDIAN]),
                         refresh.pattern_data_only_skeleton(active[refresh.PATTERN_MEDIAN]))
        documents = [refresh._pattern_document(pair[refresh.PATTERN_EXTREMA])
                     for pair in (active, updated)]
        before, after = (document[1] for document in documents)
        for kind in ("minimum", "maximum"):
            self.assertEqual(after[kind]["hours"][:-1], before[kind]["hours"])
            self.assertEqual(after[kind]["hour_kde"], before[kind]["hour_kde"])
            self.assertEqual(after[kind]["timing"]["ci95"], before[kind]["timing"]["ci95"])
        rendered = self.node("extrema", """
            const api = require(process.argv[1]);
            const inputs = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
            console.log(JSON.stringify(inputs.map(input => {
              const model = api.prepare(input.payload, input.metadata);
              return {days: model.day_count, last: model.date_end,
                minimum: api.figure(model.distributions.minimum, 'minimum', 45, 'concentration', true, false),
                maximum: api.figure(model.distributions.maximum, 'maximum', 45, 'concentration', true, false)};
            })));
        """, [{"payload": document[1], "metadata": document[3]} for document in documents])
        old, new = rendered
        self.assertEqual(new["days"], old["days"] + 1)
        self.assertGreater(new["last"], old["last"])
        for kind in ("minimum", "maximum"):
            figure = new[kind]
            self.assertEqual(sum(figure["traces"][0]["y"]), new["days"])
            self.assertEqual(figure["traces"][2]["x"], after[kind]["hours"])
            self.assertEqual(figure["curve"]["arc50"]["total_day_count"], new["days"])
            self.assertIs(figure["curve"]["arc50"]["is_confidence_interval"], False)
            self.assertNotEqual(figure["curve"]["y_density_per_hour"],
                                old[kind]["curve"]["y_density_per_hour"])


if __name__ == "__main__":
    unittest.main()
