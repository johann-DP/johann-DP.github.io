"""Synthetic stress case for a local test chart only. Never used by the publisher."""

import copy
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


def two_more_restarts(series):
    """A long interruption, a full day, then a short backwards clock step."""
    data = copy.deepcopy(series)
    data["rows"] = [row for row in data["rows"] if row[0] <= "2026-12-27 11:00:00"]
    data["restarts"] = []
    data["source"]["sensor_generation_sha256"] = "e" * 64
    offset = data["anchors"]["graphical_offset_mm"]
    for origin, before, after, end, baseline, line in (
        (38, "2026-12-27T12:23:00", "2026-12-27T13:06:00", "2026-12-29T21:00:00", 12., 3618200),
        (39, "2026-12-29T21:15:00", "2026-12-29T21:14:32", "2026-12-30T02:00:00", -4., 3633000),
    ):
        previous = data["rows"][-1]
        start = datetime.fromisoformat(after).replace(minute=0, second=0) + timedelta(hours=1)
        level = previous[3] + offset
        offset = level - baseline
        data["restarts"].append({
            "boundary": {
                "previous_origin": origin - 1, "new_origin": origin,
                "previous_source_timestamp": before, "source_timestamp": after,
                "first_excluded_source_line": line, "source_prefix_sha256": f"{line:064x}",
            },
            "anchors": {
                "status": "GRAPHICAL_ONLY", "previous_local": previous[0],
                "previous_measured_mm": previous[3], "previous_graphical_mm": level,
                "first_local": str(start), "first_measured_mm": baseline,
                "graphical_offset_mm": offset,
            },
        })
        stamp = start
        while stamp < datetime.fromisoformat(end):
            utc = stamp.replace(tzinfo=ZoneInfo("Europe/Paris")).astimezone(ZoneInfo("UTC"))
            value = baseline + (stamp - start).total_seconds() / 360000
            data["rows"].append([str(stamp), utc.isoformat(), origin, value, 118, 15.1, value,
                                 "ELIGIBLE_GLOBAL_HISTORICAL_ENVELOPE"])
            stamp += timedelta(hours=1)
    data["coverage"].update(last_complete_day="2026-12-28", raw_last_local="2026-12-30T02:13:52",
                            raw_last_measured_mm=-3.96, last_closed_local=data["rows"][-1][0],
                            last_normalized_local=data["rows"][-1][0])
    return data
