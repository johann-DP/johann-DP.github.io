import copy
import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import promote_demo2_validated_release as promotion
import retaining_wall_restart_data as restart
import validate_nerivane_site_state as states


def wrap(obj):
    return restart.PREFIX + json.dumps(obj, sort_keys=True, separators=(",", ":")).encode() + b";\n"


class RestartDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        figures = ROOT / "assets/figures/demo-2"
        cls.payload = (figures / restart.TARGET).read_bytes()
        cls.obj = restart.read(cls.payload)
        cls.raw = (figures / "retaining-wall-sensor-source-values.html").read_bytes()

    def test_new_sensor_updates_use_same_inventory_and_skeleton(self):
        old = copy.deepcopy(self.obj)
        old["rows"] = old["rows"][:2]
        old["anchors"] = None
        old["coverage"].update(last_closed_local=old["rows"][-1][0], last_complete_day=None,
                               last_normalized_local=next((r[0] for r in reversed(old["rows"])
                                                           if r[6] is not None), None),
                               raw_last_local="2026-12-17T14:18:32.408022")
        old["source"]["sensor_generation_sha256"] = "0"*64
        earlier = wrap(old)
        self.assertEqual(promotion._merge_prepared_output(earlier, self.payload, "restart-series"), self.payload)
        self.assertEqual(states._demo2_rotation_skeleton(earlier, "restart-series"), restart.SKELETON)
        self.assertEqual(states._demo2_rotation_skeleton(self.payload, "restart-series"), restart.SKELETON)
        restart.match_sensor(self.obj, self.raw)
        stale = old["source"]["sensor_generation_sha256"]
        self.assertNotEqual(stale, self.obj["source"]["sensor_generation_sha256"])
        with self.assertRaises(ValueError):
            restart.match_sensor(old, self.raw)
        with self.assertRaises(ValueError):
            restart.match_sensor(None, self.raw)
        with self.assertRaises(ValueError):
            restart.transition(self.payload, earlier)

    def test_rejects_mixed_reference_rewritten_measures_extra_script_and_fictitious_normalisation(self):
        for mutator in (lambda x: x["rows"][2].__setitem__(0, "2026-12-17 14:00:00"),
                        lambda x: x["rows"][0].__setitem__(3, 432),
                        lambda x: x["rows"][0].__setitem__(6, 432),
                        lambda x: x["coverage"].update(last_complete_day="2026-12-16"),
                        lambda x: x["thermal"].update(clock_hypothesis="other")):
            forged = copy.deepcopy(self.obj)
            mutator(forged)
            with self.assertRaises(ValueError):
                restart.transition(self.payload, wrap(forged))
        with self.assertRaises(ValueError):
            restart.read(self.payload + b"console.log(1);\n")
        with self.assertRaises(ValueError):
            restart.transition(self.payload, restart.SKELETON)
        self.assertEqual(restart.read(restart.SKELETON), None)
        self.assertEqual(hashlib.sha256(restart.SKELETON).hexdigest(),
                         states.DEFAULT_BASELINE["demo2_rotating_skeletons"][restart.TARGET])
