"""Time helpers. All timestamps are stored as ISO-8601 UTC strings."""

from datetime import datetime, timedelta, timezone

NPT_OFFSET = timedelta(minutes=345)  # Nepal is UTC+05:45 all year (no DST).
NPT_TZ = timezone(NPT_OFFSET)


def to_iso_z(dt: datetime) -> str:
    utc = dt.astimezone(timezone.utc)
    return utc.strftime("%Y-%m-%dT%H:%M:%S.") + f"{utc.microsecond // 1000:03d}Z"


def parse_iso(iso: str) -> datetime:
    if iso.endswith("Z"):
        iso = iso[:-1] + "+00:00"
    dt = datetime.fromisoformat(iso)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def now_iso() -> str:
    return to_iso_z(datetime.now(timezone.utc))


def iso_plus_days(days: float, from_dt: datetime | None = None) -> str:
    base = from_dt or datetime.now(timezone.utc)
    return to_iso_z(base + timedelta(days=days))


def start_of_nepal_day(now: datetime | None = None) -> datetime:
    """UTC instant of the most recent midnight in Nepal."""
    dt = (now or datetime.now(timezone.utc)).astimezone(NPT_TZ)
    midnight = dt.replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight.astimezone(timezone.utc)


def start_of_nepal_month(now: datetime | None = None) -> datetime:
    """UTC instant of the first day of the current (or given) month in Nepal."""
    dt = (now or datetime.now(timezone.utc)).astimezone(NPT_TZ)
    month_start = dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return month_start.astimezone(timezone.utc)


def next_nepal_month_start(now: datetime | None = None) -> datetime:
    dt = (now or datetime.now(timezone.utc)).astimezone(NPT_TZ)
    year = dt.year + (1 if dt.month == 12 else 0)
    month = 1 if dt.month == 12 else dt.month + 1
    next_start = dt.replace(year=year, month=month, day=1, hour=0, minute=0, second=0, microsecond=0)
    return next_start.astimezone(timezone.utc)


def nepal_month_key(now: datetime | None = None) -> str:
    """YYYY-MM in Nepal local time."""
    dt = (now or datetime.now(timezone.utc)).astimezone(NPT_TZ)
    return f"{dt.year:04d}-{dt.month:02d}"
