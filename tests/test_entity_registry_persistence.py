"""Entity registry entries survive reloads (#36).

`async_unload_entry` used to remove every registry entry of the config entry.
Unload runs on every reload — after each options flow and each
`whenhub.update_event` call — so user customizations (entity ID, area,
disabled state) were lost whenever an event was edited.

These tests pin the fixed behaviour: customizations survive both reload
paths, entities that are no longer provided (the conditional URL / Memo
sensors) are removed explicitly, and removing the entry still removes all of
its registry entries.
"""
from __future__ import annotations

from typing import Any

import pytest
from freezegun import freeze_time
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component

from custom_components.whenhub.const import (
    DOMAIN,
    SERVICE_CREATE_EVENT,
    SERVICE_UPDATE_EVENT,
)

DAYS_UNTIL = "sensor.deadline_days_until"
MEMO = "sensor.deadline_memo"
URL = "sensor.deadline_url"
CUSTOM_ID = "sensor.wedding_countdown"


@pytest.fixture(autouse=True)
def _frozen_time():
    """Keep the date fixed so every test sees the same future milestone."""
    with freeze_time("2026-05-01 12:00:00+00:00"):
        yield


@pytest.fixture
async def event(hass: HomeAssistant) -> dict[str, Any]:
    """Create the milestone 'Deadline' with a memo and a URL."""
    assert await async_setup_component(hass, DOMAIN, {})
    await hass.async_block_till_done()
    return await hass.services.async_call(
        DOMAIN,
        SERVICE_CREATE_EVENT,
        {
            "event_type": "milestone",
            "name": "Deadline",
            "target_date": "2026-06-01",
            "memo": "Bring cake",
            "url": "https://example.com",
        },
        blocking=True,
        return_response=True,
    )


async def _update(hass: HomeAssistant, device_id: str, **fields: Any) -> None:
    """Call whenhub.update_event (reloads the entry)."""
    await hass.services.async_call(
        DOMAIN,
        SERVICE_UPDATE_EVENT,
        {"device_id": device_id, **fields},
        blocking=True,
        return_response=True,
    )


async def _options(hass: HomeAssistant, entry_id: str, **fields: Any) -> None:
    """Run the milestone options flow (reloads the entry via the listener)."""
    result = await hass.config_entries.options.async_init(entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"], {"target_date": "2026-06-10", **fields}
    )
    await hass.async_block_till_done()


async def _reload_via(
    hass: HomeAssistant, event: dict[str, Any], path: str, **fields: Any
) -> None:
    """Edit the event through one of the two paths that reload it."""
    if path == "options_flow":
        await _options(hass, event["entry_id"], **fields)
    else:
        await _update(hass, event["device_id"], target_date="2026-06-10", **fields)


def _customize(hass: HomeAssistant) -> str:
    """Rename the days-until sensor, put it in an area; return the area ID."""
    area = ar.async_get(hass).async_create("Living room")
    er.async_get(hass).async_update_entity(
        DAYS_UNTIL, new_entity_id=CUSTOM_ID, area_id=area.id
    )
    return area.id


RELOAD_PATHS = pytest.mark.parametrize("path", ["options_flow", "update_event"])


def _record_registry_removals(hass: HomeAssistant) -> list[str]:
    """Return a list that collects the entity ID of every registry removal."""
    removed: list[str] = []

    @callback
    def _on_update(event: Event) -> None:
        if event.data["action"] == "remove":
            removed.append(event.data["entity_id"])

    hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, _on_update)
    return removed


class TestCustomizationsSurviveReload:
    """Registry customizations are kept when the event is edited.

    Since Home Assistant 2025.8 the entity registry restores most settings of
    an entity that is removed and registered again, which hides #36 in the
    customization checks on newer versions. The removal check below is the
    version-independent part: a reload must not remove registry entries.
    """

    @RELOAD_PATHS
    async def test_reload_removes_no_registry_entries(
        self, hass: HomeAssistant, event, path: str
    ):
        """Editing the event keeps every registry entry in place."""
        removed = _record_registry_removals(hass)

        await _reload_via(hass, event, path)

        assert removed == []

    @RELOAD_PATHS
    async def test_renamed_entity_id_and_area_survive(
        self, hass: HomeAssistant, event, path: str
    ):
        """The custom entity ID and the area are still there after a reload."""
        area_id = _customize(hass)

        await _reload_via(hass, event, path)

        registry = er.async_get(hass)
        entry = registry.async_get(CUSTOM_ID)
        assert entry is not None
        assert entry.area_id == area_id
        assert registry.async_get(DAYS_UNTIL) is None
        # The renamed entity is live again and shows the edited date
        assert hass.states.get(CUSTOM_ID).state == "40"

    @RELOAD_PATHS
    async def test_disabled_entity_stays_disabled(
        self, hass: HomeAssistant, event, path: str
    ):
        """A disabled entity keeps its registry entry and its disabled state."""
        er.async_get(hass).async_update_entity(
            MEMO, disabled_by=er.RegistryEntryDisabler.USER
        )
        await hass.async_block_till_done()

        await _reload_via(hass, event, path)

        entry = er.async_get(hass).async_get(MEMO)
        assert entry is not None
        assert entry.disabled_by is er.RegistryEntryDisabler.USER

    async def test_event_rename_keeps_entity_ids(self, hass: HomeAssistant, event):
        """Renaming the event keeps the existing entity IDs.

        Entity IDs are only derived from the name when an entity is first
        registered; afterwards Home Assistant keeps them, as for any other
        integration.
        """
        await _update(hass, event["device_id"], name="Release")

        registry = er.async_get(hass)
        assert registry.async_get(DAYS_UNTIL) is not None
        assert registry.async_get("sensor.release_days_until") is None
        device = dr.async_get(hass).async_get(event["device_id"])
        assert device.name == "Release"


class TestNoLongerProvidedEntities:
    """Entities that the edited event no longer has are removed."""

    @RELOAD_PATHS
    async def test_clearing_memo_removes_memo_sensor(
        self, hass: HomeAssistant, event, path: str
    ):
        """The Memo sensor leaves the registry, the URL sensor stays."""
        _customize(hass)
        removed = _record_registry_removals(hass)

        await _reload_via(hass, event, path, memo="")

        assert removed == [MEMO]

        registry = er.async_get(hass)
        assert registry.async_get(MEMO) is None
        assert hass.states.get(MEMO) is None
        assert registry.async_get(URL) is not None
        assert registry.async_get(CUSTOM_ID) is not None

    @RELOAD_PATHS
    async def test_clearing_url_removes_url_sensor(
        self, hass: HomeAssistant, event, path: str
    ):
        """The URL sensor leaves the registry, the Memo sensor stays."""
        await _reload_via(hass, event, path, url="")

        registry = er.async_get(hass)
        assert registry.async_get(URL) is None
        assert registry.async_get(MEMO) is not None

    async def test_setting_memo_again_recreates_sensor(
        self, hass: HomeAssistant, event
    ):
        """A memo set after clearing it brings the sensor back."""
        await _update(hass, event["device_id"], memo="")
        await _update(hass, event["device_id"], memo="Bring more cake")

        assert hass.states.get(MEMO).state == "Bring more cake"


class TestEntryRemoval:
    """Deleting the event still removes every registry entry."""

    async def test_removing_entry_removes_all_registry_entries(
        self, hass: HomeAssistant, event
    ):
        """No registry entry and no device of the event is left behind."""
        _customize(hass)
        registry = er.async_get(hass)
        assert er.async_entries_for_config_entry(registry, event["entry_id"])

        assert await hass.config_entries.async_remove(event["entry_id"])
        await hass.async_block_till_done()

        assert er.async_entries_for_config_entry(registry, event["entry_id"]) == []
        assert registry.async_get(CUSTOM_ID) is None
        assert dr.async_get(hass).async_get(event["device_id"]) is None
