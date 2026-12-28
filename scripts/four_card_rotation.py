"""Closed rotations for the Stage 3 wall, forecast, pruning and factors cards.

A page must be the approved first edition, or use the unchanged static byte spans of
its ongoing template. Only the result slots between those spans may change. The DOM
tags and links inside each such slot have a separate reviewed fingerprint.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import struct
from datetime import date, datetime
from pathlib import PurePosixPath

M12 = PurePosixPath("assets/analyses/demo-2/m12")
RESTART_THUMBNAIL = PurePosixPath("assets/img/demo-2-thumbnails/retaining-wall-processed.webp")
THUMBS = {PurePosixPath("assets/img/demo-2-thumbnails") / (name + ".webp")
          for name in ("tested-factors", "recent-crack-forecasts", "pruning-follow-up", "wall-crack")}
PAGES = {M12/"pages"/(name+".html") for name in ("factors", "forecast", "pruning", "wall-crack")}
DATA = {M12/"data"/(name+".json") for name in ("factors-wall", "factors-readable")}
SCRIPTS = {M12/"assets"/(name+".js") for name in ("wall-series", "pruning-follow-data")}
ROTATING = PAGES | DATA | SCRIPTS | THUMBS
# wall-crack.js and wall-chronology.js only read these datasets. Their original bytes
# remain inside the regular tree hash, just like every other stylesheet and program.

def require(test):
    if not test:
        raise ValueError("Invalid reviewed Stage 3 rotation")

def sha(data):
    return hashlib.sha256(data).hexdigest()

APPROVED_PAGES = {'factors': '9cda9649e1ba8824fcbfffd0c94174b27dc0107b897c6bb01c3c9c3afc72fa3f',
 'forecast': 'a0b4ac05a983440ca2a3a3322b735198e1431a5919a60fa86da0a6efb88596d5',
 'pruning': 'f7cbd0ae42fc131b0286920aa24d6196c710c60dbec767a78a2c4b47002fc5a8',
 'wall-crack': 'cccb55a0ab9e4d7a563a8a697a7478701a31fc3560861e5ef0dffa13f7e95629'}

# Exact editions of 7, 13, 20 and 27 December 2026. Preserve their historical
# inventory, but never let a rollback match the new protected site fingerprint.
ARCHIVED_PRUNING = {
    M12 / "pages/pruning.html": {
        APPROVED_PAGES["pruning"],
        "418d24229ddf84f66cd7401ed2dc86e2729ea98f6020c155382fd106f1fa87b5",
        "0182b629a6e715f6408688dfccb4fe27af25bd5a7568629ca16f66095d65e834",
        "13f4bfc0796ebeec1bed623846154ab70773d83d286a547657b33ad4b1f3813f",
    },
    M12 / "assets/pruning-follow-data.js": {
        "fc429a65730a96beb3cb7a393ed7eb8402bc728031a1cf5b7f5526627da46179",
        "a86d0b0865aabb818ef6ceef159c23736de85af8f3ef20435fdf3830d4020da9",
        "fcfd9328b4f7fc01ead48023872ed3fe732f2e1e9e53f6f3f44f1f5d12b24521",
        "eda1f5749a788fe0a63a638d9881c3729a48dfbd88e8ce44c3157ee871dab47e",
    },
}
# (fixed prefix, full byte length, fixed SHA-256, next result slot, markup hash).
PAGE_SPANS = {
    'factors': [
        ('<!doctype html>\n', 1342, '472994311d9f2847052498d13dac9036dbcb858bfa9203f3f570a758f5ca593d', 'factor_intro', 'd29b42fd621e507639fa4d566fe394795f254aae062370cfbef710f092666d7e'),
        ('</p><div class="', 71, '27c4ce07d7275de92851be8989f4b3a6a72545197677caeb273fe37db88f4580', 'factor_count', None),
        ('</strong><span>c', 72, 'c9ea35a63feb120dd83542bd788539b14d6f681b2f790f529b64a5b9dd892dce', 'factor_limits', None),
        ('</small></div><d', 62, '6ca827f214b1e584aff6f970e6275d18e2089f697343870af31742f1cbb26ded', 'factor_targets', None),
        ('</strong><span>m', 174, 'aa01fac8cc39ab17e1d2dc55650abec2359a2e8753891d7bfcdee63c12440bae', 'factor_p', None),
        ('</strong><span>p', 51, 'e6c7781518ca88baef6117d2380b772b37b4dc87ee6dfd2ef7b3da7134e185d1', 'factor_global_label', None),
        ('</small></div></', 1243, '73171cfe0bfea57b557eb290fb0b484ae90e4279935cd039b338ca27266dcadb', 'factor_pmeaning', None),
        ('</p><p id="facto', 31, '433755cafd960d9cdbfda7a22c9ac5beb132e63a0a6f5c9ef0df4fc602e4011b', 'factor_result_text', None),
        ('</p><p>', 7, '5bb453ee5acaf41122acb9e8e54d3efd5055596750d89a70cc76188f52c30a0a', 'global_conclusion', None),
        ('</p></aside>\n<se', 540, '55812f9984a56b4f24a9ec05702eb746383b35e866d41c6ea6a55592f31131d8', 'raccord_summary', None),
        ('</p>\n<details cl', 467, '102688eb2946d6a3163373d2abbac4d8d87bd2a387d01ac47dc3b8d97a1c670e', 'raccord_rows', 'e0b4f57cba5e35563cbfc5351a86c0b4cd205cc195029ecb9ff659ad21f40b55'),
        ('</tbody></table>', 26, '1b34d7a4e0917e09f630f3528f912efcdc20e8bac9437aae0cd425647d65925e', 'raccord_support', None),
        ('</p>\n<p>', 8, '8e76665cff3c784ebba1b011879f0b4acbd499d4f61e700be8c4ee992b7746bc', 'raccord_ols', None),
        ('</p>\n<p>Les deux', 1308, 'fd44588a52c85cf21952801aa52ed948170b116c47955df88e13f792a01f4769', 'factor_support_text', None),
        ('</span></p><div ', 3205, '5dc65f90a67f649de1dbf0b1ad9ed332f2bfa13a393af519036e61f88ef531dc', 'joint_summary', None),
        ('</p><h3>Toutes l', 270, '835d79d604ba9ee36f5ab5abf323104ce715d915702eff118a73c7d1f5ca1a79', 'factor_date', None),
        ('</span> <a href=', 2835, '45073b7095fc3209fe1b04d02ad61c050fe63ee1a2dd8432a91eeb13b13ba411', None, None),
    ],
    'forecast': [
        ('<!doctype html>\n', 1261, '09eb61e39c361fe46cad9ad211b5dde6a4ea27cefe833489cec7f2d12d78c17c', 'forecast_fresh', None),
        ('</p>\n  <p class=', 108, '7f223e4b06e07c20fbc2410c9dc0d742da88f2bb779b59f5186557edf9d369ec', 'forecast_intro', None),
        (' La dernière me', 138, 'd302330e4b2f8d17a38d216da462af285613369a5b0664b9162bd58493e8dbf2', 'last_date', None),
        ('</strong><span>d', 55, '1c16effb5121d7ad0d8c0b69de8438cd1ee4c9d25347a59912d991cdbfe38174', 'last_mm', None),
        (' mm</small></div', 69, '87fd5e4f62767cb0d0359812e9e2b4d20e500ab74508bf07aa23ea88838b0c27', 'issue_targets', None),
        ('</strong><span>', 91, '67901da93af5dd3cdc609b7759533c7a1b5754d2898e1f41188b3e88f982ceca', 'issue_caption', None),
        ('</small></div>\n ', 2491, '09fa47c508c6b6d0a7a7297c0cdb7819e08926b8b7b4d7bafaaa86a6ac366338', 'archive_counts', None),
        ('</p>\n    <div cl', 513, '29ff2fdbbaa9a817f24d2801a4826f08136de83ffdcc39836f1fadb57134aec0', 'archive_rows', 'e42e098a27ccf9d369f903da61f3d8ebab59ab73a235a935e5959a622c701c5a'),
        ('</tbody>\n      <', 42, '650a269a87c7ca86f5559709f7b4a88f0f0ac4d4d7c0bf4979b494e14fde5166', 'archive_comparison', None),
        ('</p>\n  </section', 993, '26323fa472dc05b65d861a7fd122a5354284c8e6af540e2afa82913c97b9fe2c', 'historical_support', None),
        ('</p>\n  </section', 786, 'c4028e81c6b7b4f16d3bf3c51e4998cedaca66afe65e119017eaa342606a2c3b', 'last_date', None),
        (' · prévision d', 395, '25078c026c87ad66161ee547f0e3feef166a224a39873e9c16d3dd1fccfae54a', 'forecast_rows', 'fc5ea438014b8e7081f589f0fccbe83d8b1af44cd938883036ab236c9d23a628'),
        ('</tbody></table>', 704, '705a863e7a853deda884992eb2c4a0e095f7f216946659b8d3c500b942934429', 'memory_sensitivity', None),
        ('</p>\n    <h3>Pou', 1002, 'ae1ff8e51c30f5bca9e302421e79ce0c4ed2a1197ae851c723b2081b3776873d', 'measurement_support', None),
        ('</p>\n    <p>Les ', 2406, '501f6312e83020c32509dfce6da85416d34574bd1f7f1b389c92e59e22f84152', None, None),
    ],
    'pruning': [
        ('<!doctype html><', 1319, '15cb94f648ee373db9981d06d537211d4be2ff32b242daa853402b025b9593bb', 'pruning_header', 'd29b42fd621e507639fa4d566fe394795f254aae062370cfbef710f092666d7e'),
        ('</p>\n<div class=', 4556, '32095c83fac3ac9c87d9494f9572493ada8334839a0f785d52b3ed7b7edd9bbe', 'background_all', None),
        (' comparaisons</t', 100, '61bcce9461b3fffe15759dfb95096ff7cc99df2ff03e9b8b8d10715a1ec5e322', 'background_winter', None),
        (' comparaisons</t', 38, '8adccad2939877f5eaf4c12a898dc6a6772dfbc6300c91b058dc836c95b2f209', 'background_rows', '03c9d0c57d9abdca6420d0cf6802ab226e0379ad4d4d4653e63a4d66301f9d4e'),
        ('</tbody></table>', 26, '1b34d7a4e0917e09f630f3528f912efcdc20e8bac9437aae0cd425647d65925e', 'background_text', None),
        ('</p></div></deta', 4513, 'de9e49de004a2816d48a3bef85e1ffa94c48f795f2c071c32a4830195fd99d8b', None, None),
    ],
    'wall-crack': [
        ('<!doctype html>\n', 1417, '21215aa81f66d731a9cb2d4d8a020787cccc95798e2b8030097a23ea4174abfa', 'date_status', None),
        ('</p>\n  <p class=', 26, '604632bbe708c7b207c4a5039ba40889020bf405c0c74bcec891fb42ee8d05ce', 'insight', 'd29b42fd621e507639fa4d566fe394795f254aae062370cfbef710f092666d7e'),
        ('</p>\n  <div clas', 61, '85683f420c80d805d1c67e6626ec953499e6c37316143dddcd9652cef8e42359', 'manual_n', None),
        ('</strong><span>r', 62, 'e8f7c7b581444bcccdecedcd39f5fa198a8923cbf6e8b19f0cb6d0c4d7f2e452', 'manual_span', None),
        ('</small></div>\n ', 47, 'a7310ada7a4443a8f82aadfbea6d094e38c251a802e004ef22611e2d898139b8', 'matched_n', None),
        (' jours</strong><', 73, 'fbc6a8542fe742d72a87e8d5b4a6cc86a58505057f634fa74aa80cd25b1f0f4b', 'daily_n', None),
        (' journées compl', 29, '4670c8161c121ebf52c7bf633cfe4724011492612a2eca2482e2bcb84c49e936', 'sensor_month', None),
        ('</small></div>\n ', 47, 'a7310ada7a4443a8f82aadfbea6d094e38c251a802e004ef22611e2d898139b8', 'blocks', None),
        (' périodes</stro', 1813, '8c69943ad64a773511ebf34dcdd1499741920a815496e4f793841aaca121c87c', 'overview', '22224cabd4b7a99caf843f2ce2c05baf2974525746fe30d64835bdb2ca8182a4'),
        ('</p>\n  </section', 583, '1797d3175eeab4f838f721dfea601ec70be8ee2ee22490b77a7f0bb71cf4d097', 'order_plain', '22224cabd4b7a99caf843f2ce2c05baf2974525746fe30d64835bdb2ca8182a4'),
        ('</p>\n    <p id="', 44, '592170049f4a0b679f371fa9a1bbb61c86f7d6cd570e2aeb6d423f2293d2fe90', 'order_seasonal', '22224cabd4b7a99caf843f2ce2c05baf2974525746fe30d64835bdb2ca8182a4'),
        ('</p>\n    <p>', 12, '797d7bea34c2f0222a29c03b8abdef5850629f2efaccbff49d58ed991bbb3ddd', 'order_support', None),
        ('</p>\n  </section', 191, 'f6bdb46ebeef5e5aa7a477abdf3277997aca475cfc14218d59cb0252d8843e5c', 'alerts', None),
        ('</p>\n    <p>', 12, '797d7bea34c2f0222a29c03b8abdef5850629f2efaccbff49d58ed991bbb3ddd', 'pairs', '22224cabd4b7a99caf843f2ce2c05baf2974525746fe30d64835bdb2ca8182a4'),
        ('</p>\n    <detail', 74, 'a88a811ea5937f4e843e69924582aefae4419af53ab28ef5ba5ebc94bc471bae', 'pairs_title', None),
        ('</summary>\n     ', 55, 'b378fa9d45cdf50162ae3cab9d6604c4375223f14b8d15afd94a3036e844f509', 'pair_support', None),
        ('</p>\n        <di', 52, '450734d6d79133ce9a66559fd3bec3bb0743eb625af61d3105adfe2ab24408a2', 'pair_transform', None),
        ('</p>\n      </div', 137, 'f10bd5065674aa51dff06d5a595e73972f1df11d3cdeb539e591b84055ee9236', 'takeaway', None),
        ('</div>\n  <sectio', 1344, '31d453ebac1ee0465faacb921b8cf993580adc5df75ca148acb01cd4998b87f1', 'beta', None),
        (' mm/°C. La temp', 871, 'e198db8316c88115e5a5639a0c121e95905d35bdbcac5899bc22a205f6bc48dd', 'simultaneous', None),
        ('</p>\n      <h3>T', 519, 'f4b935f81e2e1e345d72d04496f1a06690221960d0b68d6f8b6532221ced89e5', 'alert_detail', None),
        ('</p>\n      <p>', 14, '0de05da2e6dafe7befaabb9034870839de7e3af81d895e8009c20373a390b7e8', 'trials', 'e91450f85041c89a27ccbbd8fa36431e1b3e91e5443194c967fbfed38acfdfe9'),
        ('</p>\n      <p cl', 228, '95e7163e343d80a07b88bf9202896014d48a73d662bb157ed4addb4000a295fd', 'sensor_month', None),
        (', lorsque les de', 1821, '4bea182a7911dc57e75a561c287e3f18549bad014c1dbe2ccb9df1aa059f6a1d', None, None),
    ],
}

def validate_page(name, payload):
    if sha(payload) == APPROVED_PAGES[name]:
        return
    require(len(payload) <= 256_000)
    end = 0
    prev = None
    for hint, size, digest, slot, markup in PAGE_SPANS[name]:
        prefix = hint.encode()
        require(bool(prefix))
        at = payload.find(prefix, end)
        while at >= 0 and sha(payload[at:at + size]) != digest:
            at = payload.find(prefix, at + 1)
        require(at >= 0)
        if prev is None:
            require(at == 0)
        else:
            field, tag_hash = prev
            data = payload[end:at]
            require(len(data) <= 32_000 and b"\x00" not in data)
            tags = re.findall(rb"<[^>]+>", data)
            require((sha(b"\0".join(tags)) if tags else None) == tag_hash)
            text = re.sub(rb"<[^>]+>", b"", data).decode()
            require(not re.search(r"[<>]|(?:https?://|javascript:|data:)", text, re.I))
            if field.endswith("_rows"):
                # Numeric table cells cannot acquire links or executable attributes.
                for cell in re.findall(rb"<td(?: data-numeric=\"true\")?>([^<]*)</td>", data):
                    require(re.fullmatch(r"[0-9 ,.+−–-]+(?:sur [0-9]+)?|indisponible", cell.decode()))
        end, prev = at + size, (slot, markup)
    require(end == len(payload))

def json_data(data):
    def pairs(items):
        d = dict(items)
        require(len(d) == len(items))
        return d
    return json.loads(data, object_pairs_hook=pairs, parse_constant=lambda _: require(False))

def keys(v, allowed):
    require(type(v) is dict and set(v) == set(allowed.split()))

def num(x):
    require(type(x) in (float, int) and math.isfinite(x))

def optional(fn, val):
    if val is not None:
        fn(val)

def count(x):
    require(type(x) is int and x >= 0)

def day(x):
    require(type(x) is str and date.fromisoformat(x).isoformat() == x)

def stamp(x):
    require(type(x) is str and datetime.fromisoformat(x).tzinfo is not None)

def size(row, n):
    require(type(row) is list and len(row) == n)

def wall(a, b):
    keys(a, "wall crack")
    keys(b, "timings pairs")
    for d, block, raw, corrected in a["wall"]:
        day(d); count(block)
        for vector in (raw, corrected):
            size(vector, 3)
            for x in vector: optional(num, x)
    for d, measured, segment, level in a["crack"]:
        day(d); optional(num, measured); count(segment); optional(num, level)
    for key in ("wall", "crack"):
        dates = [r[0] for r in a[key]]
        require(dates == sorted(set(dates)))
    require([r["days"] for r in b["timings"]] == [28, 91, 182])
    for result in b["timings"]:
        keys(result, "days n disjoint plain seasonal")
        count(result["n"]); count(result["disjoint"])
        for attr in ("plain", "seasonal"):
            size(result[attr], 2)
            for row in result[attr]:
                size(row, 3)
                for x in row: optional(num, x)
    for pair in b["pairs"]:
        size(pair, 2)
        for row in pair:
            size(row, 3); day(row[0]); day(row[1]); num(row[2])

def factors_wall(v):
    keys(v,"date unit target reference models_key variants_key methods_key mae_mm gain_mm models")
    day(v["date"])
    keys(v["models"],"ridge ols")
    methods="dummy day week phase local local7"
    for results in v["models"].values():
        keys(results, "7 28 91")
        for r in results.values():
            count(r["n"]); count(r["eligible"])
            if not r["n"]:
                keys(r, "eligible n")
                continue
            keys(r,"eligible n base_mae_mm n_disjoint n_crossing first last variants")
            num(r["base_mae_mm"]); count(r["n_disjoint"]); count(r["n_crossing"])
            day(r["first"]); day(r["last"])
            keys(r["variants"],"corrected raw")
            for m in r["variants"].values():
                keys(m,methods)
                for score in m.values():
                    keys(score,"mae_mm gain_mm halves"); num(score["mae_mm"]); num(score["gain_mm"])
                    size(score["halves"],2)
                    for x in score["halves"]: optional(num,x)
    # The dictionary of units, methods, model identities and explanations stays immutable.
    fixed = {k:v[k] for k in v if k not in ("models","date")}
    return json.dumps(fixed, ensure_ascii=False, sort_keys=True).encode()

def _freeze_pruning_references(v):
    """Dates, offsets, daily values and pre-work forecast are not rotating fields."""
    def fingerprint(value):
        return sha(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())

    anchor = v["anchor"]
    require(fingerprint(anchor) == "c34f01dcf24d419ef524427ed13d41318849645ae8c579c6e5200cd5071322bd")
    require(v["cutoff"] >= "2026-12-27")
    dates = [r["date"] for r in v["wall"]]
    require(dates == sorted(set(dates)))
    reference = [r for r in v["wall"] if anchor["start"] <= r["date"] <= anchor["end"]]
    require(fingerprint(reference) == "befef3dca232b8b984244e01ac8538e02d52f5ac36ed874c058ea79dbf086338")
    # Only observations and deviations may be added to the three forecasts.
    issue = {k: v[k] for k in ("base_crack", "capture", "origin")}
    issue["forecast"] = [{k: row[k] for k in ("date", "mm", "lo", "hi")} for row in v["forecast"]]
    require(fingerprint(issue) == "7283b5769d3bfeb773237d508d6bf55757025c1e783ead7b3be0f8992dff5eea")

def pruning(v):
    keys(v, "actual anchor awaiting_confirmation base_crack beta capture crack cutoff first forecast "
         "latest_pre left milestones mode origin post_count post_visits right scheduled slopes wall wall_through")
    require(type(v["awaiting_confirmation"]) is bool)
    for k in ("cutoff","left","right"): day(v[k])
    optional(day,v["wall_through"]); optional(stamp,v["origin"]); optional(stamp,v["capture"])
    size(v["scheduled"],2); day(v["scheduled"][0]); day(v["scheduled"][1])
    require(v["beta"] == -0.14795608018181153)
    require(v["mode"] == "locked")
    if v["actual"] is not None:
        actual=v["actual"]; keys(actual,"start end nature continuity"); day(actual["start"]); day(actual["end"])
        require(actual["continuity"] in ("unchanged","unknown","changed"))
        nature=actual["nature"]
        require(type(nature) is str and 0 < len(nature) <= 2000 and not re.search(r"[<>\x00]|[a-z]+://",nature,re.I))
    for k in ("base_crack","latest_pre"):
        if v[k] is not None:
            keys(v[k],"date mm"); day(v[k]["date"]); num(v[k]["mm"])
    for r in v["crack"]:
        keys(r,"date value_mm"); day(r["date"]); num(r["value_mm"])
    for r in v["wall"]:
        local_period = "local" in r
        keys(r,"date raw corrected native reason" + (" local local_start" if local_period else ""))
        day(r["date"])
        optional(num,r["raw"]); optional(num,r["corrected"])
        require(r["reason"] in (None,"awaiting","continuity","work"))
        if r["native"] is not None:
            size(r["native"],2); num(r["native"][0]); optional(num,r["native"][1])
        if local_period:
            day(r["local_start"]); size(r["local"],2)
            num(r["local"][0]); optional(num,r["local"][1])
            require(r["local_start"] <= r["date"] and r["reason"] == "continuity")
            require(r["native"] is not None and r["raw"] is None and r["corrected"] is None)
    for r in v["forecast"]:
        keys(r,"date diff hi lo mm observed"); day(r["date"]); num(r["mm"])
        for k in ("diff","hi","lo","observed"): optional(num,r[k])
    _freeze_pruning_references(v)
    def visit(r):
        keys(r,"date measured predicted difference change"); day(r["date"])
        for k in ("measured","predicted","difference","change"): optional(num,r[k])
    for r in v["post_visits"]: visit(r)
    count(v["post_count"])
    require(v["first"] == v["post_visits"][:4] and v["post_count"] == len(v["post_visits"]))
    keys(v["slopes"],"before after")
    for r in v["slopes"].values():
        if "first" in r:
            keys(r,"first last complete n value")
            optional(day,r["first"]);optional(day,r["last"]);require(type(r["complete"]) is bool)
        else: keys(r,"n value")
        count(r["n"]);optional(num,r["value"])
    require([r["horizon"] for r in v["milestones"]]==[7,14,28,84])
    for r in v["milestones"]:
        keys(r,"date difference horizon measured nearby predicted wall wall_status" + (" change" if v["actual"] else ""))
        day(r["date"])
        for k in ("change","difference","measured","predicted"): optional(num,r.get(k))
        require(r["wall_status"] in ("planned","pending","no_anchor","continuity","insufficient","scored"))
        if r["nearby"] is not None:
            n=dict(r["nearby"]);count(n.pop("delay"));visit(n)
        if r["wall"] is not None:
            s=r["wall"];keys(s,"days raw corrected");count(s["days"]);num(s["raw"]);num(s["corrected"])

def readable(v):
    import refresh_demo2_stage3_data as stage3
    d=date.fromisoformat(v["analysis_cutoff"])
    month="janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()[d.month-1]
    require(v["provenance"]=="Comparaisons chronologiques des facteurs et variations de fissure mesurées "
                              f"jusqu’au {d.day} {month} {d.year}.")
    limits=[c["simultaneous_95_mm"] for c in v["contrasts"] if c["simultaneous_95_mm"]["status"]=="ESTIMABLE"]
    crosses=sum(c["lower"]<=0<=c["upper"] for c in limits)
    require(v["limitations"][0]==f"{len(limits)} plages simultanées sont calculables, dont {crosses} contiennent "
                                 f"zéro. Pour {len(v['contrasts'])-len(limits)} autres comparaisons, l’incertitude ne peut pas être chiffrée.")
    v["provenance"]="__CURRENT_DESCRIPTION__"; v["limitations"][0]="__CURRENT_COUNTS__"
    return stage3.data_only_skeleton("factors",v)

def validate_thumbnail(data):
    """Single opaque 800 × 500 lossy WebP frame, without appended chunks."""
    require(type(data) is bytes and 0 < len(data) <= 16_000_000)
    require(len(data)>=30 and data[:4]==b"RIFF" and data[8:16]==b"WEBPVP8 "
            and int.from_bytes(data[4:8],"little")==len(data)-8 and data[23:26]==b"\x9d\x01\x2a")
    chunk=int.from_bytes(data[16:20],"little")
    require(chunk + chunk%2 == len(data)-20 and (chunk%2==0 or data[-1]==0)
            and struct.unpack("<HH",data[26:30])==(800,500) and not data[20]&1)

def skeleton(path, data):
    require(0 < len(data) <= 16_000_000)
    if path in ARCHIVED_PRUNING and sha(data) in ARCHIVED_PRUNING[path]:
        return b"REVIEWED_FOUR_CARD_DATA_V1"
    if path in PAGES:
        validate_page(path.stem, data)
    elif path in THUMBS:
        validate_thumbnail(data)
    elif path in DATA:
        value=json_data(data)
        return factors_wall(value) if path.stem=="factors-wall" else readable(value)
    else:
        require(path in SCRIPTS)
        names=["pruningFollow"] if path.stem=="pruning-follow-data" else ["wallCrackSeries","wallCrackComparisons"]
        lines=data.split(b"\n")
        require(len(lines)==len(names)+1 and lines[-1]==b"")
        values=[]
        for name,line in zip(names,lines):
            prefix=b"const "+name.encode()+b" = "
            require(line.startswith(prefix) and line.endswith(b";") and b"<" not in line and b">" not in line)
            values.append(json_data(line[len(prefix):-1]))
        (pruning if len(values)==1 else wall)(*values)
    if path in ARCHIVED_PRUNING:
        return b"REVIEWED_PRUNING_HOURLY28_V1"
    return b"REVIEWED_FOUR_CARD_DATA_V1"
