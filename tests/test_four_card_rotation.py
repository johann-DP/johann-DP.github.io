"""Scope and causality checks for the four new numerical cards inside the frozen site."""
import json
from pathlib import Path
import sys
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

    def test_plain_measurement_changes_retain_the_approved_structure(self):
        for name, old, updated in (("pruning","0,015","0,016"),
                                   ("forecast","30,77 mm","30,78 mm"),
                                   ("wall-crack","30,14","30,16")):
            path = rules.M12 / "pages" / (name + ".html")
            content = (ROOT / path).read_bytes()
            new = content.replace(old.encode(), updated.encode(), 1)
            self.assertNotEqual(new,content)
            self.assertEqual(rules.skeleton(path,content),rules.skeleton(path,new))

    def test_active_markup_urls_and_unrelated_text_remain_frozen(self):
        path = rules.M12/"pages/pruning.html"
        content = (ROOT/path).read_bytes()
        for old,new in ((b'0,015',b'<script>1</script>'),
                        (b'0,015',b'<i>ok</i>'),(b'0,015',b'https://example.org'),
                        (b'forecast.html',b'other.html'),(b'width=device-width',b'width=800'),
                        ("Aller au contenu".encode(),b'Autre lien')):
            modified = content.replace(old,new,1)
            self.assertNotEqual(content,modified)
            with self.assertRaises(ValueError):
                rules.skeleton(path,modified)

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
        with self.assertRaises(ValueError):
            rules.skeleton(path,document.replace(b'"2025-03-17"',b'"https://example.org"',1))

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
        v = json.loads(initial.split(b" = ", 1)[1][:-2])
        visit = dict(date="2027-01-03", measured=30.8, predicted=30.785,
                     difference=0.015, change=0.030)
        later = dict(date="2027-01-31", measured=30.8, predicted=None,
                     difference=None, change=0.030)
        v.update(actual=dict(start="2026-12-28",end="2026-12-29",nature="Essai local",
                             continuity="unchanged"), cutoff="2027-01-31",
                 mode="locked", first=[visit,later],post_visits=[visit,later],post_count=2)
        v["crack"].extend(dict(date=r["date"],value_mm=r["measured"]) for r in v["post_visits"])
        v["milestones"][2]["nearby"] = dict(**later,delay=5)
        for milestone in v["milestones"]:
            milestone["change"] = None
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

    def test_full_snapshot_has_expected_hash(self):
        self.assertEqual(site.protected_snapshot_sha256(ROOT),
                         site.DEFAULT_BASELINE["protected_snapshot_sha256"])

if __name__ == "__main__":
    unittest.main()
