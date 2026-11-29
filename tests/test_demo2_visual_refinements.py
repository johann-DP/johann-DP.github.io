"""The approved joint colour survives a genuine data-only refresh contract.

Future observations and fitted values below are in-memory test fixtures only.
No source data, candidate release or public figure is written by these tests.
"""
from datetime import datetime, timedelta
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import refresh_demo2_live_data as refresh  # noqa: E402


def fixture_helpers():
    spec = importlib.util.spec_from_file_location(
        "visual_refinement_manual_fixtures", ROOT / "tests/test_refresh_demo2_manual_models.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def payload(document):
    return refresh._json_assignment(document, b"payload")[0]


def rendered_joint(document, width):
    """Run the real inline renderer with a minimal DOM; no network or Plotly mock layout."""
    script = r"""
const fs = require('node:fs'), vm = require('node:vm');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
const source = input.html.match(/<script>\s*([\s\S]+?)<\/script>/)[1];
let result;
const Plotly = {newPlot: (element, data, layout, config) => {result = {data, layout, config};}};
const context = {structuredClone, Plotly, window: {Plotly},
  document: {getElementById: () => ({getBoundingClientRect: () => ({width: input.width})})},
  ResizeObserver: class {observe() {}}};
vm.runInNewContext(source, context);
process.stdout.write(JSON.stringify(result));
"""
    result = subprocess.run(
        ["node", "-e", script],
        input=json.dumps({"html": document.decode(), "width": width}),
        capture_output=True, text=True, timeout=15, check=False,
    )
    if result.returncode:
        raise AssertionError(result.stderr)
    return json.loads(result.stdout)


def next_joint_acquisition(active, helpers):
    source = payload(active)["data"][0]
    count = len(source["x"])
    next_date = (datetime.fromisoformat(source["x"][-1]) + timedelta(days=7)).isoformat()
    candidate = refresh._manual_refit_marker(active, payload(active)["data"], "Mesures manuelles")

    def append(value):
        value["data"][0]["x"].append(next_date)
        value["data"][0]["y"].append(float(source["y"][-1]) + .025)

    candidate = helpers.assignment(candidate, b"payload", append)
    candidate = candidate.replace(f"{count} mesures".encode(), f"{count + 1} mesures".encode())
    candidate = helpers.joint_candidate(candidate, append=False)
    return helpers.marker(candidate, joint=True)


class VisualRefinementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.active = (ROOT / "assets/figures/demo-2/joint-dilatation-rendu-site.html").read_bytes()
        cls.helpers = fixture_helpers()

    def test_current_periodic_curve_is_green_and_current_refresh_changes_no_numbers(self):
        observed, model = payload(self.active)["data"]
        self.assertEqual(model["name"], "Ajustement périodique")
        self.assertEqual(model["line"], {"color": "#00867a", "width": 3})
        self.assertNotEqual(observed["marker"]["color"], model["line"]["color"])
        updated = refresh.refresh_manual(self.active, self.active)
        self.assertEqual(updated, self.active)
        self.assertEqual(payload(updated), payload(self.active))

    def test_next_acquisition_keeps_colour_and_every_existing_observation(self):
        candidate = next_joint_acquisition(self.active, self.helpers)
        updated = refresh.refresh_manual(self.active, candidate)
        self.assertEqual(updated, candidate)
        self.assertEqual(refresh.refresh_manual(updated, updated), updated)
        before, after = payload(self.active)["data"], payload(updated)["data"]
        self.assertEqual(after[0]["x"][:-1], before[0]["x"])
        self.assertEqual(after[0]["y"][:-1], before[0]["y"])
        self.assertGreater(after[0]["x"][-1], before[0]["x"][-1])
        self.assertEqual(after[1]["line"], before[1]["line"])
        self.assertEqual(after[1]["line"]["color"], "#00867a")
        self.assertEqual(after[1]["x"][-1], after[0]["x"][-1])
        self.assertEqual(after[1]["y"], [self.helpers.joint_ordinate(day) for day in after[1]["x"]])

    def test_data_only_refresh_rejects_reverting_the_approved_colour(self):
        candidate = next_joint_acquisition(self.active, self.helpers)

        def revert(value):
            value["data"][1]["line"]["color"] = "#1F3A93"

        changed = self.helpers.assignment(candidate, b"payload", revert)
        self.assertEqual(payload(changed)["data"][1]["y"], payload(candidate)["data"][1]["y"])
        with self.assertRaisesRegex(refresh.RefreshError, "SKELETON_DIVERGED"):
            refresh.refresh_manual(self.active, changed)

    def test_joint_spacing_changes_only_annotation_positions_in_all_three_modes(self):
        for width, mode, offsets in ((1200, "desktop", [65, 98, 145]),
                                     (700, "tablet", [55, 88, 134]),
                                     (360, "mobile", [54, 94, 168])):
            with self.subTest(mode=mode):
                original = payload(self.active)
                rendered = rendered_joint(self.active, width)
                self.assertEqual(rendered["data"], original["data"])
                expected = original["layouts"][mode]
                expected["width"] = width
                expected["height"] = round(width * .6) if mode == "desktop" else 620 if mode == "tablet" else 720
                expected["annotations"][0]["yshift"] = 8
                for annotation, offset in zip(expected["annotations"][2:], offsets):
                    annotation["y"] = expected["yaxis"]["domain"][0]
                    annotation["yshift"] = -offset
                self.assertEqual(rendered["layout"], expected)

    def test_next_acquisition_preserves_the_pixel_spacing_and_exact_refitted_text(self):
        candidate = next_joint_acquisition(self.active, self.helpers)
        refreshed = refresh.refresh_manual(self.active, candidate)
        for width in (1200, 700, 360):
            with self.subTest(width=width):
                before = rendered_joint(self.active, width)
                after = rendered_joint(refreshed, width)
                mode = "desktop" if width >= 900 else "tablet" if width >= 560 else "mobile"
                self.assertEqual(after["data"], payload(refreshed)["data"])
                self.assertEqual([a["text"] for a in after["layout"]["annotations"]],
                                 [a["text"] for a in payload(refreshed)["layouts"][mode]["annotations"]])
                self.assertEqual([a.get("yshift") for a in after["layout"]["annotations"]],
                                 [a.get("yshift") for a in before["layout"]["annotations"]])


if __name__ == "__main__":
    unittest.main()
