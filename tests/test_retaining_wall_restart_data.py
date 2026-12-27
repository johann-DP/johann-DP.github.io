import copy
import hashlib
import json
import sys
from datetime import datetime, timedelta, timezone
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

from restart_scenarios import two_more_restarts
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
        old.pop("restarts", None)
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

    def test_next_export_completes_only_its_last_weather_hour_and_extends_the_sensor(self):
        old = copy.deepcopy(self.obj)
        old.pop("restarts", None)
        old["rows"] = old["rows"][:8]
        focal = old["rows"][-2]
        stamp = datetime.fromisoformat(focal[1]).astimezone(timezone(timedelta(hours=8)))

        def weather(records):
            trace = {"name": "Outdoor Temperature",
                     "x": [(stamp + timedelta(minutes=m)).isoformat() for m, _ in records],
                     "y": [v for _, v in records]}
            return b'Plotly.newPlot("weather", '+json.dumps([trace]).encode()+b', {});'

        def set_temp(obj, row, temperature):
            row[5] = temperature
            row[6] = row[3] - obj["thermal"]["coefficient_mm_per_c"] * (
                temperature - obj["thermal"]["reference_temperature_c"])
            row[7] = restart.ELIGIBLE

        def coverage(obj):
            rows = obj["rows"]
            raw_last = datetime.fromisoformat(rows[-1][0]) + timedelta(hours=1)
            obj["coverage"].update(last_closed_local=rows[-1][0], raw_last_local=raw_last.isoformat(),
                                   last_complete_day=None, last_normalized_local=next(
                                       r[0] for r in reversed(rows) if r[6] is not None))

        old["source"]["sensor_generation_sha256"] = "0"*64
        old["source"]["weather_manifest_sha256"] = "1"*64
        set_temp(old, focal, 8.)
        old["rows"][-1][5:] = [None, None, "NO_EXACT_OUTDOOR_TEMPERATURE"]
        coverage(old)
        new = copy.deepcopy(old)
        new["source"]["sensor_generation_sha256"] = "2"*64
        new["source"]["weather_manifest_sha256"] = "3"*64
        set_temp(new, new["rows"][-2], 9.)
        set_temp(new, new["rows"][-1], 11.)
        new["rows"].append(copy.deepcopy(self.obj["rows"][8]))
        coverage(new)

        before = weather([(1, 8.)])
        after = weather([(1, 8.), (40, 10.), (61, 11.)])
        original, candidate = wrap(old), wrap(new)
        self.assertEqual(promotion._merge_prepared_output(
            original, candidate, "restart-series", weather=(before, after)), candidate)
        for previous_chart, next_chart in (
            (before, weather([(1, 8.), (61, 11.)])),                # no added same-hour reading
            (before, weather([(1, 12.), (40, 6.), (61, 11.)])),    # rewritten prior observation
            (after, weather([(1, 8.), (40, 10.), (61, 11.), (77, 12.)])),  # hour already closed
        ):
            with self.assertRaises(promotion.Demo2PromotionError):
                promotion._merge_prepared_output(original, candidate, "restart-series",
                                                 weather=(previous_chart, next_chart))
        for mutate in (
            lambda v: v["source"].update(weather_manifest_sha256=old["source"]["weather_manifest_sha256"]),
            lambda v: set_temp(v, v["rows"][-3], 12.),            # false new median
            lambda v: set_temp(v, v["rows"][0], 12.),             # earlier hour
            lambda v: v["rows"][-3].__setitem__(4, 101),          # sensor changed
        ):
            bad = copy.deepcopy(new)
            mutate(bad)
            with self.assertRaises(ValueError):
                restart.transition(original, wrap(bad), weather=(before, after))

    def test_cumulative_restarts_and_append_only_history(self):
        data = two_more_restarts(self.obj)
        candidate = wrap(data)
        self.assertEqual(restart.read(candidate), data)
        prior = copy.deepcopy(data)
        prior["source"]["sensor_generation_sha256"] = "a" * 64
        prior["restarts"].pop()
        prior["rows"] = [r for r in prior["rows"] if r[2] <= 38]
        prior["coverage"].update(last_closed_local=prior["rows"][-1][0],
                                 last_normalized_local=prior["rows"][-1][0],
                                 raw_last_local="2026-12-29T21:05:00", raw_last_measured_mm=12.54)
        self.assertEqual(restart.transition(wrap(prior), candidate), candidate)
        prior["restarts"][0]["boundary"]["source_prefix_sha256"] = "f"*64
        self.assertEqual(restart.read(wrap(prior)), prior)
        with self.assertRaises(ValueError):
            restart.transition(wrap(prior), candidate)
        self.assertEqual(states._demo2_rotation_skeleton(candidate, "restart-series"), restart.SKELETON)
        for change in (
            lambda x: x.update(restarts=[]),
            lambda x: x["restarts"].reverse(),
            lambda x: x["restarts"][0]["boundary"].update(previous_origin=36),
            lambda x: x["restarts"][0]["boundary"].update(source_prefix_sha256="bad"),
            lambda x: x["restarts"][1]["boundary"].update(first_excluded_source_line=3618200),
            lambda x: x["restarts"][1]["boundary"].update(source_timestamp="2026-12-29T21:15:02"),
            lambda x: x["restarts"][0]["anchors"].update(first_measured_mm=0.),
            lambda x: x["restarts"][0].update(anchors=None),
            lambda x: x["restarts"][1]["anchors"].update(previous_graphical_mm=12., graphical_offset_mm=16.),
            lambda x: x["restarts"][1]["anchors"].update(previous_local="2026-12-29 19:00:00"),
            lambda x: x["rows"][-1].__setitem__(2, 38),
            lambda x: x["rows"][-1].__setitem__(1, "2026-12-30T01:00:00+00:00"),
            lambda x: x["coverage"].update(raw_last_local="2026-12-30T01:59:59"),
            lambda x: x["rows"][-6].__setitem__(0, "2026-12-29 21:00:00"),
            lambda x: x["coverage"].update(last_complete_day="2026-12-26"),
        ):
            bad = copy.deepcopy(data)
            change(bad)
            with self.subTest(change=change.__code__.co_firstlineno), self.assertRaises(ValueError):
                restart.read(wrap(bad))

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
