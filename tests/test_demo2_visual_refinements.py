"""The approved joint colour survives a genuine data-only refresh contract.

Future observations and fitted values below are in-memory test fixtures only.
No source data, candidate release or public figure is written by these tests.
"""
from datetime import datetime, timedelta
import importlib.util
from pathlib import Path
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


if __name__ == "__main__":
    unittest.main()
