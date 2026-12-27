"""Validate the public data-only assignment for the comparator since its new reference."""

import json
import math
import re
from datetime import datetime, timedelta, timezone
from itertools import pairwise
from statistics import median
from zoneinfo import ZoneInfo

TARGET = "retaining-wall-restart.js"
PREFIX = b"window.retainingWallRestart = "
COLUMNS = ["local", "utc", "origin", "measured_mm", "cycles", "temperature_c", "normalized_mm",
           "status"]
SKELETON = PREFIX + b"null;\n"
ELIGIBLE = "ELIGIBLE_GLOBAL_HISTORICAL_ENVELOPE"
REASONS = {ELIGIBLE, "NO_EXACT_OUTDOOR_TEMPERATURE", "OUTSIDE_DOCUMENTED_TEMPERATURE_DOMAIN",
           "CLOCK_AMBIGUOUS_OR_NONEXISTENT", "LOW_CYCLE_SUPPORT"}
PARIS = ZoneInfo("Europe/Paris")
# Frozen reference of the producer's contract, before the independent display-only
# revision of the spring clock step. Only differences of anchors enter the chart.
ORIGIN_36_OFFSET_MM = 9.8806


def _require(condition):
    if not condition:
        raise ValueError("Invalid retaining-wall restart series")


def _number(value):
    return type(value) in (float, int) and math.isfinite(value)


def _hour(text):
    return datetime.strptime(text, "%Y-%m-%d %H:%M:%S")


def _keys(value, names):
    _require(isinstance(value, dict) and set(value) == set(names.split()))


def read(data):
    """Decoding and canonical re-encoding prohibit any additional JavaScript or duplicate key."""
    if data == SKELETON:
        return None
    _require(data.startswith(PREFIX) and data.endswith(b";\n"))
    obj = json.loads(data[len(PREFIX):-2])
    encoded = json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False,
                         separators=(",", ":")).encode()
    _require(data == PREFIX + encoded + b";\n")
    try:
        _validate(obj)
    except (TypeError, KeyError, IndexError, AttributeError, OverflowError) as error:
        raise ValueError("Invalid retaining-wall restart fields") from error
    return obj


def _origin_windows(obj, cutoff):
    """Exclude both boundary hours. The private producer authenticates the source prefixes."""
    initial = obj["boundary"]
    prior = initial
    windows = {}
    start = datetime(2026, 12, 17, 11)
    prefixes = set()
    extra = obj.get("restarts", [])
    _require(isinstance(extra, list) and ("restarts" not in obj or extra))
    for item in [{"boundary": initial, "anchors": obj["anchors"]}, *extra]:
        _keys(item, "boundary anchors")
        b = item["boundary"]
        _require(isinstance(b, dict) and b.keys() == initial.keys()
                 and all(type(b[k]) is int for k in ("previous_origin", "new_origin",
                                                       "first_excluded_source_line")))
        before, after = (datetime.fromisoformat(b[k]) for k in
                         ("previous_source_timestamp", "source_timestamp"))
        digest = b["source_prefix_sha256"]
        _require(before.tzinfo is after.tzinfo is None and after <= cutoff
                 and re.fullmatch(r"[a-f0-9]{64}", digest) and digest not in prefixes)
        if b is not initial:
            _require(b["previous_origin"] == prior["new_origin"] and
                     b["new_origin"] == b["previous_origin"] + 1 and
                     b["first_excluded_source_line"] > prior["first_excluded_source_line"])
            gap = (after - before).total_seconds()
            # Never mistake an ordinary Paris spring jump for a long interruption.
            shift = (after.replace(tzinfo=PARIS).utcoffset() -
                     before.replace(tzinfo=PARIS).utcoffset()).total_seconds()
            _require((gap > 300 and not 0 < gap - shift <= 300)
                     or (-300 <= gap < 0 and before.date() == after.date()
                         and before.hour == after.hour))
        stop = before.replace(minute=0, second=0, microsecond=0)
        _require(start < stop)
        windows[b["previous_origin"]] = (start, stop)
        start = after.replace(minute=0, second=0, microsecond=0)
        prefixes.add(digest)
        prior = b
    windows[prior["new_origin"]] = (start, cutoff.replace(minute=0, second=0, microsecond=0))
    return windows


def _validate_anchors(obj, first, last):
    offset = ORIGIN_36_OFFSET_MM
    for i, item in enumerate([obj, *obj.get("restarts", [])]):
        b, a = item["boundary"], item["anchors"]
        before, after = last.get(b["previous_origin"]), first.get(b["new_origin"])
        if before is None or after is None:
            _require(i == 0 and not obj.get("restarts") and a is None)
            continue
        _keys(a, "status previous_local previous_measured_mm previous_graphical_mm first_local "
              "first_measured_mm graphical_offset_mm")
        previous = before[3] + offset
        offset = previous - after[3]
        _require(a["status"] == "GRAPHICAL_ONLY" and a["previous_local"] == before[0]
                 and a["first_local"] == after[0] and a["previous_measured_mm"] == before[3]
                 and a["first_measured_mm"] == after[3]
                 and all(_number(v) for k, v in a.items() if k.endswith("_mm"))
                 and math.isclose(a["previous_graphical_mm"], previous, rel_tol=0, abs_tol=1e-8)
                 and math.isclose(a["graphical_offset_mm"], offset, rel_tol=0, abs_tol=1e-8))


def _validate(obj):
    _keys(obj, "schema_version columns source coverage boundary thermal anchors rows"
          + (" restarts" if "restarts" in obj else ""))
    _require(type(obj["schema_version"]) is int and obj["schema_version"] == 1
             and obj["columns"] == COLUMNS and isinstance(obj["rows"], list))
    source, boundary, thermal = obj["source"], obj["boundary"], obj["thermal"]
    _keys(source, "sensor_generation_sha256 sensor_snapshot_sha256 weather_manifest_sha256 thermal_contract_sha256")
    _require(all(re.fullmatch(r"[a-f0-9]{64}", s) for s in source.values()))
    _keys(boundary, "source_timestamp previous_source_timestamp first_excluded_source_line "
          "source_prefix_sha256 previous_origin new_origin")
    _require(boundary == {
        "source_timestamp": "2026-12-17T14:18:32.408022",
        "previous_source_timestamp": "2026-12-17T14:19:23.345307",
        "first_excluded_source_line": 3561936, "previous_origin": 36, "new_origin": 37,
        "source_prefix_sha256": "8c3b14d75d28ad8ac82d5d71bdd5f2b9d5e033ff30a8e2c6d7ee88421da3c528",
    })
    _keys(thermal, "clock_hypothesis sensor_timezone temperature_source domain_source coefficient_mm_per_c "
          "reference_temperature_c global_domain_min_c global_domain_max_c minimum_cycle_count")
    _require(thermal["clock_hypothesis"] == "H_PARIS" and thermal["sensor_timezone"] == "Europe/Paris"
             and thermal["temperature_source"] == "EXACT_UTC_HOUR_OUTDOOR_MEDIAN"
             and thermal["domain_source"] == "GLOBAL_HISTORICAL_ENVELOPE_UNION"
             and all(_number(thermal[key]) for key in ("coefficient_mm_per_c", "reference_temperature_c",
                     "global_domain_min_c", "global_domain_max_c"))
             and type(thermal["minimum_cycle_count"]) is int and thermal["minimum_cycle_count"] > 0)
    coverage = obj["coverage"]
    _keys(coverage, "raw_last_local raw_last_measured_mm last_closed_local last_normalized_local last_complete_day")
    cutoff = datetime.fromisoformat(coverage["raw_last_local"])
    _require(cutoff.tzinfo is None and _number(coverage["raw_last_measured_mm"]))
    rows = obj["rows"]
    windows = _origin_windows(obj, cutoff)
    by_day, first_rows, last_rows = {}, {}, {}
    for row in rows:
        local, utc, origin, observed, count, temp, normalized, status = row
        hour = _hour(local)
        _require(hour.minute == hour.second == 0 and str(hour) == local
                 and type(origin) is int and origin in windows
                 and windows[origin][0] < hour < windows[origin][1]
                 and _number(observed) and type(count) is int and count > 0
                 and (utc is None or datetime.fromisoformat(utc).utcoffset().total_seconds() == 0)
                 and (temp is None or _number(temp)) and status in REASONS)
        first_rows.setdefault(origin, row)
        last_rows[origin] = row
        civil = hour.replace(tzinfo=PARIS)
        if civil.utcoffset() != civil.replace(fold=1).utcoffset():
            _require(utc is None and status == "CLOCK_AMBIGUOUS_OR_NONEXISTENT")
        else:
            _require(utc is not None and datetime.fromisoformat(utc) == civil
                     and status != "CLOCK_AMBIGUOUS_OR_NONEXISTENT")
        if origin >= 37 and utc is not None:
            by_day.setdefault((hour.date(), origin), set()).add(datetime.fromisoformat(utc))
        if status == ELIGIBLE:
            _require(utc is not None and count >= thermal["minimum_cycle_count"] and _number(temp)
                     and thermal["global_domain_min_c"] <= temp <= thermal["global_domain_max_c"]
                     and _number(normalized) and math.isclose(normalized, observed -
                     thermal["coefficient_mm_per_c"] * (temp - thermal["reference_temperature_c"]),
                     rel_tol=0, abs_tol=1e-8))
        else:
            _require(normalized is None)
    _require(all(a[0] < b[0] for a, b in pairwise(rows)))
    _require(coverage["last_closed_local"] == (rows[-1][0] if rows else None)
             and coverage["last_normalized_local"] == next((r[0] for r in reversed(rows)
                                                            if r[6] is not None), None))
    zone = ZoneInfo(thermal["sensor_timezone"])
    complete = []
    for (day, _), actual in by_day.items():
        first = datetime.combine(day, datetime.min.time(), zone).astimezone(timezone.utc)
        stop = datetime.combine(day + timedelta(days=1), datetime.min.time(), zone).astimezone(timezone.utc)
        if actual == {first + timedelta(hours=h) for h in range((stop - first) // timedelta(hours=1))}:
            complete.append(day.isoformat())
    _require(coverage["last_complete_day"] == max(complete, default=None))
    _validate_anchors(obj, first_rows, last_rows)


def _outdoor_records(html):
    from refresh_demo2_live_data import _plotly_data_span

    start, end = _plotly_data_span(html)
    traces = [t for t in json.loads(html[start:end]) if t.get("name") == "Outdoor Temperature"]
    _require(len(traces) == 1)
    records = []
    for stamp, value in zip(traces[0]["x"], traces[0]["y"], strict=True):
        t = datetime.fromisoformat(stamp)
        _require(t.utcoffset() == timedelta(hours=8) and (value is None or _number(value)))
        records.append((t.astimezone(timezone.utc), value))
    _require(records and all(a[0] <= b[0] for a, b in pairwise(records)))
    return records


def _open_weather_revision(old_html, new_html):
    """Only newly acquired readings in the previous export's final UTC hour can revise it."""
    old, new = _outdoor_records(old_html), _outdoor_records(new_html)
    last = old[-1][0]
    start = last.replace(minute=0, second=0, microsecond=0)
    stop = start + timedelta(hours=1)
    observed = [r for r in old if start <= r[0] < stop]
    updated = [r for r in new if start <= r[0] < stop]
    added = updated[len(observed):]
    _require(updated[:len(observed)] == observed and any(_number(v) for _, v in added)
             and all(t > last for t, _ in added))
    return (start, median(v for _, v in observed if v is not None),
            median(v for _, v in updated if v is not None))


def transition(current, candidate, *, weather=None):
    old, new = read(current), read(candidate)
    if old is not None:
        old_restarts = old.get("restarts", [])
        _require(new is not None and new["boundary"] == old["boundary"]
                 and (old["anchors"] is None or new["anchors"] == old["anchors"])
                 and new.get("restarts", [])[:len(old_restarts)] == old_restarts
                 and new["thermal"] == old["thermal"]
                 and new["source"]["thermal_contract_sha256"] == old["source"]["thermal_contract_sha256"]
                 and new["coverage"]["raw_last_local"] >= old["coverage"]["raw_last_local"]
                 and len(new["rows"]) >= len(old["rows"]))
        if old["source"] == new["source"]:
            _require(old == new)
        changed_weather = old["source"]["weather_manifest_sha256"] != new["source"]["weather_manifest_sha256"]
        provisional = None
        for previous, following in zip(old["rows"], new["rows"]):
            _require(previous[:5] == following[:5])
            if previous[5:] == following[5:]:
                continue
            _require(changed_weather)
            if previous[5] is None:
                # The weekly delivery can supply an exact temperature previously missing.
                _require(following[5] is not None)
                continue
            _require(weather is not None and previous[1] is not None)
            if provisional is None:
                provisional = _open_weather_revision(*weather)
            hour, old_temp, new_temp = provisional
            _require(datetime.fromisoformat(previous[1]) == hour
                     and previous[5] == old_temp and following[5] == new_temp)
    return candidate


class ThumbnailVerificationRequired(RuntimeError):
    """The candidate needs a new, independent offline rendering on r9."""


def _render_thumbnail(master, series):
    # The standalone site and its ordinary validation do not require the producer's browser.
    try:
        from dp_structural_monitoring.demo2_master_thumbnail import render_wall_thumbnail
        return render_wall_thumbnail(master, series)
    except (ImportError, OSError, RuntimeError, ValueError) as error:
        raise ThumbnailVerificationRequired(
            "Le contrôle de cette vignette exige son rendu hors ligne sur r9 avec le moteur de publication."
        ) from error


def _sequence_inputs(series):
    """Inputs of default view B alone; thermal normalization and export identities belong elsewhere."""
    if series is None:
        return None
    cover = series["coverage"]
    return (series["boundary"], series["anchors"], series.get("restarts"), cover["raw_last_local"],
            cover["raw_last_measured_mm"], cover["last_complete_day"],
            [row[:5] for row in series["rows"]])


def thumbnail_reusable(old_master, old_data, master, data, thumbnail):
    """An unchanged WebP must still be the rendering of the two exact published sources."""
    if old_master == master and old_data == data:
        return True
    previous, candidate = read(old_data), read(data)
    old_minute = previous["coverage"]["raw_last_local"][:16] if previous else None
    new_minute = candidate["coverage"]["raw_last_local"][:16] if candidate else None
    if old_minute != new_minute:
        return False  # The last reading's minute is printed on the plot itself.
    if old_master == master and _sequence_inputs(previous) == _sequence_inputs(candidate):
        return True
    # Subpixel movements and changes to other master views can be pixel-identical.
    # Re-render the candidate rather than treating a claimed digest as proof of that identity.
    return _render_thumbnail(master, data) == thumbnail


def match_sensor(series, raw_html):
    """The independently published raw figure must identify exactly the same acquisition."""
    match = re.search(rb"const FIGURE_METADATA\s*=\s*(\{[^\n]*?\});", raw_html)
    metadata = json.loads(match[1]) if match else {}
    if series is None:
        _require(metadata.get("source_counts", {}).get("physical_line_count", 0) < 3561936)
        return
    identity = metadata.get("source_identity", {})
    _require(series["source"]["sensor_generation_sha256"] == identity.get("acquisition_generation_sha256")
             and series["source"]["sensor_snapshot_sha256"] == identity.get("file_sha256")
             and all(r["boundary"]["first_excluded_source_line"] <=
                     metadata.get("source_counts", {}).get("physical_line_count", 0)
                     for r in [series, *series.get("restarts", [])]))
