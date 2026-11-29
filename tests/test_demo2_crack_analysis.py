"""Causal checks for the public, input-bound crack comparisons (no network)."""
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "assets/js/demo2-crack-analysis.js"
FIGURE = ROOT / "assets/figures/demo-2/fissure-recente-meme-format.html"
LOCAL_ORACLE = Path(
    "/media/jo/NVME_GEN4/projects/datapredict-structural-monitoring-demo/"
    "artifacts/private/figure-review-2026-11-29/crack.json"
)
NODE = r"""
const fs = require('node:fs');
const api = require(process.argv[1]);
const request = JSON.parse(fs.readFileSync(0, 'utf8'));
let answer;
if (request.action === 'analyze') answer = api.analyze(request.measurements);
else if (request.action === 'spec') answer = api.figureSpec(api.analyze(request.measurements), request.options);
else if (request.action === 'plateaus') {
  const analysis = api.analyze(request.measurements);
  const variant = analysis.models.robust_plateaus.variants.medium;
  answer = {readings: api.plateauReadings(variant), table: api.plateauTableHTML(variant),
    spec: api.figureSpec(analysis, request.options), unchanged: JSON.stringify(analysis) === JSON.stringify(api.analyze(request.measurements))};
}
else if (request.action === 'extract') {
  const before = JSON.stringify(request.traces);
  const measurements = api.sourceMeasurements(request.traces);
  answer = {measurements, analysis: api.analyze(measurements), unchanged: before === JSON.stringify(request.traces)};
} else if (request.action === 'validate') {
  answer = request.cases.map(measurements => {
    try { api.analyze(measurements); return 'ACCEPTED'; }
    catch (error) { return 'REJECTED'; }
  });
} else if (request.action === 'causal') {
  const times = Array.from({length:24}, (_, i) => i * 7);
  const values = times.map((_, i) => i < 12 ? 0 : 1); values[4] = 99;
  const candidates = api.candidateSegments(times, values, 'robust_plateaus');
  const split = api.partition(values.length, candidates, 2);
  const irregular = [0,7,15,21,31,38,43,54,60,67,76,81];
  const declining = irregular.map(day => 30.8 - .002 * day);
  const lines = api.candidateSegments(irregular, declining, 'segment_trends');
  answer = {spans: split.spans, first: candidates[0].get(12), second: candidates[12].get(24),
    declining: lines[0].get(12), decliningSpans: api.partition(12, lines, .001).spans};
} else if (request.action === 'presentation') answer = {css: api.STYLE, markup: api.MARKUP};
else throw new Error('Unknown test action');
process.stdout.write(JSON.stringify(answer));
"""


def run_node(action, *, timezone=None, **data):
    env = dict(os.environ)
    if timezone:
        env["TZ"] = timezone
    result = subprocess.run(
        ["node", "-e", NODE, str(SCRIPT)],
        input=json.dumps({"action": action, **data}), text=True,
        capture_output=True, timeout=45, check=False, env=env,
    )
    if result.returncode:
        raise AssertionError(result.stderr)
    return json.loads(result.stdout)


def public_traces():
    html = FIGURE.read_text(encoding="utf-8")
    return json.JSONDecoder().raw_decode(html.split("const data = ", 1)[1])[0]


def public_measurements():
    source = next(trace for trace in public_traces() if trace["name"] == "Mesures récentes")
    return {"x": source["x"], "y": source["y"]}


class CrackAnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.measurements = public_measurements()
        cls.analysis = run_node("analyze", measurements=cls.measurements)

    def assert_partition(self, analysis):
        measurements = analysis["measurements"]
        for model in analysis["models"].values():
            for variant in model["variants"].values():
                seen = []
                for segment in variant["segments"]:
                    start, end = segment["start_index"], segment["end_index_exclusive"]
                    seen.extend(range(start, end))
                    self.assertGreaterEqual(segment["observations"], 6)
                    self.assertGreaterEqual(segment["duration_days"], 35)
                    self.assertEqual(segment["x"], [measurements["x"][start], measurements["x"][end - 1]])
                self.assertEqual(seen, list(range(len(measurements["x"]))))
                self.assertEqual(variant["metrics"]["excluded_observations"], 0)
                self.assertEqual(variant["metrics"]["retained_observations"], len(seen))

    def test_real_source_is_preserved_and_every_point_is_used_in_all_six_variants(self):
        self.assertEqual(self.analysis["measurements"], self.measurements)
        self.assert_partition(self.analysis)
        for day in ("2026-03-30T00:00:00", "2026-04-19T00:00:00"):
            self.assertIn(day, self.analysis["measurements"]["x"])

    def test_port_matches_independent_python_oracle_for_all_six_variants(self):
        if not LOCAL_ORACLE.exists():
            self.skipTest("Private NumPy oracle is available only on r9; fixed regression remains in CI")
        oracle = json.loads(LOCAL_ORACLE.read_text())
        actual = run_node("analyze", measurements=oracle["measurements"])
        for kind, model in oracle["models"].items():
            for complexity, expected in model["variants"].items():
                with self.subTest(model=kind, complexity=complexity):
                    result = actual["models"][kind]["variants"][complexity]
                    self.assertEqual(len(result["segments"]), len(expected["segments"]))
                    for left, right in zip(result["segments"], expected["segments"]):
                        for key in ("x", "start_index", "end_index_exclusive", "observations"):
                            self.assertEqual(left[key], right[key])
                        for a, b in zip(left["y"], right["y"]):
                            self.assertAlmostEqual(a, b, delta=1e-10)
                        self.assertAlmostEqual(left["slope_mm_per_week"], right["slope_mm_per_week"], delta=1e-10)
                    for key, value in expected["metrics"].items():
                        if isinstance(value, (float, int)):
                            self.assertAlmostEqual(result["metrics"][key], value, delta=1e-10)
                        else:
                            self.assertEqual(result["metrics"][key], value)

    def test_fixed_numpy_regression_is_portable_and_independent_of_later_appends(self):
        points = [(x, y) for x, y in zip(self.measurements["x"], self.measurements["y"])
                  if x <= "2026-11-29T00:00:00"]
        self.assertEqual(len(points), 147)
        result = run_node("analyze", measurements={"x": [p[0] for p in points], "y": [p[1] for p in points]})
        expected = {
            "robust_plateaus": [(6, 0.03816326530612244), (9, 0.02693877551020416), (11, 0.02272108843537422)],
            "segment_trends": [(2, 0.026579296423616373), (3, 0.0239776030801133), (7, 0.01966984645293941)],
        }
        for kind, variants in expected.items():
            for level, (count, error) in zip(("low", "medium", "high"), variants):
                metrics = result["models"][kind]["variants"][level]["metrics"]
                self.assertEqual(metrics["segments"], count)
                self.assertAlmostEqual(metrics["mae_mm"], error, delta=1e-10)

    def test_appended_measurement_recalculates_every_model_and_updates_figure(self):
        future = json.loads(json.dumps(self.measurements))
        next_date = datetime.fromisoformat(future["x"][-1]) + timedelta(days=7)
        future["x"].append(next_date.isoformat())
        future["y"].append(future["y"][-1] + 0.123)
        result = run_node("analyze", measurements=future)
        self.assert_partition(result)
        self.assertEqual(result["source"]["last_observation"], next_date.isoformat())
        for kind, model in result["models"].items():
            for level, variant in model["variants"].items():
                self.assertEqual(variant["segments"][-1]["x"][-1], next_date.isoformat())
                self.assertNotEqual(variant["metrics"]["mae_mm"], self.analysis["models"][kind]["variants"][level]["metrics"]["mae_mm"])
        spec = run_node("spec", measurements=future)
        self.assertEqual(spec["data"][-1]["x"][-1], next_date.isoformat())
        self.assertEqual(spec["data"][-1]["y"][-1], future["y"][-1])

    def test_only_measurement_trace_is_read_and_input_is_not_mutated(self):
        source = {"name": "Mesures récentes", "mode": "markers", **self.measurements}
        result = run_node("extract", traces=[{"name": "Unused curve", "x": ["invalid"], "y": [999999]}, source])
        self.assertTrue(result["unchanged"])
        self.assertEqual(result["analysis"], self.analysis)

    def test_causal_spike_is_not_removed_and_irregular_time_decline_is_supported(self):
        result = run_node("causal")
        self.assertEqual(result["spans"], [[0, 12], [12, 24]])
        self.assertEqual(result["first"]["level"], 0)
        self.assertEqual(result["first"]["cost"], 99)
        self.assertEqual(result["second"]["level"], 1)
        self.assertEqual(result["decliningSpans"], [[0, 12]])
        self.assertLess(result["declining"]["cost"], 1e-20)
        self.assertAlmostEqual(result["declining"]["slope"], -0.002, delta=1e-12)

    def test_invalid_sources_fail_closed_without_silent_filter_or_timezone_shift(self):
        cases = []
        for change in ("duplicate", "nonfinite", "timezone", "calendar", "support"):
            case = json.loads(json.dumps(self.measurements))
            if change == "duplicate":
                case["x"][-1] = case["x"][-2]
            elif change == "nonfinite":
                case["y"][-1] = None
            elif change == "timezone":
                case["x"][-1] += "+01:00"
            elif change == "calendar":
                case["x"][-1] = "2026-11-31T00:00:00"
            else:
                case = {"x": case["x"][:5], "y": case["y"][:5]}
            cases.append(case)
        self.assertEqual(run_node("validate", cases=cases), ["REJECTED"] * len(cases))

    def test_browser_timezone_does_not_change_civil_date_math(self):
        for timezone in ("Europe/Paris", "America/New_York", "Pacific/Auckland"):
            with self.subTest(timezone=timezone):
                self.assertEqual(run_node("analyze", measurements=self.measurements, timezone=timezone), self.analysis)

    def test_rendered_plot_has_only_current_calculation_and_all_measurements(self):
        for model in self.analysis["models"]:
            spec = run_node("spec", measurements=self.measurements, options={"model": model, "width": 375, "period": "year"})
            self.assertEqual(len(spec["data"]), 2)
            self.assertEqual(spec["data"][0]["mode"], "lines")
            self.assertFalse(spec["data"][0]["connectgaps"])
            self.assertEqual(spec["data"][1]["x"], self.measurements["x"])
            self.assertEqual(spec["data"][1]["y"], self.measurements["y"])
            self.assertNotIn("width", spec["layout"])
            self.assertTrue(spec["layout"]["autosize"])
            self.assertTrue(spec["config"]["responsive"])
            self.assertEqual(spec["layout"]["xaxis"]["range"][-1], self.measurements["x"][-1])
            self.assertTrue(all("hovertemplate" in trace for trace in spec["data"]))

    def test_public_controls_and_responsive_styles_have_no_retired_references(self):
        presentation = run_node("presentation")
        for forbidden in ("exponentiel", "Repères visuels", "preview", "aperçu", "M11", "M12"):
            self.assertNotIn(forbidden.lower(), presentation["markup"].lower())
        self.assertIn("@media(max-width:540px)", presentation["css"])
        self.assertIn("min-width:100%", presentation["css"])
        self.assertIn("max-width:none", presentation["css"])
        self.assertIn("<details>", presentation["markup"])
        self.assertIn("Aucun réglage", presentation["markup"])

    def test_plateau_durations_and_signed_jumps_are_exact_and_explained(self):
        first = datetime(2026, 1, 1)
        measurements = {
            "x": [(first + timedelta(days=7 * i)).isoformat() for i in range(24)],
            "y": [30] * 8 + [30.4] * 8 + [30.2] * 8,
        }
        for width in (375, 1366):
            with self.subTest(width=width):
                result = run_node("plateaus", measurements=measurements, options={"width": width})
                self.assertTrue(result["unchanged"])
                readings = result["readings"]
                self.assertEqual([row["duration_days"] for row in readings], [49, 49, 49])
                self.assertEqual([row["duration_text"] for row in readings], ["49 jours"] * 3)
                self.assertEqual([row["jump_text"] for row in readings], ["Premier palier", "+0,400 mm", "−0,200 mm"])
                self.assertAlmostEqual(readings[1]["jump_mm"], .4)
                self.assertAlmostEqual(readings[2]["jump_mm"], -.2)
                annotations = result["spec"]["layout"]["annotations"]
                durations = [item for item in annotations if item["name"].startswith("duration-")]
                jumps = [item for item in annotations if item["name"].startswith("jump-")]
                self.assertEqual([item["text"] for item in durations], ["49 j"] * 3)
                self.assertEqual([item["text"] for item in jumps], ["+0,400 mm", "−0,200 mm"])
                self.assertEqual([item["x"] for item in jumps], ["2026-02-22T12:00:00", "2026-04-19T12:00:00"])
                for item in annotations:
                    self.assertTrue(item["captureevents"])
                    self.assertIn("Durée observée : 49 jours", item["hovertext"])
                    self.assertIn("première et la dernière mesure", item["hovertext"])
                for item in jumps:
                    self.assertIn("Niveau suivant − niveau précédent", item["hovertext"])
                    self.assertIn("date physique inconnue", item["hovertext"])
                for text in ("49 jours", "+0,400 mm", "−0,200 mm", "+ indique une hausse, − un repli"):
                    self.assertIn(text, result["table"])
                self.assertIn("Durée observée : 49 jours", result["spec"]["data"][0]["customdata"][0])

    def test_annotations_follow_current_partition_and_do_not_leak_into_trends(self):
        for level in ("low", "medium", "high"):
            result = run_node("plateaus", measurements=self.measurements, options={"complexity": level})
            annotations = result["spec"]["layout"]["annotations"]
            variant = self.analysis["models"]["robust_plateaus"]["variants"][level]
            self.assertEqual(len(annotations), 2 * len(variant["segments"]) - 1)
            for annotation, segment in zip([a for a in annotations if a["name"].startswith("duration-")], variant["segments"]):
                self.assertEqual(annotation["text"], f'{segment["duration_days"]:g} j')
        trends = run_node("spec", measurements=self.measurements, options={"model": "segment_trends"})
        self.assertEqual(trends["layout"]["annotations"], [])
        recent = run_node("spec", measurements=self.measurements, options={"period": "year"})
        self.assertTrue(all(item["x"] >= "2026-01-01" for item in recent["layout"]["annotations"]))

    def test_dotted_connectors_join_only_adjacent_calculated_plateaus(self):
        for level in ("low", "medium", "high"):
            variant = self.analysis["models"]["robust_plateaus"]["variants"][level]
            for width in (375, 1366):
                with self.subTest(level=level, width=width):
                    spec = run_node("spec", measurements=self.measurements,
                                    options={"complexity": level, "width": width})
                    connectors = spec["layout"]["shapes"]
                    self.assertEqual(len(connectors), len(variant["segments"]) - 1)
                    for line, previous, following in zip(connectors, variant["segments"], variant["segments"][1:]):
                        self.assertEqual(line, {
                            "type": "line", "xref": "x", "yref": "y", "layer": "below",
                            "x0": previous["x"][1], "y0": previous["y"][1],
                            "x1": following["x"][0], "y1": following["y"][0],
                            "line": {"color": "#00867a", "width": 2, "dash": "dot"},
                        })
                    self.assertEqual(spec["data"][-1]["x"], self.measurements["x"])
                    self.assertEqual(spec["data"][-1]["y"], self.measurements["y"])
        trends = run_node("spec", measurements=self.measurements, options={"model": "segment_trends"})
        self.assertEqual(trends["layout"]["shapes"], [])

    def test_browser_interception_and_error_handling(self):
        result = subprocess.run(
            ["node", "--test-reporter=tap", str(ROOT / "tests/test_demo2_crack_analysis.cjs")],
            capture_output=True, text=True, timeout=45, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("# pass 3", result.stdout)
        self.assertIn("# fail 0", result.stdout)


if __name__ == "__main__":
    unittest.main()
