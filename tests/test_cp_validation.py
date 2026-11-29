"""Tests for the Custom Pattern validation and normalization module (#25)."""
from datetime import date, datetime

import pytest

from custom_components.whenhub.calculations import (
    build_rrule_from_config,
    custom_pattern_occurrences,
)
from custom_components.whenhub.cp_validation import (
    CP_FIELDS,
    CustomPatternValidationError,
    normalize_custom_pattern,
)

# =============================================================================
# Helpers
# =============================================================================


def _expected(**overrides) -> dict:
    """Full normalized dict with every field unset, overridden by kwargs."""
    result = {
        "cp_freq": None,
        "cp_interval": 1,
        "cp_dtstart": None,
        "cp_day_rule": None,
        "cp_bymonth": None,
        "cp_byday_pos": None,
        "cp_byday_weekday": None,
        "cp_bymonthday": None,
        "cp_byday_list": [],
        "cp_end_type": "none",
        "cp_until": None,
        "cp_count": None,
        "cp_exdates": [],
    }
    result.update(overrides)
    return result


def _raises(fields: dict, existing: dict | None = None) -> CustomPatternValidationError:
    """Run the normalizer and return the raised validation error."""
    with pytest.raises(CustomPatternValidationError) as exc_info:
        normalize_custom_pattern(fields, existing=existing)
    return exc_info.value


THANKSGIVING = {
    "cp_freq": "yearly",
    "cp_dtstart": "2024-11-28",
    "cp_bymonth": 11,
    "cp_day_rule": "nth_weekday",
    "cp_byday_pos": 4,
    "cp_byday_weekday": "thu",
}

WEEKLY_MON_WED = {
    "cp_freq": "weekly",
    "cp_dtstart": "2024-01-01",
    "cp_byday_list": [0, 2],
}

# Stored entry.data of a Custom Pattern created in the UI (with non-cp keys)
EXISTING_YEARLY = {
    "event_type": "special",
    "special_category": "custom_pattern",
    "name": "Thanksgiving",
    "image_path": "/local/turkey.png",
    "url": "",
    "memo": "",
    "notify_on_expiry": False,
    "cp_freq": "yearly",
    "cp_interval": 1,
    "cp_dtstart": "2024-11-28",
    "cp_day_rule": "nth_weekday",
    "cp_bymonth": 11,
    "cp_byday_pos": 4,
    "cp_byday_weekday": 3,
    "cp_bymonthday": None,
    "cp_byday_list": [],
    "cp_end_type": "none",
    "cp_until": None,
    "cp_count": None,
    "cp_exdates": [],
}

EXISTING_WEEKLY = {
    "event_type": "special",
    "special_category": "custom_pattern",
    "cp_freq": "weekly",
    "cp_interval": 1,
    "cp_dtstart": "2024-01-01",
    "cp_byday_list": [0, 2],
    "cp_end_type": "none",
}


# =============================================================================
# Module surface
# =============================================================================


def test_cp_fields_lists_twelve_keys_in_data_model_order():
    """CP_FIELDS holds the 12 cp_* keys (without cp_exdates) in model order."""
    assert CP_FIELDS == (
        "cp_freq",
        "cp_interval",
        "cp_dtstart",
        "cp_day_rule",
        "cp_bymonth",
        "cp_byday_pos",
        "cp_byday_weekday",
        "cp_bymonthday",
        "cp_byday_list",
        "cp_end_type",
        "cp_until",
        "cp_count",
    )


def test_validation_error_carries_key_and_placeholders():
    """The error exposes translation key and placeholders and is a ValueError."""
    err = CustomPatternValidationError("cp_invalid_freq", value="hourly")

    assert isinstance(err, ValueError)
    assert err.key == "cp_invalid_freq"
    assert err.placeholders == {"value": "hourly"}
    assert str(err) == "cp_invalid_freq"


# =============================================================================
# Happy paths: every freq / day-rule combination
# =============================================================================


def test_yearly_nth_weekday_thanksgiving_normalized():
    """Thanksgiving (4th Thursday of November) normalizes to the stored form."""
    result = normalize_custom_pattern(THANKSGIVING)

    assert result == _expected(
        cp_freq="yearly",
        cp_dtstart="2024-11-28",
        cp_day_rule="nth_weekday",
        cp_bymonth=11,
        cp_byday_pos=4,
        cp_byday_weekday=3,
    )
    occurrences = custom_pattern_occurrences(
        result, date(2024, 1, 1), date(2025, 12, 31)
    )
    assert occurrences == [date(2024, 11, 28), date(2025, 11, 27)]


def test_yearly_last_weekday_normalized():
    """Last Monday of May (Memorial Day) normalizes and builds a rule."""
    result = normalize_custom_pattern(
        {
            "cp_freq": "yearly",
            "cp_dtstart": "2024-01-01",
            "cp_bymonth": 5,
            "cp_day_rule": "last_weekday",
            "cp_byday_weekday": "monday",
        }
    )

    assert result == _expected(
        cp_freq="yearly",
        cp_dtstart="2024-01-01",
        cp_day_rule="last_weekday",
        cp_bymonth=5,
        cp_byday_weekday=0,
    )
    assert next(iter(build_rrule_from_config(result))).date() == date(2024, 5, 27)


def test_yearly_fixed_day_normalized():
    """A fixed day in a fixed month normalizes and builds a rule."""
    result = normalize_custom_pattern(
        {
            "cp_freq": "yearly",
            "cp_dtstart": "2024-01-01",
            "cp_bymonth": 7,
            "cp_day_rule": "fixed_day",
            "cp_bymonthday": 4,
        }
    )

    assert result == _expected(
        cp_freq="yearly",
        cp_dtstart="2024-01-01",
        cp_day_rule="fixed_day",
        cp_bymonth=7,
        cp_bymonthday=4,
    )
    assert next(iter(build_rrule_from_config(result))).date() == date(2024, 7, 4)


def test_monthly_nth_weekday_normalized():
    """The 2nd Tuesday of every month normalizes without a month."""
    result = normalize_custom_pattern(
        {
            "cp_freq": "monthly",
            "cp_dtstart": "2024-01-01",
            "cp_day_rule": "nth_weekday",
            "cp_byday_pos": 2,
            "cp_byday_weekday": 1,
        }
    )

    assert result == _expected(
        cp_freq="monthly",
        cp_dtstart="2024-01-01",
        cp_day_rule="nth_weekday",
        cp_byday_pos=2,
        cp_byday_weekday=1,
    )
    assert next(iter(build_rrule_from_config(result))).date() == date(2024, 1, 9)


def test_monthly_last_weekday_normalized():
    """The last Friday of every month normalizes."""
    result = normalize_custom_pattern(
        {
            "cp_freq": "monthly",
            "cp_dtstart": "2024-01-01",
            "cp_day_rule": "last_weekday",
            "cp_byday_weekday": "fri",
        }
    )

    assert result == _expected(
        cp_freq="monthly",
        cp_dtstart="2024-01-01",
        cp_day_rule="last_weekday",
        cp_byday_weekday=4,
    )
    assert next(iter(build_rrule_from_config(result))).date() == date(2024, 1, 26)


def test_monthly_fixed_day_normalized():
    """The 15th of every second month normalizes with interval 2."""
    result = normalize_custom_pattern(
        {
            "cp_freq": "monthly",
            "cp_interval": 2,
            "cp_dtstart": "2024-01-01",
            "cp_day_rule": "fixed_day",
            "cp_bymonthday": 15,
        }
    )

    assert result == _expected(
        cp_freq="monthly",
        cp_interval=2,
        cp_dtstart="2024-01-01",
        cp_day_rule="fixed_day",
        cp_bymonthday=15,
    )
    assert next(iter(build_rrule_from_config(result))).date() == date(2024, 1, 15)


def test_weekly_with_list_normalized():
    """A weekly pattern on Monday and Wednesday normalizes."""
    result = normalize_custom_pattern(WEEKLY_MON_WED)

    assert result == _expected(
        cp_freq="weekly", cp_dtstart="2024-01-01", cp_byday_list=[0, 2]
    )
    occurrences = custom_pattern_occurrences(
        result, date(2024, 1, 1), date(2024, 1, 7)
    )
    assert occurrences == [date(2024, 1, 1), date(2024, 1, 3)]


def test_daily_with_count_normalized():
    """A daily pattern every 3 days, 5 times, normalizes with the count."""
    result = normalize_custom_pattern(
        {
            "cp_freq": "daily",
            "cp_interval": 3,
            "cp_dtstart": "2024-01-01",
            "cp_end_type": "count",
            "cp_count": 5,
        }
    )

    assert result == _expected(
        cp_freq="daily",
        cp_interval=3,
        cp_dtstart="2024-01-01",
        cp_end_type="count",
        cp_count=5,
    )
    assert len(list(build_rrule_from_config(result))) == 5


def test_daily_with_until_normalized():
    """An until end stores the ISO date and limits the rule."""
    result = normalize_custom_pattern(
        {
            "cp_freq": "daily",
            "cp_dtstart": "2024-01-01",
            "cp_end_type": "until",
            "cp_until": "2024-01-10",
        }
    )

    assert result == _expected(
        cp_freq="daily",
        cp_dtstart="2024-01-01",
        cp_end_type="until",
        cp_until="2024-01-10",
    )
    assert len(list(build_rrule_from_config(result))) == 10


def test_until_equal_to_dtstart_accepted():
    """until on the anchor date itself is valid when the anchor occurs."""
    result = normalize_custom_pattern(
        {
            "cp_freq": "daily",
            "cp_dtstart": "2024-01-01",
            "cp_end_type": "until",
            "cp_until": "2024-01-01",
        }
    )

    assert result["cp_until"] == "2024-01-01"


# =============================================================================
# Input normalization
# =============================================================================


@pytest.mark.parametrize("weekday", ["thu", "Thursday", "THU", " thursday ", "3", 3])
def test_weekday_forms_normalize_to_int(weekday):
    """Weekday names, numeric strings and ints all map to the index."""
    result = normalize_custom_pattern({**THANKSGIVING, "cp_byday_weekday": weekday})

    assert result["cp_byday_weekday"] == 3


@pytest.mark.parametrize(
    "byday_list",
    [
        "mon, wed",
        "wed,mon,",
        ["mon", "wednesday"],
        ["2", "0"],
        [2, 0, 2],
        ("monday", 2),
    ],
)
def test_byday_list_forms_normalize_to_sorted_unique_ints(byday_list):
    """Lists and comma-separated strings become a sorted list of unique ints."""
    result = normalize_custom_pattern({**WEEKLY_MON_WED, "cp_byday_list": byday_list})

    assert result["cp_byday_list"] == [0, 2]


def test_byday_list_single_scalar_accepted():
    """A single weekday value (not in a list) is accepted as a one-item list."""
    result = normalize_custom_pattern({**WEEKLY_MON_WED, "cp_byday_list": 6})

    assert result["cp_byday_list"] == [6]


def test_int_fields_as_strings_normalized_to_int():
    """Numeric strings (from YAML or select selectors) become ints."""
    result = normalize_custom_pattern(
        {
            "cp_freq": "yearly",
            "cp_interval": " 2 ",
            "cp_dtstart": "2024-01-01",
            "cp_bymonth": "11",
            "cp_day_rule": "nth_weekday",
            "cp_byday_pos": "4",
            "cp_byday_weekday": "3",
            "cp_end_type": "count",
            "cp_count": "3",
        }
    )

    assert result["cp_interval"] == 2
    assert result["cp_bymonth"] == 11
    assert result["cp_byday_pos"] == 4
    assert result["cp_count"] == 3


def test_integral_floats_normalized_to_int():
    """Number selectors deliver floats; integral floats are accepted."""
    result = normalize_custom_pattern(
        {
            "cp_freq": "monthly",
            "cp_interval": 2.0,
            "cp_dtstart": "2024-01-01",
            "cp_day_rule": "fixed_day",
            "cp_bymonthday": 15.0,
        }
    )

    assert result["cp_interval"] == 2
    assert result["cp_bymonthday"] == 15
    assert isinstance(result["cp_bymonthday"], int)


def test_dates_as_date_objects_normalized_to_iso_strings():
    """datetime.date and datetime.datetime are stored as ISO date strings."""
    result = normalize_custom_pattern(
        {
            "cp_freq": "daily",
            "cp_dtstart": date(2024, 1, 1),
            "cp_end_type": "until",
            "cp_until": datetime(2024, 2, 1, 13, 30),
        }
    )

    assert result["cp_dtstart"] == "2024-01-01"
    assert result["cp_until"] == "2024-02-01"


def test_enum_whitespace_and_case_normalized():
    """Enum strings are stripped and lower-cased."""
    result = normalize_custom_pattern(
        {
            "cp_freq": "  YEARLY ",
            "cp_dtstart": " 2024-11-28 ",
            "cp_bymonth": 11,
            "cp_day_rule": "Nth_Weekday",
            "cp_byday_pos": 4,
            "cp_byday_weekday": 3,
            "cp_end_type": " None",
        }
    )

    assert result["cp_freq"] == "yearly"
    assert result["cp_day_rule"] == "nth_weekday"
    assert result["cp_end_type"] == "none"
    assert result["cp_dtstart"] == "2024-11-28"


def test_none_and_empty_string_count_as_not_provided():
    """None and "" (empty YAML values) are ignored, also for misplaced fields."""
    result = normalize_custom_pattern(
        {
            **WEEKLY_MON_WED,
            "cp_interval": "",
            "cp_bymonth": None,
            "cp_until": "",
            "cp_end_type": None,
        }
    )

    assert result == _expected(
        cp_freq="weekly", cp_dtstart="2024-01-01", cp_byday_list=[0, 2]
    )


def test_unknown_keys_in_fields_ignored():
    """Keys outside CP_FIELDS (incl. cp_exdates) are not taken over."""
    result = normalize_custom_pattern(
        {**WEEKLY_MON_WED, "name": "Gym", "cp_exdates": ["2024-01-03"]}
    )

    assert "name" not in result
    assert result["cp_exdates"] == []


# =============================================================================
# Error keys
# =============================================================================


@pytest.mark.parametrize(
    ("fields", "key", "value"),
    [
        ({"cp_dtstart": "2024-01-01"}, "cp_invalid_freq", ""),
        ({**THANKSGIVING, "cp_freq": "hourly"}, "cp_invalid_freq", "hourly"),
        ({**THANKSGIVING, "cp_freq": 3}, "cp_invalid_freq", "3"),
        ({**THANKSGIVING, "cp_interval": 0}, "cp_invalid_interval", "0"),
        ({**THANKSGIVING, "cp_interval": "two"}, "cp_invalid_interval", "two"),
        ({**THANKSGIVING, "cp_interval": 1.5}, "cp_invalid_interval", "1.5"),
        ({**THANKSGIVING, "cp_interval": True}, "cp_invalid_interval", "True"),
        ({**THANKSGIVING, "cp_interval": [1]}, "cp_invalid_interval", "[1]"),
        ({"cp_freq": "daily"}, "cp_invalid_dtstart", ""),
        ({"cp_freq": "daily", "cp_dtstart": "2024-02-30"}, "cp_invalid_dtstart",
         "2024-02-30"),
        ({"cp_freq": "daily", "cp_dtstart": 20240101}, "cp_invalid_dtstart",
         "20240101"),
        ({**THANKSGIVING, "cp_bymonth": None}, "cp_invalid_month", ""),
        ({**THANKSGIVING, "cp_bymonth": 13}, "cp_invalid_month", "13"),
        ({**THANKSGIVING, "cp_day_rule": None}, "cp_invalid_day_rule", ""),
        ({**THANKSGIVING, "cp_day_rule": "first"}, "cp_invalid_day_rule", "first"),
        ({**THANKSGIVING, "cp_byday_pos": None}, "cp_invalid_byday_pos", ""),
        ({**THANKSGIVING, "cp_byday_pos": 5}, "cp_invalid_byday_pos", "5"),
        ({**THANKSGIVING, "cp_byday_weekday": None}, "cp_invalid_weekday", ""),
        ({**THANKSGIVING, "cp_byday_weekday": "thurs"}, "cp_invalid_weekday",
         "thurs"),
        ({**THANKSGIVING, "cp_byday_weekday": 7}, "cp_invalid_weekday", "7"),
        ({**WEEKLY_MON_WED, "cp_byday_list": None}, "cp_invalid_byday_list", ""),
        ({**WEEKLY_MON_WED, "cp_byday_list": []}, "cp_invalid_byday_list", "[]"),
        ({**WEEKLY_MON_WED, "cp_byday_list": " , "}, "cp_invalid_byday_list",
         " , "),
        ({**WEEKLY_MON_WED, "cp_byday_list": ["mon", "funday"]},
         "cp_invalid_byday_list", "funday"),
        ({**WEEKLY_MON_WED, "cp_end_type": "never"}, "cp_invalid_end_type",
         "never"),
        ({**WEEKLY_MON_WED, "cp_end_type": "until"}, "cp_invalid_until", ""),
        ({**WEEKLY_MON_WED, "cp_end_type": "until", "cp_until": "soon"},
         "cp_invalid_until", "soon"),
        ({**WEEKLY_MON_WED, "cp_end_type": "until", "cp_until": "2023-12-31"},
         "cp_invalid_until", "2023-12-31"),
        ({**WEEKLY_MON_WED, "cp_end_type": "count"}, "cp_invalid_count", ""),
        ({**WEEKLY_MON_WED, "cp_end_type": "count", "cp_count": 0},
         "cp_invalid_count", "0"),
    ],
)
def test_invalid_value_raises_error_key_with_value(fields, key, value):
    """Every invalid value raises its translation key with the raw value."""
    err = _raises(fields)

    assert err.key == key
    assert err.placeholders == {"value": value}


def test_fixed_day_without_monthday_raises_invalid_monthday():
    """fixed_day needs cp_bymonthday."""
    err = _raises(
        {
            "cp_freq": "monthly",
            "cp_dtstart": "2024-01-01",
            "cp_day_rule": "fixed_day",
            "cp_bymonthday": 32,
        }
    )

    assert err.key == "cp_invalid_monthday"
    assert err.placeholders == {"value": "32"}


def test_invalid_freq_reported_before_all_other_errors():
    """An invalid freq wins over every other broken field."""
    err = _raises(
        {
            "cp_freq": "hourly",
            "cp_interval": 0,
            "cp_dtstart": "nope",
            "cp_end_type": "never",
        }
    )

    assert err.key == "cp_invalid_freq"


def test_invalid_dtstart_reported_before_missing_month():
    """The anchor date is checked before the frequency-specific fields."""
    err = _raises({"cp_freq": "yearly", "cp_dtstart": "nope"})

    assert err.key == "cp_invalid_dtstart"


def test_invalid_applicable_field_reported_before_not_applicable():
    """Missing required fields are reported before misplaced ones."""
    err = _raises({"cp_freq": "weekly", "cp_dtstart": "2024-01-01", "cp_bymonth": 5})

    assert err.key == "cp_invalid_byday_list"


def test_invalid_end_type_reported_after_pattern_errors():
    """Pattern rules are checked before the end condition."""
    err = _raises({**THANKSGIVING, "cp_bymonth": 0, "cp_end_type": "never"})

    assert err.key == "cp_invalid_month"


@pytest.mark.parametrize(
    ("fields", "field", "freq"),
    [
        ({**WEEKLY_MON_WED, "cp_bymonth": 5}, "cp_bymonth", "weekly"),
        ({**WEEKLY_MON_WED, "cp_day_rule": "fixed_day"}, "cp_day_rule", "weekly"),
        ({"cp_freq": "daily", "cp_dtstart": "2024-01-01", "cp_byday_weekday": 1},
         "cp_byday_weekday", "daily"),
        ({**THANKSGIVING, "cp_bymonthday": 1}, "cp_bymonthday",
         "yearly/nth_weekday"),
        ({**THANKSGIVING, "cp_byday_list": ["mon"]}, "cp_byday_list",
         "yearly/nth_weekday"),
        (
            {
                "cp_freq": "monthly",
                "cp_dtstart": "2024-01-01",
                "cp_day_rule": "fixed_day",
                "cp_bymonthday": 1,
                "cp_byday_pos": 2,
            },
            "cp_byday_pos",
            "monthly/fixed_day",
        ),
        (
            {
                "cp_freq": "monthly",
                "cp_dtstart": "2024-01-01",
                "cp_day_rule": "last_weekday",
                "cp_byday_weekday": 4,
                "cp_bymonth": 3,
            },
            "cp_bymonth",
            "monthly/last_weekday",
        ),
    ],
)
def test_misplaced_pattern_field_raises_not_applicable(fields, field, freq):
    """A provided field outside the chosen freq / day rule is rejected."""
    err = _raises(fields)

    assert err.key == "cp_field_not_applicable"
    assert err.placeholders == {"field": field, "freq": freq}


@pytest.mark.parametrize(
    ("end_fields", "field", "freq"),
    [
        ({"cp_end_type": "count", "cp_count": 3, "cp_until": "2025-01-01"},
         "cp_until", "end=count"),
        ({"cp_until": "2025-01-01"}, "cp_until", "end=none"),
        ({"cp_end_type": "until", "cp_until": "2025-01-01", "cp_count": 3},
         "cp_count", "end=until"),
        ({"cp_count": 3}, "cp_count", "end=none"),
    ],
)
def test_misplaced_end_field_raises_not_applicable(end_fields, field, freq):
    """cp_until / cp_count only apply to their end type."""
    err = _raises({**WEEKLY_MON_WED, **end_fields})

    assert err.key == "cp_field_not_applicable"
    assert err.placeholders == {"field": field, "freq": freq}


def test_until_before_first_occurrence_raises_no_occurrences():
    """until on the anchor date with the first occurrence later yields nothing."""
    fields = {
        **THANKSGIVING,
        "cp_dtstart": "2024-01-01",
        "cp_end_type": "until",
        "cp_until": "2024-01-01",
    }

    err = _raises(fields)

    assert err.key == "cp_no_occurrences"
    assert err.placeholders == {}


def test_impossible_date_raises_no_occurrences():
    """February 30th never exists, so the rule has no occurrence at all."""
    err = _raises(
        {
            "cp_freq": "yearly",
            "cp_dtstart": "2024-01-01",
            "cp_bymonth": 2,
            "cp_day_rule": "fixed_day",
            "cp_bymonthday": 30,
        }
    )

    assert err.key == "cp_no_occurrences"


def test_all_occurrences_excluded_raises_no_occurrences():
    """Existing EXDATEs that remove the only occurrence leave nothing."""
    existing = {**EXISTING_WEEKLY, "cp_exdates": ["2024-01-01"]}

    err = _raises(
        {"cp_byday_list": ["mon"], "cp_end_type": "count", "cp_count": 1},
        existing=existing,
    )

    assert err.key == "cp_no_occurrences"


# =============================================================================
# Update merge
# =============================================================================


def test_update_yearly_to_weekly_drops_yearly_fields():
    """Switching freq drops month, day rule and its dependents."""
    result = normalize_custom_pattern(
        {"cp_freq": "weekly", "cp_byday_list": ["mon"]}, existing=EXISTING_YEARLY
    )

    assert result == _expected(
        cp_freq="weekly", cp_dtstart="2024-11-28", cp_byday_list=[0]
    )


def test_update_yearly_to_monthly_requires_day_rule_again():
    """After a freq switch the old day rule does not survive."""
    err = _raises({"cp_freq": "monthly"}, existing=EXISTING_YEARLY)

    assert err.key == "cp_invalid_day_rule"
    assert err.placeholders == {"value": ""}


def test_update_freq_with_same_value_keeps_fields():
    """Providing the unchanged freq (other case) is not a switch."""
    result = normalize_custom_pattern({"cp_freq": "Yearly"}, existing=EXISTING_YEARLY)

    assert result["cp_bymonth"] == 11
    assert result["cp_byday_pos"] == 4


def test_update_weekly_interval_only_keeps_list():
    """Changing only the interval keeps the weekday list."""
    result = normalize_custom_pattern({"cp_interval": 2}, existing=EXISTING_WEEKLY)

    assert result == _expected(
        cp_freq="weekly",
        cp_interval=2,
        cp_dtstart="2024-01-01",
        cp_byday_list=[0, 2],
    )


def test_update_nth_to_fixed_day_without_monthday_raises_invalid_monthday():
    """Switching the day rule drops position and weekday; monthday is needed."""
    err = _raises({"cp_day_rule": "fixed_day"}, existing=EXISTING_YEARLY)

    assert err.key == "cp_invalid_monthday"
    assert err.placeholders == {"value": ""}


def test_update_nth_to_fixed_day_with_monthday_drops_weekday_fields():
    """The new day rule replaces the old one's fields."""
    result = normalize_custom_pattern(
        {"cp_day_rule": "fixed_day", "cp_bymonthday": 25}, existing=EXISTING_YEARLY
    )

    assert result == _expected(
        cp_freq="yearly",
        cp_dtstart="2024-11-28",
        cp_day_rule="fixed_day",
        cp_bymonth=11,
        cp_bymonthday=25,
    )


def test_update_end_type_until_to_count_drops_until():
    """Changing the end type drops the old until date."""
    existing = {
        **EXISTING_WEEKLY,
        "cp_end_type": "until",
        "cp_until": "2025-01-01",
    }

    result = normalize_custom_pattern(
        {"cp_end_type": "count", "cp_count": 4}, existing=existing
    )

    assert result["cp_end_type"] == "count"
    assert result["cp_count"] == 4
    assert result["cp_until"] is None


def test_update_end_type_count_to_none_drops_count():
    """Changing to no end drops the old count."""
    existing = {**EXISTING_WEEKLY, "cp_end_type": "count", "cp_count": 4}

    result = normalize_custom_pattern({"cp_end_type": "none"}, existing=existing)

    assert result["cp_end_type"] == "none"
    assert result["cp_count"] is None


def test_update_until_only_keeps_end_type():
    """A new until date for an until pattern keeps the end type."""
    existing = {
        **EXISTING_WEEKLY,
        "cp_end_type": "until",
        "cp_until": "2025-01-01",
    }

    result = normalize_custom_pattern({"cp_until": "2026-01-01"}, existing=existing)

    assert result["cp_end_type"] == "until"
    assert result["cp_until"] == "2026-01-01"


def test_update_stale_fields_in_existing_cleared_silently():
    """Leftovers from older option-flow edits are set to None, not rejected."""
    existing = {
        **EXISTING_WEEKLY,
        "cp_bymonth": 11,
        "cp_until": "2025-01-01",
        "cp_count": 7,
    }

    result = normalize_custom_pattern({"cp_interval": 3}, existing=existing)

    assert result["cp_bymonth"] is None
    assert result["cp_until"] is None
    assert result["cp_count"] is None


def test_update_misplaced_field_raises_not_applicable():
    """A provided field that does not fit the existing freq is rejected."""
    err = _raises({"cp_bymonth": 5}, existing=EXISTING_WEEKLY)

    assert err.key == "cp_field_not_applicable"
    assert err.placeholders == {"field": "cp_bymonth", "freq": "weekly"}


def test_update_preserves_exdates_from_existing():
    """cp_exdates of the existing pattern are kept as they are."""
    existing = {**EXISTING_WEEKLY, "cp_exdates": ["2024-01-03"]}

    result = normalize_custom_pattern({"cp_interval": 2}, existing=existing)

    assert result["cp_exdates"] == ["2024-01-03"]
    assert result["cp_exdates"] is not existing["cp_exdates"]


def test_update_result_contains_only_cp_keys():
    """Non-cp keys of entry.data are not copied into the result."""
    result = normalize_custom_pattern({"cp_interval": 2}, existing=EXISTING_YEARLY)

    assert set(result) == {*CP_FIELDS, "cp_exdates"}
    assert result["cp_interval"] == 2


def test_update_without_fields_revalidates_existing():
    """An empty update returns the existing pattern in normalized form."""
    result = normalize_custom_pattern({}, existing=EXISTING_YEARLY)

    assert result == _expected(
        cp_freq="yearly",
        cp_dtstart="2024-11-28",
        cp_day_rule="nth_weekday",
        cp_bymonth=11,
        cp_byday_pos=4,
        cp_byday_weekday=3,
    )


def test_update_end_type_set_on_legacy_data_drops_stale_until():
    """Existing data without cp_end_type: setting one still drops old until."""
    existing = {
        key: value
        for key, value in EXISTING_WEEKLY.items()
        if key != "cp_end_type"
    }
    existing["cp_until"] = "2025-01-01"

    err = _raises({"cp_end_type": "until"}, existing=existing)

    assert err.key == "cp_invalid_until"
    assert err.placeholders == {"value": ""}


def test_until_date_object_before_dtstart_reported_as_iso_value():
    """A date object in the error placeholder is rendered as ISO string."""
    err = _raises(
        {
            **WEEKLY_MON_WED,
            "cp_end_type": "until",
            "cp_until": date(2023, 12, 31),
        }
    )

    assert err.key == "cp_invalid_until"
    assert err.placeholders == {"value": "2023-12-31"}
