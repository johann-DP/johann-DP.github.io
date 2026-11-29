"""The approved weather change is RGB-only and survives live-data refresh."""

from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import refresh_demo2_live_data as refresh  # noqa: E402

WEATHER = ROOT / "assets/figures/demo-2/weather/legacy"
TARGETS = (
    "meteo_temperature.html", "meteo_temp_minmax.html", "meteo_humidity.html",
    "meteo_light_uv.html", "meteo_precipitation.html", "meteo_wind_speed.html",
)


def traces(payload):
    start, end = refresh._plotly_data_span(payload)
    return json.loads(payload[start:end])


def mask_curve_colors(payload):
    spans = [refresh._plotly_data_span(payload)]
    mobile = refresh._optional_json_assignment_span(payload, "mobileData")
    if mobile is not None and payload[mobile[0]:mobile[1]] != b"null":
        spans.append(mobile)
    return refresh._replace_ranges(payload, [
        (start, end, refresh._WEATHER_TRACE_LINE_COLOR.sub(
            lambda match: match.group(1) + b'"__LINE_COLOR__"', payload[start:end]
        )) for start, end in spans
    ])


def source_palette(payload):
    """Emulate the unchanged producer delivering its historical named colors."""
    mapping = next(
        palette for identifier, palette in refresh._WEATHER_CURVE_PALETTES.items()
        if b'<div id="' + identifier.encode() + b'"' in payload
    )
    reverse = {color: old for old, color in mapping.items()}
    start, end = refresh._plotly_data_span(payload)
    old = refresh._WEATHER_TRACE_LINE_COLOR.sub(
        lambda match: match.group(1) + json.dumps(
            reverse.get(json.loads(match.group(2)), json.loads(match.group(2)))
        ).encode(), payload[start:end]
    )
    return payload[:start] + old + payload[end:]


class WeatherCurvePaletteTests(unittest.TestCase):
    def test_actual_six_masters_are_idempotent_and_only_rgb_changes(self):
        for name in TARGETS:
            with self.subTest(name=name):
                active = (WEATHER / name).read_bytes()
                source = source_palette(active)
                result = refresh.with_reviewed_weather_curve_colors(source)
                self.assertEqual(result, active)
                self.assertEqual(refresh.with_reviewed_weather_curve_colors(result), result)
                # This comparison is byte-for-byte, including all numerical
                # payloads, dimensions, placement, legends and background bands.
                self.assertEqual(mask_curve_colors(source), mask_curve_colors(result))
                old, new = traces(source), traces(result)
                self.assertEqual(len(old), len(new))
                for before, after in zip(old, new, strict=True):
                    before = deepcopy(before)
                    a, b = before["line"]["color"], after["line"]["color"]
                    if a.startswith("rgba("):
                        self.assertEqual(a.rsplit(",", 1)[-1], b.rsplit(",", 1)[-1])
                    before["line"]["color"] = b
                    self.assertEqual(before, after)

    def test_new_measurement_keeps_palette_clock_and_source_styles(self):
        for name in TARGETS:
            with self.subTest(name=name):
                active = (WEATHER / name).read_bytes()
                candidate = source_palette(refresh._without_weather_display_clock(active))
                start, end = refresh._plotly_data_span(candidate)
                updated = json.loads(candidate[start:end])
                index = next(i for i, value in enumerate(updated[0]["y"])
                             if isinstance(value, (int, float)))
                updated[0]["y"][index] += 0.01
                candidate = candidate[:start] + json.dumps(updated).encode() + candidate[end:]
                result = refresh.refresh_legacy(active, candidate)
                expected = refresh.with_weather_display_clock(
                    refresh.with_reviewed_weather_curve_colors(candidate)
                )
                self.assertEqual(result, expected)
                self.assertEqual(traces(result)[0]["y"][index], updated[0]["y"][index])
                for assignment in ("desktopLayout", "mobileLayout"):
                    self.assertEqual(refresh._legacy_layout_assignment(active, assignment),
                                     refresh._legacy_layout_assignment(result, assignment))

    def test_mobile_trace_palette_preserves_alpha_and_opacity(self):
        active = source_palette((WEATHER / "meteo_precipitation.html").read_bytes())
        mobile = [{"type": "scatter", "name": "Rainfall per Hour",
                   "x": [1, 2], "y": [3, 4], "opacity": 0.5,
                   "line": {"color": "rgba(0, 0, 255, 0.5)", "width": 1}}]
        start, end = refresh._optional_json_assignment_span(active, "mobileData")
        candidate = active[:start] + json.dumps(mobile).encode() + active[end:]
        result = refresh.with_reviewed_weather_curve_colors(candidate)
        self.assertEqual(mask_curve_colors(candidate), mask_curve_colors(result))
        start, end = refresh._optional_json_assignment_span(result, "mobileData")
        output = json.loads(result[start:end])
        mobile[0]["line"]["color"] = "rgba(80, 124, 156, 0.5)"
        self.assertEqual(output, mobile)

    def test_wind_direction_and_pairplots_are_not_targets(self):
        for name in ("meteo_wind_dir.html", "meteo_pairplots.html"):
            with self.subTest(name=name):
                source = (WEATHER / name).read_bytes()
                self.assertEqual(refresh.with_reviewed_weather_curve_colors(source), source)

    def test_four_temperature_families_have_distinct_muted_colors(self):
        data = traces((WEATHER / "meteo_temp_minmax.html").read_bytes())
        colors = [trace["line"]["color"] for trace in data if trace["name"].endswith(" MA")]
        self.assertEqual(colors, ["#213b64", "#00867a", "#805a7f", "#b06b31"])
        self.assertEqual(len(set(colors)), 4)
        for raw, average in zip(data[::2], data[1::2], strict=True):
            self.assertEqual(raw["line"]["color"], average["line"]["color"])
            self.assertEqual(raw["opacity"], 0.3)
            self.assertNotIn("opacity", average)

    def test_unreviewed_color_fails_closed(self):
        source = (WEATHER / "meteo_temperature.html").read_bytes()
        start, end = refresh._plotly_data_span(source)
        data = source[start:end].replace(b'"#213b64"', b'"magenta"', 1)
        invalid = source[:start] + data + source[end:]
        with self.assertRaisesRegex(refresh.RefreshError, "PALETTE_COLOR_UNREVIEWED"):
            refresh.with_reviewed_weather_curve_colors(invalid)

    def test_named_source_color_in_a_layout_is_never_recolored(self):
        source = source_palette((WEATHER / "meteo_temperature.html").read_bytes())
        # The actual templates already contain unrelated colors; add an explicit
        # adversarial layout line sharing a reviewed source color.
        start, end = refresh._optional_json_assignment_span(source, "desktopLayout")
        layout = json.loads(source[start:end])
        layout["shapes"] = [{"type": "line", "line": {"color": "blue"}}]
        source = source[:start] + json.dumps(layout).encode() + source[end:]
        result = refresh.with_reviewed_weather_curve_colors(source)
        self.assertEqual(refresh._legacy_layout_assignment(result, "desktopLayout"), layout)
        self.assertEqual(mask_curve_colors(source), mask_curve_colors(result))


if __name__ == "__main__":
    unittest.main()
