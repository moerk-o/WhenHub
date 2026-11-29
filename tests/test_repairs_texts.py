"""Tests for #49: Repairs texts per event type with localized dates.

- Every translation key the code can create exists under "issues" in en.json and
  de.json, with the confirm step of the fix flow for the fixable ones.
- Both languages use exactly the placeholders the code passes.
- Dates are passed as day/month/year parts, never as a formatted string.
- WhenHubRepairsFlow driven through the Home Assistant repairs flow manager: OK
  removes the entry (milestone and custom pattern).
"""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from homeassistant.core import HomeAssistant, State
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import UpdateFailed
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.repairs import (
    process_repair_fix_flow,
    start_repair_fix_flow,
)

from custom_components.whenhub import _create_entity_source_issue
from custom_components.whenhub.const import (
    CONF_CP_BYDAY_LIST,
    CONF_CP_DAY_RULE,
    CONF_CP_DTSTART,
    CONF_CP_END_TYPE,
    CONF_CP_FREQ,
    CONF_CP_INTERVAL,
    CONF_CP_UNTIL,
    CONF_END_DATE,
    CONF_END_DATE_ENTITY_ID,
    CONF_END_DATE_USE_ENTITY,
    CONF_EVENT_DATE_ENTITY_ID,
    CONF_EVENT_DATE_USE_ENTITY,
    CONF_NOTIFY_ON_EXPIRY,
    CONF_SPECIAL_CATEGORY,
    CONF_START_DATE,
    CONF_START_DATE_ENTITY_ID,
    CONF_START_DATE_USE_ENTITY,
    CONF_TARGET_DATE,
    DOMAIN,
    EVENT_TYPE_MILESTONE,
    EVENT_TYPE_SPECIAL,
    EVENT_TYPE_TRIP,
)
from custom_components.whenhub.coordinator import (
    WhenHubCoordinator,
    repair_date_placeholders,
)
from custom_components.whenhub.repairs import _CONFIRM_PLACEHOLDERS

INTEGRATION_DIR = Path(__file__).resolve().parents[1] / "custom_components" / "whenhub"
TRANSLATIONS_DIR = INTEGRATION_DIR / "translations"
LANGUAGES = ["en", "de"]
TODAY = date(2026, 5, 1)


def _issues(lang: str) -> dict:
    data = json.loads((TRANSLATIONS_DIR / f"{lang}.json").read_text(encoding="utf-8"))
    return data["issues"]


def _placeholders(*texts: str) -> set[str]:
    return {name for text in texts for name in re.findall(r"{(\w+)}", text)}


# ---------------------------------------------------------------------------
# Drive the code paths that create issues and capture what they pass
# ---------------------------------------------------------------------------


class _FakeEntry:
    def __init__(self, data: dict | None = None) -> None:
        self.entry_id = "entry1"
        self.title = "My Event"
        self.data = data or {}


def _coordinator(event_type: str, event_data: dict, hass=None) -> WhenHubCoordinator:
    coord = object.__new__(WhenHubCoordinator)
    coord.hass = hass or MagicMock()
    coord.config_entry = _FakeEntry()
    coord.event_type = event_type
    coord.event_data = event_data
    return coord


def _cp_expired_data() -> dict:
    """Weekly on Monday, ended 2024-01-01 (a Monday)."""
    return {
        CONF_SPECIAL_CATEGORY: "custom_pattern",
        CONF_CP_FREQ: "weekly",
        CONF_CP_INTERVAL: 1,
        CONF_CP_DTSTART: "2020-01-06",
        CONF_CP_DAY_RULE: "fixed_day",
        CONF_CP_BYDAY_LIST: [0],
        CONF_CP_END_TYPE: "until",
        CONF_CP_UNTIL: "2024-01-01",
        CONF_NOTIFY_ON_EXPIRY: True,
    }


def _capture_expiry(event_type: str, event_data: dict) -> dict:
    coord = _coordinator(event_type, event_data)
    with (
        patch("custom_components.whenhub.coordinator.async_create_issue") as create,
        patch("custom_components.whenhub.coordinator.async_delete_issue"),
    ):
        coord._check_expiry_repair(TODAY)
    create.assert_called_once()
    return create.call_args[1]


def _capture_date_order() -> dict:
    hass = MagicMock()
    hass.states.get.return_value = State(
        "sensor.end", "2026-07-01", {"device_class": "date"}
    )
    coord = _coordinator(
        EVENT_TYPE_TRIP,
        {
            CONF_START_DATE: "2026-07-10",
            CONF_END_DATE_USE_ENTITY: True,
            CONF_END_DATE_ENTITY_ID: "sensor.end",
        },
        hass,
    )
    with (
        patch("custom_components.whenhub.coordinator.async_create_issue") as create,
        patch("custom_components.whenhub.coordinator.async_delete_issue"),
        pytest.raises(UpdateFailed),
    ):
        coord._calculate_trip_data(TODAY)
    create.assert_called_once()
    return create.call_args[1]


def _capture_entity_source(event_type: str, data: dict) -> dict:
    entry = _FakeEntry({"event_type": event_type, **data})
    with patch("custom_components.whenhub.async_create_issue") as create:
        _create_entity_source_issue(MagicMock(), entry, "sensor.src")
    create.assert_called_once()
    return create.call_args[1]


_EVENT_DATE_SOURCE = {
    CONF_EVENT_DATE_USE_ENTITY: True,
    CONF_EVENT_DATE_ENTITY_ID: "sensor.src",
}
_START_DATE_SOURCE = {
    CONF_START_DATE_USE_ENTITY: True,
    CONF_START_DATE_ENTITY_ID: "sensor.src",
}

SCENARIOS = {
    "expired_trip": lambda: _capture_expiry(
        EVENT_TYPE_TRIP, {CONF_END_DATE: "2024-12-31", CONF_NOTIFY_ON_EXPIRY: True}
    ),
    "expired_milestone": lambda: _capture_expiry(
        EVENT_TYPE_MILESTONE,
        {CONF_TARGET_DATE: "2023-06-15", CONF_NOTIFY_ON_EXPIRY: True},
    ),
    "expired_custom_pattern": lambda: _capture_expiry(
        EVENT_TYPE_SPECIAL, _cp_expired_data()
    ),
    "date_order_invalid": _capture_date_order,
    "entity_source_deleted_trip": lambda: _capture_entity_source(
        "trip", _START_DATE_SOURCE
    ),
    "entity_source_deleted_milestone": lambda: _capture_entity_source(
        "milestone", _EVENT_DATE_SOURCE
    ),
    "entity_source_deleted_anniversary": lambda: _capture_entity_source(
        "anniversary", _EVENT_DATE_SOURCE
    ),
}


# ---------------------------------------------------------------------------
# Translation keys and placeholders
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("expected_key", SCENARIOS)
def test_code_creates_the_expected_translation_key(expected_key):
    assert SCENARIOS[expected_key]()["translation_key"] == expected_key


@pytest.mark.parametrize("lang", LANGUAGES)
def test_translations_contain_exactly_the_keys_the_code_creates(lang):
    """No missing key, and no stale one (e.g. the former expired_event)."""
    assert set(_issues(lang)) == set(SCENARIOS)


@pytest.mark.parametrize("lang", LANGUAGES)
@pytest.mark.parametrize("key", SCENARIOS)
def test_translation_uses_exactly_the_passed_placeholders(lang, key):
    call = SCENARIOS[key]()
    passed = set(call["translation_placeholders"])
    issue = _issues(lang)[key]

    if call["is_fixable"]:
        confirm = issue["fix_flow"]["step"]["confirm"]
        texts = (issue["title"], confirm["title"], confirm["description"])
        # The fix flow passes the same placeholders on to the confirm step
        assert set(_CONFIRM_PLACEHOLDERS) == passed
        assert passed <= set(call["data"])
    else:
        assert "fix_flow" not in issue
        texts = (issue["title"], issue["description"])

    assert _placeholders(*texts) == passed, f"{lang}: {key}"


@pytest.mark.parametrize("key", SCENARIOS)
def test_no_formatted_date_is_passed(key):
    """Dates arrive in parts; the translation composes the format."""
    placeholders = SCENARIOS[key]()["translation_placeholders"]
    assert not any(re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) for v in placeholders.values())


def test_date_order_passes_start_and_end_parts():
    assert _capture_date_order()["translation_placeholders"] == {
        "event_name": "My Event",
        "start_day": "10",
        "start_month": "07",
        "start_year": "2026",
        "end_day": "01",
        "end_month": "07",
        "end_year": "2026",
    }


@pytest.mark.parametrize(
    ("lang", "date_format"),
    [("de", "{day}.{month}.{year}"), ("en", "{year}-{month}-{day}")],
)
def test_each_language_composes_its_date_format(lang, date_format):
    issues = _issues(lang)
    for key in ("expired_trip", "expired_milestone", "expired_custom_pattern"):
        assert date_format in issues[key]["fix_flow"]["step"]["confirm"]["description"]
    description = issues["date_order_invalid"]["description"]
    assert date_format.replace("{", "{start_") in description
    assert date_format.replace("{", "{end_") in description


def test_date_parts_are_zero_padded():
    assert repair_date_placeholders(date(2026, 3, 7)) == {
        "day": "07",
        "month": "03",
        "year": "2026",
    }


def test_missing_date_gives_empty_parts():
    assert repair_date_placeholders(None, "end_") == {
        "end_day": "",
        "end_month": "",
        "end_year": "",
    }


# ---------------------------------------------------------------------------
# Fix flow through the Home Assistant repairs flow manager
# ---------------------------------------------------------------------------


async def _setup_repairs(hass: HomeAssistant, hass_client):
    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, "repairs", {})
    await hass.async_block_till_done()
    return await hass_client()


async def _confirm_fix_flow(client, issue_id: str, placeholders: dict) -> None:
    result = await start_repair_fix_flow(client, DOMAIN, issue_id)
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "confirm"
    assert result["description_placeholders"] == placeholders

    result = await process_repair_fix_flow(client, result["flow_id"], json={})
    assert result["type"] == FlowResultType.CREATE_ENTRY


@pytest.mark.parametrize(
    ("data", "translation_key", "placeholders"),
    [
        (
            {
                "event_type": EVENT_TYPE_MILESTONE,
                CONF_TARGET_DATE: "2020-08-26",
                "image_path": "",
                CONF_NOTIFY_ON_EXPIRY: True,
            },
            "expired_milestone",
            {"event_name": "Einschulung", "day": "26", "month": "08", "year": "2020"},
        ),
        (
            {"event_type": EVENT_TYPE_SPECIAL, "image_path": "", **_cp_expired_data()},
            "expired_custom_pattern",
            {"event_name": "Einschulung", "day": "01", "month": "01", "year": "2024"},
        ),
    ],
    ids=["milestone", "custom_pattern"],
)
async def test_confirm_removes_the_entry(
    hass: HomeAssistant, hass_client, data, translation_key, placeholders
):
    client = await _setup_repairs(hass, hass_client)
    entry = MockConfigEntry(domain=DOMAIN, data=data, title="Einschulung", version=2)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    issue_id = f"expired_{entry.entry_id}"
    issue = ir.async_get(hass).async_get_issue(DOMAIN, issue_id)
    assert issue is not None
    assert issue.is_fixable
    assert issue.translation_key == translation_key
    assert issue.translation_placeholders == placeholders

    await _confirm_fix_flow(client, issue_id, placeholders)
    await hass.async_block_till_done()

    assert hass.config_entries.async_get_entry(entry.entry_id) is None
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None


async def test_confirm_with_an_already_removed_entry(hass: HomeAssistant, hass_client):
    """The flow still finishes and clears the issue when the entry is gone."""
    client = await _setup_repairs(hass, hass_client)
    placeholders = {"event_name": "Gone", "day": "", "month": "", "year": ""}
    ir.async_create_issue(
        hass,
        DOMAIN,
        "expired_missing",
        is_fixable=True,
        severity=ir.IssueSeverity.WARNING,
        translation_key="expired_milestone",
        translation_placeholders=placeholders,
        data={"entry_id": "missing", **placeholders},
    )

    await _confirm_fix_flow(client, "expired_missing", placeholders)

    assert ir.async_get(hass).async_get_issue(DOMAIN, "expired_missing") is None
