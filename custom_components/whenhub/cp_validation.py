"""Validation and normalization of Custom Pattern fields (issue #25).

The config flow validates a Custom Pattern step by step: each form only asks
for the fields that apply to the choices made before. A service call delivers
all ``cp_*`` fields at once, so this module checks them as a whole, merges them
with an existing pattern on update, and returns them normalized exactly like
the config flow stores them.

Pure Python: no Home Assistant imports, so it can be tested without ``hass``.
"""
from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime
from typing import Any

from .calculations import build_rrule_from_config
from .const import (
    CONF_CP_BYDAY_LIST,
    CONF_CP_BYDAY_POS,
    CONF_CP_BYDAY_WEEKDAY,
    CONF_CP_BYMONTH,
    CONF_CP_BYMONTHDAY,
    CONF_CP_COUNT,
    CONF_CP_DAY_RULE,
    CONF_CP_DTSTART,
    CONF_CP_END_TYPE,
    CONF_CP_EXDATES,
    CONF_CP_FREQ,
    CONF_CP_INTERVAL,
    CONF_CP_UNTIL,
)

__all__ = [
    "CP_FIELDS",
    "CustomPatternValidationError",
    "normalize_custom_pattern",
]

CP_FIELDS: tuple[str, ...] = (
    CONF_CP_FREQ,
    CONF_CP_INTERVAL,
    CONF_CP_DTSTART,
    CONF_CP_DAY_RULE,
    CONF_CP_BYMONTH,
    CONF_CP_BYDAY_POS,
    CONF_CP_BYDAY_WEEKDAY,
    CONF_CP_BYMONTHDAY,
    CONF_CP_BYDAY_LIST,
    CONF_CP_END_TYPE,
    CONF_CP_UNTIL,
    CONF_CP_COUNT,
)

_FREQS = ("yearly", "monthly", "weekly", "daily")
_DAY_RULES = ("nth_weekday", "last_weekday", "fixed_day")
_END_TYPES = ("none", "until", "count")

_WEEKDAY_NAMES: dict[str, int] = {}
for _index, _name in enumerate(
    ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
):
    _WEEKDAY_NAMES[_name] = _index
    _WEEKDAY_NAMES[_name[:3]] = _index

# Fields that only exist for some frequencies / day rules (dropped on a switch)
_FREQ_DEPENDENT = (
    CONF_CP_BYMONTH,
    CONF_CP_DAY_RULE,
    CONF_CP_BYDAY_POS,
    CONF_CP_BYDAY_WEEKDAY,
    CONF_CP_BYMONTHDAY,
    CONF_CP_BYDAY_LIST,
)
_DAY_RULE_DEPENDENT = (CONF_CP_BYDAY_POS, CONF_CP_BYDAY_WEEKDAY, CONF_CP_BYMONTHDAY)
_END_DEPENDENT = (CONF_CP_UNTIL, CONF_CP_COUNT)


class CustomPatternValidationError(ValueError):
    """Raised when the cp_* fields do not form a valid pattern."""

    def __init__(self, key: str, **placeholders: str) -> None:
        """Store the translation key and its placeholders."""
        super().__init__(key)
        self.key = key
        self.placeholders = placeholders


def _is_provided(value: Any) -> bool:
    """A value counts as provided unless it is None or an empty string."""
    return value is not None and value != ""


def _is_set(value: Any) -> bool:
    """True if a normalized result field holds a value (not None / [])."""
    return value is not None and value != []


def _fmt(value: Any) -> str:
    """Render a raw input value for an error placeholder."""
    if value is None:
        return ""
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def _to_int(value: Any) -> int | None:
    """Convert int, integral float or numeric string to int; None if impossible."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else None
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            return None
    return None


def _to_int_in_range(value: Any, low: int, high: int) -> int | None:
    """Convert to int and check the inclusive range; None if invalid."""
    number = _to_int(value)
    if number is None or not low <= number <= high:
        return None
    return number


def _to_enum(value: Any, allowed: tuple[str, ...]) -> str | None:
    """Lower-case and strip a string and check it against the allowed values."""
    if not isinstance(value, str):
        return None
    text = value.strip().lower()
    return text if text in allowed else None


def _to_date(value: Any) -> date | None:
    """Parse a date object or an ISO date string; None if invalid."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value.strip())
        except ValueError:
            return None
    return None


def _to_weekday(value: Any) -> int | None:
    """Parse a weekday: int 0-6, str "0".."6" or an English name; None if invalid."""
    if isinstance(value, str):
        name = value.strip().lower()
        if name in _WEEKDAY_NAMES:
            return _WEEKDAY_NAMES[name]
    return _to_int_in_range(value, 0, 6)


def _to_weekday_list(value: Any) -> list[int]:
    """Parse a weekday list (list or comma-separated str) into sorted unique ints.

    Raises:
        CustomPatternValidationError: if the list is empty or has a non-weekday
    """
    if isinstance(value, str):
        items: list[Any] = [part for part in value.split(",") if part.strip()]
    elif isinstance(value, list | tuple | set | frozenset):
        items = list(value)
    else:
        items = [value]
    if not items:
        raise CustomPatternValidationError(
            "cp_invalid_byday_list", value=_fmt(value)
        )
    days: set[int] = set()
    for item in items:
        day = _to_weekday(item)
        if day is None:
            raise CustomPatternValidationError(
                "cp_invalid_byday_list", value=_fmt(item)
            )
        days.add(day)
    return sorted(days)


def _merge(
    provided: dict[str, Any], existing: Mapping[str, Any] | None
) -> dict[str, Any]:
    """Overlay the provided fields on the existing ones, dropping stale fields."""
    if existing is None:
        return dict(provided)

    merged = {key: existing.get(key) for key in CP_FIELDS}

    def _changed(key: str) -> bool:
        if key not in provided:
            return False
        new, old = provided[key], existing.get(key)
        if isinstance(new, str) and isinstance(old, str):
            return new.strip().lower() != old.strip().lower()
        return new != old

    dropped: list[str] = []
    if _changed(CONF_CP_FREQ):
        dropped.extend(_FREQ_DEPENDENT)
    if _changed(CONF_CP_DAY_RULE):
        dropped.extend(_DAY_RULE_DEPENDENT)
    if _changed(CONF_CP_END_TYPE):
        dropped.extend(_END_DEPENDENT)
    for key in dropped:
        if key not in provided:
            merged[key] = None

    merged.update(provided)
    return merged


def normalize_custom_pattern(
    fields: Mapping[str, Any],
    *,
    existing: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate service input and return a complete, normalized cp_* dict.

    Args:
        fields: the cp_* keys the caller provided (service call data). Values may
            be str or int, dates str "YYYY-MM-DD" or datetime.date, weekdays int
            0-6, str "0".."6" or English names ("mon".."sun", "monday".."sunday"),
            case-insensitive. cp_byday_list may be a list of those or a
            comma-separated str. Keys outside CP_FIELDS are ignored.
        existing: for update_event the current entry.data (or its cp_* subset),
            None for create.

    Returns:
        A dict with all CP_FIELDS keys plus cp_exdates (taken from existing or
        []). Fields that do not apply to the chosen freq / day rule / end type are
        None (cp_byday_list: []).

    Raises:
        CustomPatternValidationError: on the first rule that fails
    """
    provided = {
        key: fields[key]
        for key in CP_FIELDS
        if key in fields and _is_provided(fields[key])
    }
    merged = _merge(provided, existing)

    def _get(key: str) -> Any:
        value = merged.get(key)
        return value if _is_provided(value) else None

    result: dict[str, Any] = dict.fromkeys(CP_FIELDS)
    result[CONF_CP_BYDAY_LIST] = []

    # Frequency
    raw = _get(CONF_CP_FREQ)
    freq = _to_enum(raw, _FREQS)
    if freq is None:
        raise CustomPatternValidationError("cp_invalid_freq", value=_fmt(raw))
    result[CONF_CP_FREQ] = freq

    # Interval (default 1)
    raw = _get(CONF_CP_INTERVAL)
    interval = 1 if raw is None else _to_int(raw)
    if interval is None or interval < 1:
        raise CustomPatternValidationError("cp_invalid_interval", value=_fmt(raw))
    result[CONF_CP_INTERVAL] = interval

    # Anchor date
    raw = _get(CONF_CP_DTSTART)
    dtstart = _to_date(raw)
    if dtstart is None:
        raise CustomPatternValidationError("cp_invalid_dtstart", value=_fmt(raw))
    result[CONF_CP_DTSTART] = dtstart.isoformat()

    # Month (yearly)
    if freq == "yearly":
        raw = _get(CONF_CP_BYMONTH)
        month = _to_int_in_range(raw, 1, 12)
        if month is None:
            raise CustomPatternValidationError("cp_invalid_month", value=_fmt(raw))
        result[CONF_CP_BYMONTH] = month

    # Day rule (yearly, monthly)
    day_rule: str | None = None
    if freq in ("yearly", "monthly"):
        raw = _get(CONF_CP_DAY_RULE)
        day_rule = _to_enum(raw, _DAY_RULES)
        if day_rule is None:
            raise CustomPatternValidationError(
                "cp_invalid_day_rule", value=_fmt(raw)
            )
        result[CONF_CP_DAY_RULE] = day_rule

    if day_rule == "nth_weekday":
        raw = _get(CONF_CP_BYDAY_POS)
        pos = _to_int_in_range(raw, 1, 4)
        if pos is None:
            raise CustomPatternValidationError(
                "cp_invalid_byday_pos", value=_fmt(raw)
            )
        result[CONF_CP_BYDAY_POS] = pos

    if day_rule in ("nth_weekday", "last_weekday"):
        raw = _get(CONF_CP_BYDAY_WEEKDAY)
        weekday = _to_weekday(raw)
        if weekday is None:
            raise CustomPatternValidationError("cp_invalid_weekday", value=_fmt(raw))
        result[CONF_CP_BYDAY_WEEKDAY] = weekday

    if day_rule == "fixed_day":
        raw = _get(CONF_CP_BYMONTHDAY)
        monthday = _to_int_in_range(raw, 1, 31)
        if monthday is None:
            raise CustomPatternValidationError(
                "cp_invalid_monthday", value=_fmt(raw)
            )
        result[CONF_CP_BYMONTHDAY] = monthday

    # Weekday list (weekly)
    if freq == "weekly":
        raw = _get(CONF_CP_BYDAY_LIST)
        if raw is None:
            raise CustomPatternValidationError("cp_invalid_byday_list", value="")
        result[CONF_CP_BYDAY_LIST] = _to_weekday_list(raw)

    # Provided fields that do not apply to the chosen freq / day rule
    pattern = f"{freq}/{day_rule}" if day_rule else freq
    for key in _FREQ_DEPENDENT:
        if key in provided and not _is_set(result[key]):
            raise CustomPatternValidationError(
                "cp_field_not_applicable", field=key, freq=pattern
            )

    # End condition (default none)
    raw = _get(CONF_CP_END_TYPE)
    end_type = "none" if raw is None else _to_enum(raw, _END_TYPES)
    if end_type is None:
        raise CustomPatternValidationError("cp_invalid_end_type", value=_fmt(raw))
    result[CONF_CP_END_TYPE] = end_type

    if end_type == "until":
        raw = _get(CONF_CP_UNTIL)
        until = _to_date(raw)
        if until is None or until < dtstart:
            raise CustomPatternValidationError("cp_invalid_until", value=_fmt(raw))
        result[CONF_CP_UNTIL] = until.isoformat()

    if end_type == "count":
        raw = _get(CONF_CP_COUNT)
        count = _to_int(raw)
        if count is None or count < 1:
            raise CustomPatternValidationError("cp_invalid_count", value=_fmt(raw))
        result[CONF_CP_COUNT] = count

    for key in _END_DEPENDENT:
        if key in provided and result[key] is None:
            raise CustomPatternValidationError(
                "cp_field_not_applicable", field=key, freq=f"end={end_type}"
            )

    existing_exdates = (existing or {}).get(CONF_CP_EXDATES) or []
    result[CONF_CP_EXDATES] = list(existing_exdates)

    # The rule must produce at least one occurrence on or after dtstart
    if next(iter(build_rrule_from_config(result)), None) is None:
        raise CustomPatternValidationError("cp_no_occurrences")

    return result

