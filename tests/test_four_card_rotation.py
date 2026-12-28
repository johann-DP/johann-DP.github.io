"""Scope and causality checks for the four new numerical cards inside the frozen site."""
from copy import deepcopy
from datetime import date, timedelta
import json
import re
from pathlib import Path
from statistics import median
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import four_card_rotation as rules
import validate_nerivane_site_state as site


class Stage3FourCardRotationTests(unittest.TestCase):
    pruning_path = rules.M12 / "assets/pruning-follow-data.js"

    def pruning_data(self):
        body = (ROOT / self.pruning_path).read_text()
        return json.loads(body.removeprefix("const pruningFollow = ").removesuffix(";\n"))

    def pruning_signature(self, value):
        data = b"const pruningFollow = " + json.dumps(value, ensure_ascii=False).encode() + b";\n"
        return rules.skeleton(self.pruning_path, data)

    def test_exact_rotation_list_and_frozen_programs(self):
        self.assertEqual(len(rules.ROTATING), 12)
        for name in ("wall-chronology.js", "wall-crack.js", "pruning-follow.js",
                     "forecast-impact.js", "factors-impact.js", "m12.js"):
            self.assertNotIn(rules.M12 / "assets" / name, rules.ROTATING)
        self.assertNotIn(rules.M12 / "assets/m12.css", rules.ROTATING)
        self.assertNotIn(Path("demonstrations/fissures.html"), rules.ROTATING)

    def test_only_the_processed_thumbnail_has_a_rotating_step2_fingerprint(self):
        path = rules.RESTART_THUMBNAIL
        sibling = path.with_name("retaining-wall-source-values.webp")
        with tempfile.TemporaryDirectory() as directory:
            copy = Path(directory) / "preview.webp"
            copy.write_bytes((ROOT / path).read_bytes())
            before = site._inventory(copy, str(path))
            sibling_before = site._inventory(copy, str(sibling))
            copy.write_bytes((ROOT / sibling).read_bytes())
            self.assertEqual(site._inventory(copy, str(path)), before)
            self.assertNotEqual(site._inventory(copy, str(sibling)), sibling_before)
            copy.write_bytes(b"invalid")
            with self.assertRaisesRegex(site.NerivaneSiteStateError,"COMPARATOR_THUMBNAIL_INVALID"):
                site._inventory(copy, str(path))

    def measurement_span(self, name, content):
        # Locate the approved field by its stable label. A value may occur in multiple slots.
        selectors = {
            "pruning": '<th scope="row">Fissure, relevés manuels</th><td>[^<]+</td><td>([^<]+)</td>',
            "forecast": ('<caption>Erreur absolue moyenne[^<]+</caption>(?:(?!</table>).)*?'
                         '<th scope="row">7 jours</th><td>[^<]+</td><td>([^<]+)</td>'),
            "wall-crack": '<p id="wall-order-plain">[^<]+<strong>([^<]+)</strong>',
        }
        matches = list(re.finditer(selectors[name].encode(), content, re.DOTALL))
        self.assertEqual(len(matches), 1, name)
        return matches[0].span(1)

    def test_plain_measurement_changes_retain_the_approved_structure(self):
        for name in ("pruning", "forecast", "wall-crack"):
            with self.subTest(page=name):
                path = rules.M12 / "pages" / (name + ".html")
                content = (ROOT / path).read_bytes()
                start, end = self.measurement_span(name, content)
                replacement = b"0,124" if content[start:end] == b"0,123" else b"0,123"
                modified = content[:start] + replacement + content[end:]
                self.assertNotEqual(modified, content)
                self.assertEqual(rules.skeleton(path, content), rules.skeleton(path, modified))

    def test_active_markup_urls_and_unrelated_text_remain_frozen(self):
        path = rules.M12 / "pages/pruning.html"
        content = (ROOT / path).read_bytes()
        start, end = self.measurement_span("pruning", content)
        for replacement in (b'<script>1</script>', b'<i>ok</i>', b'https://example.org'):
            with self.subTest(measurement_replacement=replacement), self.assertRaises(ValueError):
                rules.skeleton(path, content[:start] + replacement + content[end:])
        for old, new in ((b'forecast.html', b'other.html'), (b'width=device-width', b'width=800'),
                         ("Aller au contenu".encode(), b'Autre lien')):
            with self.subTest(frozen_text=old):
                modified = content.replace(old, new, 1)
                self.assertNotEqual(content, modified)
                with self.assertRaises(ValueError):
                    rules.skeleton(path, modified)

    def test_only_contracted_json_assignments_are_executable(self):
        path = rules.M12 / "assets/wall-series.js"
        document=(ROOT/path).read_bytes()
        rules.skeleton(path,document)
        with self.assertRaises(ValueError):
            rules.skeleton(path,document + b"\n/* extra program */\n")
        with self.assertRaises(ValueError):
            rules.skeleton(path,document.replace(b'const wallCrackSeries =',b'window.wallCrackSeries =',1))
        with self.assertRaises(ValueError):
            rules.skeleton(path,document.replace(b'{"wall":',b'{"other":',1))
        # Exercise the typed date in a controlled series, independent of the retained history.
        assignment, comparisons = document.split(b"\n", 1)
        prefix, payload = assignment.split(b" = ", 1)
        series = json.loads(payload[:-1])
        series["wall"] = [["2025-01-01", 1, [None] * 3, [None] * 3]]
        def with_series():
            return prefix + b" = " + json.dumps(series).encode() + b";\n" + comparisons
        self.assertEqual(rules.skeleton(path, document), rules.skeleton(path, with_series()))
        series["wall"][0][0] = "https://example.org"
        with self.assertRaises(ValueError):
            rules.skeleton(path, with_series())

    def test_factors_descriptions_and_method_names_cannot_rotate(self):
        path = rules.M12/"data/factors-readable.json"
        value=json.loads((ROOT/path).read_bytes())
        value["provenance"]="other"
        with self.assertRaises(ValueError):
            rules.skeleton(path,json.dumps(value).encode())
        path=rules.M12/"data/factors-wall.json"
        source=(ROOT/path).read_bytes()
        value=json.loads(source)
        value["models"]["ridge"]["7"]["base_mae_mm"]+=.01
        self.assertEqual(rules.skeleton(path,source),rules.skeleton(path,json.dumps(value).encode()))
        value["unit"]="other"
        self.assertNotEqual(rules.skeleton(path,source),rules.skeleton(path,json.dumps(value).encode()))

    def test_webp_geometry_and_trailing_content_are_protected(self):
        p=next(iter(sorted(rules.THUMBS)))
        data=(ROOT/p).read_bytes()
        rules.skeleton(p,data)
        for v in (data[:-1], data+b'<html>', data[:26]+b'\x00\x00'+data[28:]):
            with self.assertRaises(ValueError):
                rules.skeleton(p,v)

    def test_frozen_window_and_recent_sensitivity_use_the_same_restart_zero(self):
        v = self.pruning_data()
        anchor = v["anchor"]
        rows = [r for r in v["wall"] if anchor["start"] <= r["date"] <= anchor["end"]]
        dates = [(date(2026, 11, 28) + timedelta(days=i)).isoformat() for i in range(29)]
        dates.remove("2026-12-17")
        self.assertEqual([r["date"] for r in rows], dates)
        self.assertEqual(anchor["n"], 28)
        self.assertTrue(all(r["reason"] is None and r["native"] is None for r in rows))
        variants = anchor["sensitivity"]
        self.assertEqual(set(variants), {"hour", "day", "week", "phase", "local", "short"})
        for key, (n, _, _) in variants.items():
            self.assertEqual(n, 9 if key == "short" else 28)
        recent = rows[-9:]
        self.assertEqual(recent[0]["date"], "2026-12-18")
        for i, series in enumerate(("raw", "corrected"), 1):
            self.assertAlmostEqual(median(r[series] for r in rows), 0)
            self.assertAlmostEqual(recent[0][series], -variants["hour"][i])
            self.assertAlmostEqual(median(r[series] for r in recent) - recent[0][series],
                                   variants["short"][i])

    def test_reference_cannot_be_removed_recomputed_or_replaced(self):
        original = self.pruning_data()
        for path in (self.pruning_path, rules.M12 / "pages/pruning.html"):
            self.assertEqual(rules.skeleton(path, (ROOT / path).read_bytes()),
                             b"REVIEWED_PRUNING_HOURLY28_V1")
        for field in ("anchor", "base_crack", "capture", "origin"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.pruning_signature(dict(original, **{field: None}))
        for mode in ("missing", "locked_fallback", "provisional", "provisional_fallback"):
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                self.pruning_signature(dict(original, mode=mode))
        with self.assertRaises(ValueError):
            self.pruning_signature(dict(original, anchor=dict(start="2026-11-30", end="2026-12-27", n=28)))
        with self.assertRaises(ValueError):
            self.pruning_signature(dict(original, base_crack=dict(date="2026-12-27", mm=30.78)))
        with self.assertRaises(ValueError):
            self.pruning_signature(dict(original, forecast=original["forecast"][:-1]))
        for method in original["anchor"]["sensitivity"]:
            v = deepcopy(original)
            v["anchor"]["sensitivity"][method][2] += 0.000001
            with self.subTest(method=method), self.assertRaises(ValueError):
                self.pruning_signature(v)
        for field in ("lo", "mm", "hi"):
            v = deepcopy(original)
            v["forecast"][0][field] += 0.001
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.pruning_signature(v)
        for day in ("2026-11-28", "2026-12-18", "2026-12-26"):
            v = deepcopy(original)
            next(r for r in v["wall"] if r["date"] == day)["raw"] += 0.01
            with self.subTest(day=day), self.assertRaises(ValueError):
                self.pruning_signature(v)

    def test_confirmed_january_observations_keep_the_frozen_reference(self):
        v = self.pruning_data()
        initial = self.pruning_signature(v)
        baseline = v["base_crack"]
        predicted = v["forecast"][0]["mm"]
        visit = dict(date="2027-01-03", measured=30.8, predicted=predicted,
                     difference=30.8 - predicted, change=30.8 - baseline["mm"])
        later = dict(date="2027-01-31", measured=30.8, predicted=None,
                     difference=None, change=visit["change"])
        # These January visits form a self-contained scenario even after real visits are published.
        for row in v["forecast"]:
            row.update(observed=None, diff=None)
        v["forecast"][0].update(observed=visit["measured"], diff=visit["difference"])
        milestones = [
            dict(date=day, horizon=horizon, nearby=None, change=None, difference=None,
                 measured=None, predicted=None, wall=None, wall_status="pending")
            for day, horizon in (("2027-01-05", 7), ("2027-01-12", 14),
                                 ("2027-01-26", 28), ("2027-03-23", 84))
        ]
        milestones[2]["nearby"] = dict(**later, delay=5)
        v.update(
            actual=dict(start="2026-12-28", end="2026-12-29", nature="Essai local",
                        continuity="unchanged"),
            awaiting_confirmation=False,
            crack=[dict(date=baseline["date"], value_mm=baseline["mm"]),
                   *(dict(date=r["date"], value_mm=r["measured"]) for r in (visit, later))],
            cutoff="2027-01-31", first=[visit, later],
            latest_pre=baseline, left="2026-09-04", milestones=milestones, mode="locked",
            post_count=2, post_visits=[visit, later],
            right="2027-03-23", scheduled=["2026-12-28", "2026-12-29"],
            slopes=dict(before=dict(n=0, value=None), after=dict(n=2, value=0.0)),
            wall=[r for r in v["wall"] if r["date"] <= "2026-12-26"],
            wall_through="2026-12-26",
        )
        for continuity, status in (("unchanged","scored"), ("changed","continuity"),
                                   ("unknown","continuity")):
            v["actual"]["continuity"] = continuity
            for milestone in v["milestones"][:3]:
                milestone.update(wall_status=status, wall=(
                    {"days":6, "raw":0.1, "corrected":0.05} if status=="scored" else None))
            v["milestones"][-1]["wall_status"] = "pending"
            self.assertEqual(initial, self.pruning_signature(v), status)
        with self.assertRaises(ValueError):
            self.pruning_signature(dict(v, mode="missing", anchor=None, base_crack=None,
                                        capture=None, origin=None, forecast=[]))
        v["actual"]["private_source"] = "private"
        with self.assertRaises(ValueError):
            rules.pruning(v)

    def test_local_comparison_is_separate_from_scored_values(self):
        data = self.pruning_data()
        row = dict(date="2027-01-02", raw=None, corrected=None, native=[0.6, 0.4],
                   reason="continuity", local=[0.1, -0.02], local_start="2027-01-01")
        data["wall"] = [r for r in data["wall"] if r["date"] < row["date"]] + [row]
        data["wall_through"] = row["date"]
        rules.pruning(data)
        row["raw"] = 0.1
        with self.assertRaises(ValueError):
            rules.pruning(data)
        row["raw"] = None
        row["local_start"] = "2099-01-01"
        with self.assertRaises(ValueError):
            rules.pruning(data)

    def test_full_snapshot_has_expected_hash(self):
        self.assertEqual(site.protected_snapshot_sha256(ROOT),
                         site.DEFAULT_BASELINE["protected_snapshot_sha256"])

if __name__ == "__main__":
    unittest.main()
