"""Scope and causality checks for the four new numerical cards inside the frozen site."""
import json
import re
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import four_card_rotation as rules
import validate_nerivane_site_state as site


class Stage3FourCardRotationTests(unittest.TestCase):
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

    def test_confirmed_january_observations_with_or_without_a_reference(self):
        path = rules.M12 / "assets/pruning-follow-data.js"
        initial = (ROOT / path).read_bytes()
        visit = dict(date="2027-01-03", measured=30.8, predicted=30.785,
                     difference=0.015, change=0.030)
        later = dict(date="2027-01-31", measured=30.8, predicted=None,
                     difference=None, change=0.030)
        # These January visits form a self-contained scenario even after real visits are published.
        baseline = dict(date="2026-12-27", mm=30.77)
        anchor = dict(start="2026-11-30", end="2026-12-27", n=28)
        milestones = [
            dict(date=day, horizon=horizon, nearby=None, change=None, difference=None,
                 measured=None, predicted=None, wall=None, wall_status="pending")
            for day, horizon in (("2027-01-05", 7), ("2027-01-12", 14),
                                 ("2027-01-26", 28), ("2027-03-23", 84))
        ]
        milestones[2]["nearby"] = dict(**later, delay=5)
        v = dict(
            actual=dict(start="2026-12-28", end="2026-12-29", nature="Essai local",
                        continuity="unchanged"),
            anchor=anchor, awaiting_confirmation=False, base_crack=baseline,
            beta=-0.14795608018181153, capture="2026-12-27T12:05:00+00:00",
            crack=[dict(date=baseline["date"], value_mm=baseline["mm"]),
                   *(dict(date=r["date"], value_mm=r["measured"]) for r in (visit, later))],
            cutoff="2027-01-31", first=[visit, later],
            forecast=[dict(date=visit["date"], mm=visit["predicted"], diff=visit["difference"],
                           observed=visit["measured"], lo=None, hi=None)],
            latest_pre=baseline, left="2026-09-04", milestones=milestones, mode="locked",
            origin="2026-12-27T12:00:00+00:00", post_count=2, post_visits=[visit, later],
            right="2027-03-23", scheduled=["2026-12-28", "2026-12-29"],
            slopes=dict(before=dict(n=0, value=None), after=dict(n=2, value=0.0)),
            wall=[], wall_through=None,
        )
        for continuity, status, mode in (("unchanged","scored","locked"),
                                         ("changed","continuity","locked"),
                                         ("unknown","no_anchor","missing")):
            v["actual"]["continuity"] = continuity
            v["mode"] = mode
            for milestone in v["milestones"][:3]:
                milestone.update(wall_status=status, wall=(
                    {"days":6, "raw":0.1, "corrected":0.05} if status=="scored" else None))
            v["milestones"][-1]["wall_status"] = "pending"
            if mode=="missing":
                v.update(anchor=None,base_crack=None,capture=None,origin=None,forecast=[])
                for row in [visit,later,v["milestones"][2]["nearby"]]:
                    row.update(change=None,predicted=None,difference=None)
            data = b"const pruningFollow = "+json.dumps(v,ensure_ascii=False).encode()+b";\n"
            self.assertEqual(rules.skeleton(path,initial),rules.skeleton(path,data),status)
        v["actual"]["private_source"] = "private"
        with self.assertRaises(ValueError):
            rules.pruning(v)

    def test_local_comparison_is_separate_from_scored_values(self):
        body = (ROOT / rules.M12 / "assets/pruning-follow-data.js").read_text()
        data = json.loads(body.removeprefix("const pruningFollow = ").removesuffix(";\n"))
        row = data["wall"][-1]
        row.update(raw=None, corrected=None, native=[0.6, 0.4], reason="continuity",
                   local=[0.1, -0.02], local_start=data["wall"][-2]["date"])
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
