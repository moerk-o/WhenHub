"""Tests for #25: custom pattern events in create_event and update_event.

Covered, always through the real service calls:
- create_event for every frequency, with the stored entry data compared to what
  the config flow stores for the same pattern
- weekday names, comma-separated weekday lists, response payload, auto_rename
- update_event merge semantics: a single field keeps the rest, a switch of
  frequency or end condition drops the fields that no longer apply
- notify_on_expiry rules, evaluated against the resulting pattern
- field_not_allowed in both directions (cp_* on other types, dates on a pattern)
- every cp_validation error key reaching the caller as translation_key
- delete_event on a service-created pattern
"""
from __future__ import annotations

from typing import Any
from unittest.mock import patch

import pytest
from freezegun import freeze_time
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry

from custom_components.whenhub.const import (
    DOMAIN,
    SERVICE_CREATE_EVENT,
    SERVICE_DELETE_EVENT,
    SERVICE_UPDATE_EVENT,
)

# Friday, 1 May 2026 — all expected next dates below are relative to this day
NOW = "2026-05-01 12:00:00+00:00"

# Thanksgiving as the service takes it: 4th Thursday of November
THANKSGIVING = {
    "cp_freq": "yearly",
    "cp_dtstart": "2024-11-28",
    "cp_bymonth": 11,
    "cp_day_rule": "nth_weekday",
    "cp_byday_pos": 4,
    "cp_byday_weekday": "thu",
}

# The same pattern as the config flow stores it
THANKSGIVING_DATA = {
    "event_type": "special",
    "special_category": "custom_pattern",
    "cp_freq": "yearly",
    "cp_dtstart": "2024-11-28",
    "cp_interval": 1,
    "cp_bymonth": 11,
    "cp_day_rule": "nth_weekday",
    "cp_byday_pos": 4,
    "cp_byday_weekday": 3,
    "cp_end_type": "none",
    "image_path": "",
    "url": "",
    "memo": "",
}

# Keys that only exist for some frequencies, day rules or end conditions
CONDITIONAL_KEYS = (
    "cp_day_rule",
    "cp_bymonth",
    "cp_byday_pos",
    "cp_byday_weekday",
    "cp_bymonthday",
    "cp_byday_list",
    "cp_until",
    "cp_count",
)


# =============================================================================
# Fixtures and helpers
# =============================================================================


@pytest.fixture
async def whenhub(hass: HomeAssistant) -> None:
    """Load the integration so the services are registered."""
    assert await async_setup_component(hass, DOMAIN, {})
    await hass.async_block_till_done()


async def _create(hass: HomeAssistant, **fields: Any) -> dict[str, Any]:
    """Call create_event and return its response."""
    return await hass.services.async_call(
        DOMAIN, SERVICE_CREATE_EVENT, fields, blocking=True, return_response=True
    )


async def _create_cp(hass: HomeAssistant, name: str, **fields: Any) -> dict[str, Any]:
    """Create a custom pattern event via the service."""
    return await _create(hass, event_type="custom_pattern", name=name, **fields)


async def _update(hass: HomeAssistant, device_id: str, **fields: Any) -> dict[str, Any]:
    """Call update_event for a device and return its response."""
    return await hass.services.async_call(
        DOMAIN,
        SERVICE_UPDATE_EVENT,
        {"device_id": device_id, **fields},
        blocking=True,
        return_response=True,
    )


async def _delete(hass: HomeAssistant, device_id: str) -> dict[str, Any]:
    """Call delete_event for a device and return its response."""
    return await hass.services.async_call(
        DOMAIN,
        SERVICE_DELETE_EVENT,
        {"device_id": device_id},
        blocking=True,
        return_response=True,
    )


def _entry_data(hass: HomeAssistant, entry_id: str) -> dict[str, Any]:
    """Return the stored data of a config entry."""
    return dict(hass.config_entries.async_get_entry(entry_id).data)


async def _add_entry(hass: HomeAssistant, title: str, data: dict) -> MockConfigEntry:
    """Add and set up a config entry directly, as the config flow would."""
    entry = MockConfigEntry(domain=DOMAIN, data=data, title=title, version=2)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _device_id(hass: HomeAssistant, entry_id: str) -> str:
    """Return the device ID of a WhenHub config entry."""
    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), entry_id)
    return device.id


def _count_reloads(hass: HomeAssistant) -> tuple[list[str], Any]:
    """Return a list that records every async_reload, and the patch enabling it."""
    original = hass.config_entries.async_reload
    reloads: list[str] = []

    async def _counting(entry_id: str) -> bool:
        reloads.append(entry_id)
        return await original(entry_id)

    return reloads, patch.object(hass.config_entries, "async_reload", _counting)


async def _create_thanksgiving_in_ui(hass: HomeAssistant) -> dict[str, Any]:
    """Run the config flow for Thanksgiving and return the stored entry data."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    steps = (
        {"event_type": "special"},
        {"special_category": "custom_pattern"},
        {"cp_freq": "yearly", "cp_dtstart": "2024-11-28", "cp_interval": 1},
        {"cp_bymonth": "11", "cp_day_rule": "nth_weekday"},
        {"cp_byday_pos": "4", "cp_byday_weekday": "3"},
        {"cp_end_type": "none"},
        {},
    )
    for step in steps:
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], step
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    return dict(result["result"].data)


# =============================================================================
# create_event
# =============================================================================


@freeze_time(NOW)
class TestCreateCustomPattern:
    """create_event builds the same entry data as the config flow."""

    async def test_yearly_nth_weekday_matches_ui_entry(
        self, hass: HomeAssistant, whenhub
    ):
        """A service-created Thanksgiving equals the one from the config flow.

        The only extra key is notify_on_expiry, which every service-created
        event stores and the options flow writes on its first save anyway.
        """
        ui_data = await _create_thanksgiving_in_ui(hass)
        assert ui_data == THANKSGIVING_DATA

        created = await _create_cp(hass, "Thanksgiving", **THANKSGIVING)

        stored = _entry_data(hass, created["entry_id"])
        assert stored == {**ui_data, "notify_on_expiry": False}
        assert type(stored["cp_bymonth"]) is int
        assert type(stored["cp_byday_weekday"]) is int
        assert type(stored["cp_interval"]) is int

    async def test_created_pattern_is_set_up(self, hass: HomeAssistant, whenhub):
        """The new entry is loaded and its sensors compute the next occurrence."""
        created = await _create_cp(hass, "Thanksgiving", **THANKSGIVING)

        entry = hass.config_entries.async_get_entry(created["entry_id"])
        assert entry.state is ConfigEntryState.LOADED
        state = hass.states.get("sensor.thanksgiving_next_date")
        assert state is not None
        assert "2026-11-26" in state.state

    async def test_monthly_fixed_day(self, hass: HomeAssistant, whenhub):
        """A monthly pattern on the 15th stores only the fields of its path."""
        created = await _create_cp(
            hass,
            "Rent",
            cp_freq="monthly",
            cp_dtstart="2026-01-01",
            cp_day_rule="fixed_day",
            cp_bymonthday=15,
        )

        stored = _entry_data(hass, created["entry_id"])
        assert stored == {
            "event_type": "special",
            "special_category": "custom_pattern",
            "cp_freq": "monthly",
            "cp_dtstart": "2026-01-01",
            "cp_interval": 1,
            "cp_day_rule": "fixed_day",
            "cp_bymonthday": 15,
            "cp_end_type": "none",
            "image_path": "",
            "url": "",
            "memo": "",
            "notify_on_expiry": False,
        }
        assert "2026-05-15" in hass.states.get("sensor.rent_next_date").state

    @pytest.mark.parametrize(
        "byday_list", [["wed", "Monday"], "mon, wed", ["2", "0", "0"], [2, 0]]
    )
    async def test_weekly_with_weekday_names(
        self, hass: HomeAssistant, whenhub, byday_list
    ):
        """Weekdays as names, comma-separated text or numbers end up as ints."""
        created = await _create_cp(
            hass,
            "Training",
            cp_freq="weekly",
            cp_dtstart="2026-01-05",
            cp_interval=2,
            cp_byday_list=byday_list,
        )

        stored = _entry_data(hass, created["entry_id"])
        assert stored["cp_byday_list"] == [0, 2]
        assert stored["cp_interval"] == 2
        for key in CONDITIONAL_KEYS:
            if key != "cp_byday_list":
                assert key not in stored

    async def test_daily_with_count_and_notify(self, hass: HomeAssistant, whenhub):
        """A pattern with an end condition accepts notify_on_expiry."""
        created = await _create_cp(
            hass,
            "Antibiotics",
            cp_freq="daily",
            cp_dtstart="2026-04-28",
            cp_end_type="count",
            cp_count=7,
            notify_on_expiry=True,
        )

        stored = _entry_data(hass, created["entry_id"])
        assert stored["cp_end_type"] == "count"
        assert stored["cp_count"] == 7
        assert stored["notify_on_expiry"] is True
        assert "cp_until" not in stored
        assert "cp_day_rule" not in stored

    async def test_until_date_is_stored_as_iso_string(
        self, hass: HomeAssistant, whenhub
    ):
        """An until end condition stores the date as YYYY-MM-DD."""
        created = await _create_cp(
            hass,
            "School run",
            cp_freq="weekly",
            cp_dtstart="2026-01-05",
            cp_byday_list=["mon", "tue", "wed", "thu", "fri"],
            cp_end_type="until",
            cp_until="2026-07-24",
        )

        stored = _entry_data(hass, created["entry_id"])
        assert stored["cp_until"] == "2026-07-24"
        assert stored["cp_byday_list"] == [0, 1, 2, 3, 4]
        assert "cp_count" not in stored

    async def test_response_payload(self, hass: HomeAssistant, whenhub):
        """The response names the device, entry, title and service event type."""
        created = await _create_cp(hass, "Thanksgiving", **THANKSGIVING)

        assert set(created) == {"device_id", "entry_id", "name", "event_type"}
        assert created["event_type"] == "custom_pattern"
        assert created["name"] == "Thanksgiving"
        assert created["device_id"] == _device_id(hass, created["entry_id"])

    async def test_generic_fields_and_auto_rename(self, hass: HomeAssistant, whenhub):
        """image_path, url, memo and auto_rename work as for other types."""
        await _create_cp(hass, "Thanksgiving", **THANKSGIVING)

        created = await _create_cp(
            hass,
            "Thanksgiving",
            auto_rename=True,
            image_path="/local/turkey.png",
            url="https://example.com",
            memo="Buy a turkey",
            **THANKSGIVING,
        )

        assert created["name"] == "Thanksgiving 2"
        stored = _entry_data(hass, created["entry_id"])
        assert stored["image_path"] == "/local/turkey.png"
        assert stored["url"] == "https://example.com"
        assert stored["memo"] == "Buy a turkey"

    async def test_name_exists(self, hass: HomeAssistant, whenhub):
        """Without auto_rename a taken name is rejected."""
        await _create_cp(hass, "Thanksgiving", **THANKSGIVING)

        with pytest.raises(ServiceValidationError) as err:
            await _create_cp(hass, "Thanksgiving", **THANKSGIVING)

        assert err.value.translation_key == "name_exists"


@freeze_time(NOW)
class TestCreateCustomPatternErrors:
    """Rejected create_event calls for custom patterns."""

    @pytest.mark.parametrize(
        "field",
        [
            {"start_date": "2026-07-12"},
            {"target_date": "2026-07-12"},
            {"target_date_entity": "sensor.some_date"},
            {"special_type": "easter"},
            {"dst_region": "eu"},
        ],
    )
    async def test_field_of_another_type(self, hass: HomeAssistant, whenhub, field):
        """Dates, date entities, holidays and DST fields do not belong here."""
        with pytest.raises(ServiceValidationError) as err:
            await _create_cp(hass, "Thanksgiving", **THANKSGIVING, **field)

        assert err.value.translation_key == "field_not_allowed"
        assert err.value.translation_placeholders == {
            "field": next(iter(field)),
            "event_type": "custom_pattern",
        }
        assert hass.config_entries.async_entries(DOMAIN) == []

    async def test_notify_without_end_condition(self, hass: HomeAssistant, whenhub):
        """A pattern that repeats forever cannot expire."""
        with pytest.raises(ServiceValidationError) as err:
            await _create_cp(
                hass, "Thanksgiving", notify_on_expiry=True, **THANKSGIVING
            )

        assert err.value.translation_key == "notify_not_supported"
        assert err.value.translation_placeholders == {"event_type": "custom_pattern"}
        assert hass.config_entries.async_entries(DOMAIN) == []

    async def test_notify_false_without_end_condition(
        self, hass: HomeAssistant, whenhub
    ):
        """``notify_on_expiry: false`` is accepted for an endless pattern."""
        created = await _create_cp(
            hass, "Thanksgiving", notify_on_expiry=False, **THANKSGIVING
        )

        assert _entry_data(hass, created["entry_id"])["notify_on_expiry"] is False

    async def test_cp_field_on_another_type(self, hass: HomeAssistant, whenhub):
        """A milestone does not take pattern fields."""
        with pytest.raises(ServiceValidationError) as err:
            await _create(
                hass,
                event_type="milestone",
                name="Launch",
                target_date="2026-06-01",
                cp_freq="yearly",
            )

        assert err.value.translation_key == "field_not_allowed"
        assert err.value.translation_placeholders == {
            "field": "cp_freq",
            "event_type": "milestone",
        }

    @pytest.mark.parametrize(
        ("fields", "key"),
        [
            pytest.param(
                {"cp_dtstart": "2026-01-01"}, "cp_invalid_freq", id="freq_missing"
            ),
            pytest.param(
                {"cp_freq": "hourly", "cp_dtstart": "2026-01-01"},
                "cp_invalid_freq",
                id="freq_unknown",
            ),
            pytest.param(
                {"cp_freq": "daily", "cp_dtstart": "2026-01-01", "cp_interval": 0},
                "cp_invalid_interval",
                id="interval_zero",
            ),
            pytest.param({"cp_freq": "daily"}, "cp_invalid_dtstart", id="no_dtstart"),
            pytest.param(
                {"cp_freq": "daily", "cp_dtstart": "2026-13-01"},
                "cp_invalid_dtstart",
                id="dtstart_invalid",
            ),
            pytest.param(
                {
                    "cp_freq": "yearly",
                    "cp_dtstart": "2026-01-01",
                    "cp_day_rule": "fixed_day",
                    "cp_bymonthday": 1,
                },
                "cp_invalid_month",
                id="month_missing",
            ),
            pytest.param(
                {
                    "cp_freq": "yearly",
                    "cp_dtstart": "2026-01-01",
                    "cp_bymonth": 13,
                    "cp_day_rule": "fixed_day",
                    "cp_bymonthday": 1,
                },
                "cp_invalid_month",
                id="month_13",
            ),
            pytest.param(
                {
                    "cp_freq": "monthly",
                    "cp_dtstart": "2026-01-01",
                    "cp_day_rule": "first_day",
                },
                "cp_invalid_day_rule",
                id="day_rule_unknown",
            ),
            pytest.param(
                {
                    "cp_freq": "monthly",
                    "cp_dtstart": "2026-01-01",
                    "cp_day_rule": "nth_weekday",
                    "cp_byday_pos": 5,
                    "cp_byday_weekday": "mon",
                },
                "cp_invalid_byday_pos",
                id="byday_pos_5",
            ),
            pytest.param(
                {
                    "cp_freq": "monthly",
                    "cp_dtstart": "2026-01-01",
                    "cp_day_rule": "last_weekday",
                    "cp_byday_weekday": "funday",
                },
                "cp_invalid_weekday",
                id="weekday_unknown",
            ),
            pytest.param(
                {
                    "cp_freq": "monthly",
                    "cp_dtstart": "2026-01-01",
                    "cp_day_rule": "fixed_day",
                    "cp_bymonthday": 32,
                },
                "cp_invalid_monthday",
                id="monthday_32",
            ),
            pytest.param(
                {"cp_freq": "weekly", "cp_dtstart": "2026-01-01"},
                "cp_invalid_byday_list",
                id="byday_list_missing",
            ),
            pytest.param(
                {
                    "cp_freq": "weekly",
                    "cp_dtstart": "2026-01-01",
                    "cp_byday_list": ["mon", "someday"],
                },
                "cp_invalid_byday_list",
                id="byday_list_unknown_day",
            ),
            pytest.param(
                {
                    "cp_freq": "weekly",
                    "cp_dtstart": "2026-01-01",
                    "cp_byday_list": ["mon"],
                    "cp_bymonth": 11,
                },
                "cp_field_not_applicable",
                id="bymonth_on_weekly",
            ),
            pytest.param(
                {
                    "cp_freq": "daily",
                    "cp_dtstart": "2026-01-01",
                    "cp_end_type": "never",
                },
                "cp_invalid_end_type",
                id="end_type_unknown",
            ),
            pytest.param(
                {
                    "cp_freq": "daily",
                    "cp_dtstart": "2026-01-01",
                    "cp_end_type": "until",
                    "cp_until": "2025-12-31",
                },
                "cp_invalid_until",
                id="until_before_dtstart",
            ),
            pytest.param(
                {
                    "cp_freq": "daily",
                    "cp_dtstart": "2026-01-01",
                    "cp_end_type": "count",
                    "cp_count": 0,
                },
                "cp_invalid_count",
                id="count_zero",
            ),
            pytest.param(
                {
                    "cp_freq": "daily",
                    "cp_dtstart": "2026-01-01",
                    "cp_count": 5,
                },
                "cp_field_not_applicable",
                id="count_without_end_type",
            ),
            pytest.param(
                {
                    "cp_freq": "monthly",
                    "cp_dtstart": "2026-01-16",
                    "cp_day_rule": "fixed_day",
                    "cp_bymonthday": 15,
                    "cp_end_type": "until",
                    "cp_until": "2026-01-31",
                },
                "cp_no_occurrences",
                id="no_occurrence_before_until",
            ),
        ],
    )
    async def test_validation_error_keys(
        self, hass: HomeAssistant, whenhub, fields, key
    ):
        """Every cp_validation error reaches the caller as translation_key."""
        with pytest.raises(ServiceValidationError) as err:
            await _create_cp(hass, "Broken", **fields)

        assert err.value.translation_key == key
        assert err.value.translation_domain == DOMAIN
        assert all(
            isinstance(value, str)
            for value in err.value.translation_placeholders.values()
        )
        assert hass.config_entries.async_entries(DOMAIN) == []

    async def test_field_not_applicable_placeholders(
        self, hass: HomeAssistant, whenhub
    ):
        """The message names the field and the chosen frequency."""
        with pytest.raises(ServiceValidationError) as err:
            await _create_cp(
                hass,
                "Broken",
                cp_freq="weekly",
                cp_dtstart="2026-01-01",
                cp_byday_list=["mon"],
                cp_bymonth=11,
            )

        assert err.value.translation_placeholders["field"] == "cp_bymonth"
        assert "weekly" in err.value.translation_placeholders["freq"]


# =============================================================================
# update_event
# =============================================================================


@freeze_time(NOW)
class TestUpdateCustomPattern:
    """update_event merges cp_* fields into the stored pattern."""

    async def test_single_field_keeps_the_rest(self, hass: HomeAssistant, whenhub):
        """Changing the occurrence leaves every other field as it was."""
        entry = await _add_entry(hass, "Thanksgiving", dict(THANKSGIVING_DATA))

        response = await _update(
            hass, _device_id(hass, entry.entry_id), cp_byday_pos=3
        )

        assert response["changed"] == {"cp_byday_pos": {"old": 4, "new": 3}}
        assert _entry_data(hass, entry.entry_id) == {
            **THANKSGIVING_DATA,
            "cp_byday_pos": 3,
        }
        # 3rd Thursday of November 2026
        assert "2026-11-19" in hass.states.get("sensor.thanksgiving_next_date").state

    async def test_switch_yearly_to_weekly_drops_stale_fields(
        self, hass: HomeAssistant, whenhub
    ):
        """Month, day rule and weekday of the yearly pattern do not survive."""
        entry = await _add_entry(hass, "Thanksgiving", dict(THANKSGIVING_DATA))

        response = await _update(
            hass,
            _device_id(hass, entry.entry_id),
            cp_freq="weekly",
            cp_byday_list=["mon", "wed"],
        )

        stored = _entry_data(hass, entry.entry_id)
        assert stored["cp_freq"] == "weekly"
        assert stored["cp_byday_list"] == [0, 2]
        assert stored["cp_dtstart"] == "2024-11-28"
        assert stored["cp_interval"] == 1
        for key in ("cp_bymonth", "cp_day_rule", "cp_byday_pos", "cp_byday_weekday"):
            assert key not in stored
            assert response["changed"][key]["new"] is None
        assert response["changed"]["cp_freq"] == {"old": "yearly", "new": "weekly"}
        assert response["changed"]["cp_byday_list"] == {"old": None, "new": [0, 2]}
        # Next Monday after Friday, 1 May 2026
        assert "2026-05-04" in hass.states.get("sensor.thanksgiving_next_date").state

    async def test_switch_day_rule_drops_stale_fields(
        self, hass: HomeAssistant, whenhub
    ):
        """nth_weekday -> fixed_day drops occurrence and weekday."""
        entry = await _add_entry(hass, "Thanksgiving", dict(THANKSGIVING_DATA))

        await _update(
            hass,
            _device_id(hass, entry.entry_id),
            cp_day_rule="fixed_day",
            cp_bymonthday=26,
        )

        stored = _entry_data(hass, entry.entry_id)
        assert stored["cp_day_rule"] == "fixed_day"
        assert stored["cp_bymonthday"] == 26
        assert stored["cp_bymonth"] == 11
        assert "cp_byday_pos" not in stored
        assert "cp_byday_weekday" not in stored

    async def test_same_values_change_nothing(self, hass: HomeAssistant, whenhub):
        """Sending the stored pattern again neither writes nor reloads."""
        entry = await _add_entry(hass, "Thanksgiving", dict(THANKSGIVING_DATA))
        device_id = _device_id(hass, entry.entry_id)
        reloads, counting = _count_reloads(hass)

        with counting:
            response = await _update(hass, device_id, **THANKSGIVING)

        assert response["changed"] == {}
        assert reloads == []
        assert _entry_data(hass, entry.entry_id) == THANKSGIVING_DATA

    async def test_change_reloads_once(self, hass: HomeAssistant, whenhub):
        """A pattern change reloads the entry exactly once."""
        entry = await _add_entry(hass, "Thanksgiving", dict(THANKSGIVING_DATA))
        device_id = _device_id(hass, entry.entry_id)
        reloads, counting = _count_reloads(hass)

        with counting:
            await _update(hass, device_id, cp_interval=2)
            await hass.async_block_till_done()

        assert reloads == [entry.entry_id]

    async def test_response_payload(self, hass: HomeAssistant, whenhub):
        """The response carries device, title and the changed fields."""
        entry = await _add_entry(hass, "Thanksgiving", dict(THANKSGIVING_DATA))
        device_id = _device_id(hass, entry.entry_id)

        response = await _update(
            hass, device_id, name="Turkey day", cp_byday_weekday="fri"
        )

        assert response == {
            "device_id": device_id,
            "name": "Turkey day",
            "changed": {
                "cp_byday_weekday": {"old": 3, "new": 4},
                "name": {"old": "Thanksgiving", "new": "Turkey day"},
            },
        }

    async def test_add_end_condition_with_notify(self, hass: HomeAssistant, whenhub):
        """An end condition and notify_on_expiry can be set in one call."""
        entry = await _add_entry(hass, "Thanksgiving", dict(THANKSGIVING_DATA))

        response = await _update(
            hass,
            _device_id(hass, entry.entry_id),
            cp_end_type="count",
            cp_count=3,
            notify_on_expiry=True,
        )

        stored = _entry_data(hass, entry.entry_id)
        assert stored["cp_end_type"] == "count"
        assert stored["cp_count"] == 3
        assert stored["notify_on_expiry"] is True
        assert response["changed"]["notify_on_expiry"] == {"old": None, "new": True}

    async def test_switch_end_condition_drops_old_value(
        self, hass: HomeAssistant, whenhub
    ):
        """count -> until removes cp_count."""
        entry = await _add_entry(
            hass,
            "Thanksgiving",
            {**THANKSGIVING_DATA, "cp_end_type": "count", "cp_count": 3},
        )

        await _update(
            hass,
            _device_id(hass, entry.entry_id),
            cp_end_type="until",
            cp_until="2030-12-31",
        )

        stored = _entry_data(hass, entry.entry_id)
        assert stored["cp_until"] == "2030-12-31"
        assert "cp_count" not in stored

    async def test_removing_the_end_switches_notify_off(
        self, hass: HomeAssistant, whenhub
    ):
        """A pattern that no longer ends cannot keep its expiry notification."""
        entry = await _add_entry(
            hass,
            "Thanksgiving",
            {
                **THANKSGIVING_DATA,
                "cp_end_type": "count",
                "cp_count": 3,
                "notify_on_expiry": True,
            },
        )

        response = await _update(
            hass, _device_id(hass, entry.entry_id), cp_end_type="none"
        )

        stored = _entry_data(hass, entry.entry_id)
        assert stored["notify_on_expiry"] is False
        assert "cp_count" not in stored
        assert response["changed"]["notify_on_expiry"] == {"old": True, "new": False}

    async def test_exdates_are_kept(self, hass: HomeAssistant, whenhub):
        """Excluded dates have no service field and survive an update."""
        entry = await _add_entry(
            hass,
            "Thanksgiving",
            {**THANKSGIVING_DATA, "cp_exdates": ["2027-11-25"]},
        )

        response = await _update(
            hass, _device_id(hass, entry.entry_id), cp_byday_pos=3
        )

        assert _entry_data(hass, entry.entry_id)["cp_exdates"] == ["2027-11-25"]
        assert "cp_exdates" not in response["changed"]

    async def test_service_created_pattern_can_be_updated(
        self, hass: HomeAssistant, whenhub
    ):
        """create_event followed by update_event on the returned device."""
        created = await _create_cp(hass, "Thanksgiving", **THANKSGIVING)

        response = await _update(hass, created["device_id"], cp_interval=2)

        assert response["changed"] == {"cp_interval": {"old": 1, "new": 2}}


@freeze_time(NOW)
class TestUpdateCustomPatternErrors:
    """Rejected update_event calls involving pattern fields."""

    async def test_validation_error_leaves_entry_unchanged(
        self, hass: HomeAssistant, whenhub
    ):
        """A field that does not fit the stored pattern is rejected."""
        entry = await _add_entry(
            hass,
            "Training",
            {
                "event_type": "special",
                "special_category": "custom_pattern",
                "cp_freq": "weekly",
                "cp_dtstart": "2026-01-05",
                "cp_interval": 1,
                "cp_byday_list": [0],
                "cp_end_type": "none",
            },
        )
        before = _entry_data(hass, entry.entry_id)

        with pytest.raises(ServiceValidationError) as err:
            await _update(hass, _device_id(hass, entry.entry_id), cp_bymonth=11)

        assert err.value.translation_key == "cp_field_not_applicable"
        assert _entry_data(hass, entry.entry_id) == before

    async def test_invalid_value(self, hass: HomeAssistant, whenhub):
        """A bad value for a stored pattern raises the field's error key."""
        entry = await _add_entry(hass, "Thanksgiving", dict(THANKSGIVING_DATA))

        with pytest.raises(ServiceValidationError) as err:
            await _update(hass, _device_id(hass, entry.entry_id), cp_byday_pos=7)

        assert err.value.translation_key == "cp_invalid_byday_pos"
        assert err.value.translation_placeholders == {"value": "7"}

    async def test_switch_freq_without_its_fields(self, hass: HomeAssistant, whenhub):
        """yearly -> weekly without weekdays: the stale fields do not fill in."""
        entry = await _add_entry(hass, "Thanksgiving", dict(THANKSGIVING_DATA))

        with pytest.raises(ServiceValidationError) as err:
            await _update(hass, _device_id(hass, entry.entry_id), cp_freq="weekly")

        assert err.value.translation_key == "cp_invalid_byday_list"

    @pytest.mark.parametrize(
        ("event_type", "fields"),
        [
            ("milestone", {"target_date": "2026-06-01"}),
            ("trip", {"start_date": "2026-07-12", "end_date": "2026-07-26"}),
            ("anniversary", {"target_date": "1983-04-17"}),
        ],
    )
    async def test_cp_field_on_another_type(
        self, hass: HomeAssistant, whenhub, event_type, fields
    ):
        """Pattern fields on a non-pattern event are rejected."""
        created = await _create(hass, event_type=event_type, name="Other", **fields)

        with pytest.raises(ServiceValidationError) as err:
            await _update(hass, created["device_id"], cp_interval=2)

        assert err.value.translation_key == "field_not_allowed"
        assert err.value.translation_placeholders == {
            "field": "cp_interval",
            "event_type": event_type,
        }

    async def test_date_on_a_pattern(self, hass: HomeAssistant, whenhub):
        """A pattern has no target date."""
        entry = await _add_entry(hass, "Thanksgiving", dict(THANKSGIVING_DATA))

        with pytest.raises(ServiceValidationError) as err:
            await _update(
                hass, _device_id(hass, entry.entry_id), target_date="2026-06-01"
            )

        assert err.value.translation_key == "field_not_allowed"

    async def test_notify_on_endless_pattern(self, hass: HomeAssistant, whenhub):
        """notify_on_expiry needs an end condition in the resulting pattern."""
        entry = await _add_entry(hass, "Thanksgiving", dict(THANKSGIVING_DATA))

        with pytest.raises(ServiceValidationError) as err:
            await _update(
                hass, _device_id(hass, entry.entry_id), notify_on_expiry=True
            )

        assert err.value.translation_key == "notify_not_supported"

    async def test_notify_while_removing_the_end(self, hass: HomeAssistant, whenhub):
        """Removing the end and asking for a notification contradict each other."""
        entry = await _add_entry(
            hass,
            "Thanksgiving",
            {**THANKSGIVING_DATA, "cp_end_type": "count", "cp_count": 3},
        )

        with pytest.raises(ServiceValidationError) as err:
            await _update(
                hass,
                _device_id(hass, entry.entry_id),
                cp_end_type="none",
                notify_on_expiry=True,
            )

        assert err.value.translation_key == "notify_not_supported"


# =============================================================================
# delete_event
# =============================================================================


@freeze_time(NOW)
class TestDeleteCustomPattern:
    """delete_event removes a service-created pattern completely."""

    async def test_delete_service_created_pattern(self, hass: HomeAssistant, whenhub):
        """Entry, device and entities are gone; the response names the type."""
        created = await _create_cp(hass, "Thanksgiving", **THANKSGIVING)
        entities = er.async_entries_for_config_entry(
            er.async_get(hass), created["entry_id"]
        )
        assert entities

        response = await _delete(hass, created["device_id"])

        assert response["event_type"] == "custom_pattern"
        assert response["name"] == "Thanksgiving"
        assert sorted(response["removed_entities"]) == sorted(
            entity.entity_id for entity in entities
        )
        assert hass.config_entries.async_get_entry(created["entry_id"]) is None
        assert dr.async_get(hass).async_get(created["device_id"]) is None
