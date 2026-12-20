import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import promote_demo2_validated_release as promote  # noqa: E402
import refresh_demo2_live_data as refresh  # noqa: E402
import retaining_wall_restart_data as restart  # noqa: E402


def encode(series):
    return restart.PREFIX + json.dumps(
        series, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode() + b";\n"


class RestartThumbnailFreshnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.master_path = refresh.FIGURES / refresh.PROCESSED_TARGET
        cls.js_path = refresh.FIGURES / restart.TARGET
        cls.image_path = promote.RESTART_THUMBNAIL
        cls.master = (ROOT / cls.master_path).read_bytes()
        cls.js = (ROOT / cls.js_path).read_bytes()
        cls.image = (ROOT / cls.image_path).read_bytes()

    def changed_reading(self, delta):
        series = restart.read(self.js)
        series["coverage"]["raw_last_measured_mm"] += delta
        return encode(series)

    def test_same_minute_and_two_independent_sources(self):
        candidate = self.changed_reading(8)
        altered_master = self.master.replace(b'ink: "#17233a"', b'ink: "#27233a"', 1)
        self.assertNotEqual(altered_master, self.master)
        for master, js in ((self.master, candidate), (altered_master, self.js)):
            with self.subTest(master_changed=master != self.master):
                with patch.object(restart, "_render_thumbnail", return_value=b"different") as render:
                    self.assertFalse(restart.thumbnail_reusable(self.master, self.js, master, js, self.image))
                    render.assert_called_once_with(master, js)
                with patch.object(restart, "_render_thumbnail", return_value=self.image) as render:
                    self.assertTrue(restart.thumbnail_reusable(self.master, self.js, master, js, self.image))
                    render.assert_called_once_with(master, js)

    def test_identical_replay_and_thermal_only_change_need_no_renderer(self):
        series = restart.read(self.js)
        series["source"]["weather_manifest_sha256"] = "0" * 64
        row = next(r for r in series["rows"] if r[7] == restart.ELIGIBLE)
        row[5] += .02
        row[6] -= .02 * series["thermal"]["coefficient_mm_per_c"]
        for js in (self.js, encode(series)):
            with patch.object(restart, "_render_thumbnail", side_effect=AssertionError):
                self.assertTrue(restart.thumbnail_reusable(self.master, self.js, self.master, js, self.image))

    def test_staging_and_promotion_reject_stale_image_for_same_minute_changed_measurement(self):
        candidate = self.changed_reading(8)
        old = restart.read(self.js)
        old["source"]["sensor_generation_sha256"] = "0" * 64
        with tempfile.TemporaryDirectory() as temporary:
            active = Path(temporary)
            for path in (self.master_path, self.image_path,
                         refresh.FIGURES / "retaining-wall-sensor-source-values.html"):
                (active / path).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / path, active / path)
            (active / self.js_path).write_bytes(encode(old))
            candidates = {restart.TARGET: candidate, self.image_path.name: self.image}
            prepared = {restart.TARGET: candidate, refresh.PROCESSED_TARGET: self.master}
            ids = ["restart-thumbnail:" + hashlib.sha256(self.image).hexdigest()]
            for result, diagnostic in ((b"different", "THUMBNAIL_STALE"),
                                       (restart.ThumbnailVerificationRequired("r9"), "RENDER_REQUIRED.*r9")):
                staged = {}
                kwargs = {"side_effect": result} if isinstance(result, Exception) else {"return_value": result}
                with patch.object(restart, "_render_thumbnail", **kwargs) as render:
                    with self.assertRaisesRegex(refresh.RefreshError, diagnostic):
                        refresh._stage_restart(active, candidates, staged)
                    self.assertEqual(staged, {})
                    with self.assertRaisesRegex(promote.Demo2PromotionError, diagnostic):
                        promote._prepare_restart_thumbnail(active, [self.image], prepared, ids)
                    self.assertEqual(render.call_count, 2)
                    for call in render.call_args_list:
                        self.assertEqual(call.args, (self.master, candidate))

    @unittest.skipUnless(os.environ.get("DP_VERIFY_OFFLINE_WALL_CAPTURE") == "1", "r9 offline renderer")
    def test_real_browser_baseline_subpixel_marker_and_daily_distribution(self):
        self.assertEqual(restart._render_thumbnail(self.master, self.js), self.image)
        thermal = restart.read(self.js)
        last = next(r for r in reversed(thermal["rows"]) if r[7] == restart.ELIGIBLE)
        last[5:] = [None, None, "NO_EXACT_OUTDOOR_TEMPERATURE"]
        thermal["coverage"]["last_normalized_local"] = next(
            r[0] for r in reversed(thermal["rows"]) if r[7] == restart.ELIGIBLE)
        thermal_js = encode(thermal)
        self.assertTrue(restart.thumbnail_reusable(self.master, self.js, self.master, thermal_js, self.image))
        self.assertEqual(restart._render_thumbnail(self.master, thermal_js), self.image)
        small = self.changed_reading(1e-10)
        self.assertNotEqual(self.js, small)
        self.assertTrue(restart.thumbnail_reusable(self.master, self.js, self.master, small, self.image))
        moved = self.changed_reading(8)
        self.assertFalse(restart.thumbnail_reusable(self.master, self.js, self.master, moved, self.image))
        series = restart.read(self.js)
        full_day = series["coverage"]["last_complete_day"]
        for row in series["rows"]:
            if row[0][:10] == full_day:
                row[3] += 8
                if row[6] is not None:
                    row[6] += 8
        self.assertFalse(restart.thumbnail_reusable(self.master, self.js, self.master, encode(series), self.image))


if __name__ == "__main__":
    unittest.main()
