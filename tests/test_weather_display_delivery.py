"""An updated weather generation must retain the reviewed display correction."""
from pathlib import Path
import json
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import refresh_demo2_live_data as refresh


class WeatherDisplayDeliveryTests(unittest.TestCase):
    def test_all_six_live_masters_keep_their_original_source_payload(self):
        for name in refresh.LEGACY:
            with self.subTest(name=name):
                active = (ROOT / "assets/figures/demo-2/weather/legacy" / name).read_bytes()
                expected = name in refresh.WEATHER_CLOCK_TARGETS
                self.assertEqual(refresh.WEATHER_CLOCK_SCRIPT in active, expected)
                candidate = refresh._without_weather_display_clock(active)
                self.assertEqual(refresh.refresh_legacy(active, candidate), active)
                self.assertEqual(refresh.legacy_data_only_skeleton(active),
                                 refresh.legacy_data_only_skeleton(candidate))
                if expected:
                    self.assertEqual(refresh.with_weather_display_clock(active), active)

    def test_new_values_arrive_without_losing_the_clock_adapter(self):
        path = ROOT / "assets/figures/demo-2/weather/legacy/meteo_temperature.html"
        active = path.read_bytes()
        candidate = refresh._without_weather_display_clock(active)
        start, end = refresh._plotly_data_span(candidate)
        traces = json.loads(candidate[start:end])
        # A data-only change suffices to exercise the actual promotion boundary.
        traces[0]["y"][-1] += 0.01
        candidate = candidate[:start] + json.dumps(traces).encode() + candidate[end:]
        result = refresh.refresh_legacy(active, candidate)
        self.assertEqual(result.count(refresh.WEATHER_CLOCK_SCRIPT), 1)
        start, end = refresh._plotly_data_span(result)
        self.assertEqual(json.loads(result[start:end]), traces)

    def test_duplicate_or_unreviewed_script_is_not_accepted(self):
        active = (ROOT / "assets/figures/demo-2/weather/legacy/meteo_temperature.html").read_bytes()
        candidate = refresh._without_weather_display_clock(active)
        with self.assertRaises(refresh.RefreshError):
            refresh.refresh_legacy(active + refresh.WEATHER_CLOCK_SCRIPT, candidate)
        changed = active.replace(b"source-offset-to-paris-v1", b"unreviewed-v2")
        with self.assertRaises(refresh.RefreshError):
            refresh.refresh_legacy(changed, candidate)
