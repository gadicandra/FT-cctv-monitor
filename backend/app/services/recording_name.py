# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""FR-33: a recording's start time, taken from its file name.

Agreed name: <CAMERA>_YYYYMMDD_HHMM[SS].<ext>, local time Asia/Jakarta.
UniFi Protect's own export name is accepted too, so a file uploaded without
renaming still works:
    "<Camera> 11-2-2026, 16.20.00 GMT+7 - 11-2-2026, 16.20.59 GMT+7.mp4"
(month-day-year, start time first, explicit offset).

Protect exports start a few seconds BEFORE the start time in their name
(measured: frame 0 shows 16:19:56 for a "16.20.00" export, 06:59:55 for
"07.00.00") -- the export snaps back to a keyframe. Their end time is exact,
so for those names the start is derived from the end and the file's real
duration instead (see anchored_start_utc).
"""
import datetime
import re
from zoneinfo import ZoneInfo

LOCAL_TZ = ZoneInfo("Asia/Jakarta")

_AGREED = re.compile(r"_(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})?(?:\D|$)")
_PROTECT_TIME = r"(\d{1,2})-(\d{1,2})-(\d{4}), (\d{1,2})\.(\d{2})\.(\d{2}) GMT([+-]\d{1,2})"
_PROTECT = re.compile(_PROTECT_TIME)
_PROTECT_SPAN = re.compile(_PROTECT_TIME + r" - " + _PROTECT_TIME)

class RecordingNameError(ValueError):
    """The file name carries no parseable recording start time."""

def _protect_utc(groups) -> datetime.datetime:
    month, day, year, hh, mm, ss, offset = (int(g) for g in groups)
    tz = datetime.timezone(datetime.timedelta(hours=offset))
    local = datetime.datetime(year, month, day, hh, mm, ss, tzinfo=tz)
    return local.astimezone(datetime.timezone.utc).replace(tzinfo=None)

def recording_end_utc(filename: str) -> datetime.datetime | None:
    """End of the last second named in a Protect export ("... - 16.20.59"
    means up to 16:21:00), or None for names without an end time."""
    m = _PROTECT_SPAN.search(filename.rsplit("/", 1)[-1])
    return _protect_utc(m.groups()[7:]) + datetime.timedelta(seconds=1) if m else None

def anchored_start_utc(filename: str, duration_seconds: float) -> datetime.datetime:
    """FR-33 start time for a file of known duration: from the exact end time
    when the name has one, else from the name's start time."""
    end = recording_end_utc(filename)
    if end is not None and duration_seconds > 0:
        return end - datetime.timedelta(seconds=duration_seconds)
    return recording_start_utc(filename)

def recording_start_utc(filename: str) -> datetime.datetime:
    """Naive UTC (the convention every timestamp column in this app uses)."""
    name = filename.rsplit("/", 1)[-1]

    m = _PROTECT.search(name)
    if m:
        return _protect_utc(m.groups())

    m = _AGREED.search(name)
    if m:
        year, month, day, hh, mm = (int(g) for g in m.groups()[:5])
        ss = int(m.group(6) or 0)
        try:
            local = datetime.datetime(year, month, day, hh, mm, ss, tzinfo=LOCAL_TZ)
        except ValueError as e:
            raise RecordingNameError(f"{name!r}: {e}") from None
        return local.astimezone(datetime.timezone.utc).replace(tzinfo=None)

    raise RecordingNameError(
        f"{name!r} has no recording start time -- rename it to CAMERA_YYYYMMDD_HHMM.mp4 (WIB)"
    )
