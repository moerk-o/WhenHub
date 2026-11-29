"""Tests for FR19: Entity registry tracking for entity-based date sources.

Tests:
- _get_source_entity_map() helper function
- _setup_entity_registry_listener() registration logic
- Callback: rename (action="update") → auto-migration
- Callback: delete (action="remove") → Repairs issue created
- Callback: create/restore (action="create") → Repairs issue auto-resolved
- _check_entity_source_availability() — issue state on setup/restart
- Data correctness after auto-migration
- async_remove_entry() — permanent removal clears the Repairs issues (#28)
"""
from __future__ import annotations

import os
import sys
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from custom_components.whenhub import (
    _RESTORE_LISTENER_KEY,
    _check_entity_source_availability,
    _get_source_entity_map,
    _setup_entity_registry_listener,
    async_remove_entry,
)
from custom_components.whenhub.const import (
    CONF_END_DATE_ENTITY_ID,
    CONF_END_DATE_USE_ENTITY,
    CONF_EVENT_DATE_ENTITY_ID,
    CONF_EVENT_DATE_USE_ENTITY,
    CONF_START_DATE_ENTITY_ID,
    CONF_START_DATE_USE_ENTITY,
    DOMAIN,
)

# ---------------------------------------------------------------------------
# Patch targets (functions imported into custom_components/whenhub/__init__.py)
# ---------------------------------------------------------------------------

PATCH_CREATE = "custom_components.whenhub.async_create_issue"
PATCH_DELETE = "custom_components.whenhub.async_delete_issue"


# ---------------------------------------------------------------------------
# Stubs
# ---------------------------------------------------------------------------

class _FakeEntry:
    def __init__(self, entry_id="test_id", title="Test Event", data=None):
        self.entry_id = entry_id
        self.title = title
        self.data = data or {}
        self.async_on_unload = MagicMock()
        self.runtime_data = MagicMock()  # the coordinator


class _FakeHass:
    def __init__(self, entry_id="test_id"):
        self.bus = MagicMock()
        self.config_entries = MagicMock()
        self.async_create_task = MagicMock()
        self.data = {DOMAIN: {}}


def _make_event(action: str, entity_id: str, changes: dict | None = None) -> MagicMock:
    """Build a minimal entity-registry event mock."""
    event = MagicMock()
    event.data = {"action": action, "entity_id": entity_id}
    if changes is not None:
        event.data["changes"] = changes
    return event


def _setup_and_get_callback(hass: _FakeHass, entry: _FakeEntry):
    """Register listener and return the captured callback (None when not registered)."""
    captured = [None]

    def _capture(event_name, callback):
        captured[0] = callback
        return MagicMock()

    hass.bus.async_listen.side_effect = _capture
    _setup_entity_registry_listener(hass, entry)
    return captured[0]


# ---------------------------------------------------------------------------
# _get_source_entity_map
# ---------------------------------------------------------------------------

class TestGetSourceEntityMap:
    """Unit tests for the _get_source_entity_map() helper."""

    def test_empty_data_returns_empty(self):
        assert _get_source_entity_map({}) == {}

    def test_milestone_entity_source(self):
        data = {
            CONF_EVENT_DATE_USE_ENTITY: True,
            CONF_EVENT_DATE_ENTITY_ID: "sensor.bday",
        }
        assert _get_source_entity_map(data) == {
            CONF_EVENT_DATE_ENTITY_ID: "sensor.bday"
        }

    def test_trip_start_only(self):
        data = {
            CONF_START_DATE_USE_ENTITY: True,
            CONF_START_DATE_ENTITY_ID: "sensor.dep",
        }
        assert _get_source_entity_map(data) == {CONF_START_DATE_ENTITY_ID: "sensor.dep"}

    def test_trip_end_only(self):
        data = {CONF_END_DATE_USE_ENTITY: True, CONF_END_DATE_ENTITY_ID: "sensor.ret"}
        assert _get_source_entity_map(data) == {CONF_END_DATE_ENTITY_ID: "sensor.ret"}

    def test_trip_both_sources(self):
        data = {
            CONF_START_DATE_USE_ENTITY: True, CONF_START_DATE_ENTITY_ID: "sensor.dep",
            CONF_END_DATE_USE_ENTITY: True, CONF_END_DATE_ENTITY_ID: "sensor.ret",
        }
        assert _get_source_entity_map(data) == {
            CONF_START_DATE_ENTITY_ID: "sensor.dep",
            CONF_END_DATE_ENTITY_ID: "sensor.ret",
        }

    def test_use_entity_false_excluded(self):
        data = {
            CONF_EVENT_DATE_USE_ENTITY: False,
            CONF_EVENT_DATE_ENTITY_ID: "sensor.bday",
        }
        assert _get_source_entity_map(data) == {}

    def test_missing_entity_id_excluded(self):
        data = {CONF_EVENT_DATE_USE_ENTITY: True}
        assert _get_source_entity_map(data) == {}


# ---------------------------------------------------------------------------
# Listener registration
# ---------------------------------------------------------------------------

class TestListenerRegistration:
    """_setup_entity_registry_listener() registers only when entity sources exist."""

    def test_registers_listener_when_entity_source_present(self):
        entry = _FakeEntry(
            data={
                CONF_EVENT_DATE_USE_ENTITY: True,
                CONF_EVENT_DATE_ENTITY_ID: "sensor.x",
            }
        )
        hass = _FakeHass(entry.entry_id)

        _setup_entity_registry_listener(hass, entry)

        hass.bus.async_listen.assert_called_once()
        entry.async_on_unload.assert_called_once()

    def test_no_listener_without_entity_source(self):
        entry = _FakeEntry(
            data={"event_type": "milestone", "target_date": "2025-01-01"}
        )
        hass = _FakeHass(entry.entry_id)

        _setup_entity_registry_listener(hass, entry)

        hass.bus.async_listen.assert_not_called()
        entry.async_on_unload.assert_not_called()


# ---------------------------------------------------------------------------
# Rename (action="update")
# ---------------------------------------------------------------------------

class TestEntityRename:
    """Auto-migration when entity-id changes in the registry."""

    def test_rename_milestone_entity_updates_config_data(self):
        entry = _FakeEntry(
            data={
                CONF_EVENT_DATE_USE_ENTITY: True,
                CONF_EVENT_DATE_ENTITY_ID: "sensor.old",
            }
        )
        hass = _FakeHass(entry.entry_id)
        cb = _setup_and_get_callback(hass, entry)

        cb(_make_event("update", "sensor.new", changes={"entity_id": "sensor.old"}))

        hass.config_entries.async_update_entry.assert_called_once()
        new_data = hass.config_entries.async_update_entry.call_args[1]["data"]
        assert new_data[CONF_EVENT_DATE_ENTITY_ID] == "sensor.new"

    def test_rename_trip_start_entity_updates_config_data(self):
        entry = _FakeEntry(data={
            CONF_START_DATE_USE_ENTITY: True,
            CONF_START_DATE_ENTITY_ID: "sensor.dep_old",
            CONF_END_DATE_USE_ENTITY: True, CONF_END_DATE_ENTITY_ID: "sensor.ret",
        })
        hass = _FakeHass(entry.entry_id)
        cb = _setup_and_get_callback(hass, entry)

        cb(
            _make_event(
                "update", "sensor.dep_new", changes={"entity_id": "sensor.dep_old"}
            )
        )

        new_data = hass.config_entries.async_update_entry.call_args[1]["data"]
        assert new_data[CONF_START_DATE_ENTITY_ID] == "sensor.dep_new"
        assert new_data[CONF_END_DATE_ENTITY_ID] == "sensor.ret"

    def test_rename_trip_end_entity_updates_config_data(self):
        entry = _FakeEntry(data={
            CONF_START_DATE_USE_ENTITY: True, CONF_START_DATE_ENTITY_ID: "sensor.dep",
            CONF_END_DATE_USE_ENTITY: True, CONF_END_DATE_ENTITY_ID: "sensor.ret_old",
        })
        hass = _FakeHass(entry.entry_id)
        cb = _setup_and_get_callback(hass, entry)

        cb(
            _make_event(
                "update", "sensor.ret_new", changes={"entity_id": "sensor.ret_old"}
            )
        )

        new_data = hass.config_entries.async_update_entry.call_args[1]["data"]
        assert new_data[CONF_END_DATE_ENTITY_ID] == "sensor.ret_new"
        assert new_data[CONF_START_DATE_ENTITY_ID] == "sensor.dep"

    def test_rename_non_source_entity_no_change(self):
        entry = _FakeEntry(
            data={
                CONF_EVENT_DATE_USE_ENTITY: True,
                CONF_EVENT_DATE_ENTITY_ID: "sensor.bday",
            }
        )
        hass = _FakeHass(entry.entry_id)
        cb = _setup_and_get_callback(hass, entry)

        cb(
            _make_event(
                "update", "sensor.other_new", changes={"entity_id": "sensor.other_old"}
            )
        )

        hass.config_entries.async_update_entry.assert_not_called()

    def test_update_without_entity_id_in_changes_is_ignored(self):
        """Only changes containing 'entity_id' trigger migration (e.g. name changes are
        skipped).
        """
        entry = _FakeEntry(
            data={
                CONF_EVENT_DATE_USE_ENTITY: True,
                CONF_EVENT_DATE_ENTITY_ID: "sensor.bday",
            }
        )
        hass = _FakeHass(entry.entry_id)
        cb = _setup_and_get_callback(hass, entry)

        cb(_make_event("update", "sensor.bday", changes={"name": "old name"}))

        hass.config_entries.async_update_entry.assert_not_called()


# ---------------------------------------------------------------------------
# Delete (action="remove")
# ---------------------------------------------------------------------------

class TestEntityDelete:
    """Repairs issue is created when a source entity is removed."""

    def test_delete_milestone_entity_creates_repair(self):
        entry = _FakeEntry(
            entry_id="abc123", title="My Birthday",
            data={
                CONF_EVENT_DATE_USE_ENTITY: True,
                CONF_EVENT_DATE_ENTITY_ID: "sensor.bday",
            },
        )
        hass = _FakeHass(entry.entry_id)
        cb = _setup_and_get_callback(hass, entry)

        with patch(PATCH_CREATE) as mock_create:
            cb(_make_event("remove", "sensor.bday"))

        mock_create.assert_called_once()
        kwargs = mock_create.call_args[1]
        # No event_type in the stub data: the event date source implies milestone
        assert kwargs["translation_key"] == "entity_source_deleted_milestone"
        assert kwargs["is_fixable"] is False
        assert kwargs["translation_placeholders"]["name"] == "My Birthday"
        assert kwargs["translation_placeholders"]["entity_id"] == "sensor.bday"

    @pytest.mark.parametrize(
        ("event_type", "data"),
        [
            (
                "trip",
                {
                    CONF_START_DATE_USE_ENTITY: True,
                    CONF_START_DATE_ENTITY_ID: "sensor.dep",
                },
            ),
            (
                "milestone",
                {
                    CONF_EVENT_DATE_USE_ENTITY: True,
                    CONF_EVENT_DATE_ENTITY_ID: "sensor.dep",
                },
            ),
            (
                "anniversary",
                {
                    CONF_EVENT_DATE_USE_ENTITY: True,
                    CONF_EVENT_DATE_ENTITY_ID: "sensor.dep",
                },
            ),
        ],
    )
    def test_translation_key_names_the_event_type(self, event_type, data):
        """The title names the type, so each type has its own translation key."""
        entry = _FakeEntry(
            entry_id="abc123", title="My Event",
            data={"event_type": event_type, **data},
        )
        hass = _FakeHass(entry.entry_id)
        cb = _setup_and_get_callback(hass, entry)

        with patch(PATCH_CREATE) as mock_create:
            cb(_make_event("remove", "sensor.dep"))

        kwargs = mock_create.call_args[1]
        assert kwargs["translation_key"] == f"entity_source_deleted_{event_type}"
        assert mock_create.call_args[0][2] == "entity_deleted_abc123"
        assert kwargs["translation_placeholders"] == {
            "name": "My Event",
            "entity_id": "sensor.dep",
        }

    def test_trip_sources_without_event_type_fall_back_to_trip(self):
        """Start/end sources imply a trip when the data names no event type."""
        entry = _FakeEntry(
            data={CONF_END_DATE_USE_ENTITY: True, CONF_END_DATE_ENTITY_ID: "sensor.ret"}
        )
        hass = _FakeHass(entry.entry_id)
        cb = _setup_and_get_callback(hass, entry)

        with patch(PATCH_CREATE) as mock_create:
            cb(_make_event("remove", "sensor.ret"))

        assert mock_create.call_args[1]["translation_key"] == (
            "entity_source_deleted_trip"
        )

    def test_delete_uses_correct_issue_id(self):
        entry = _FakeEntry(
            entry_id="uniquekey",
            data={
                CONF_EVENT_DATE_USE_ENTITY: True,
                CONF_EVENT_DATE_ENTITY_ID: "sensor.bday",
            },
        )
        hass = _FakeHass(entry.entry_id)
        cb = _setup_and_get_callback(hass, entry)

        with patch(PATCH_CREATE) as mock_create:
            cb(_make_event("remove", "sensor.bday"))

        positional = mock_create.call_args[0]
        assert positional[2] == "entity_deleted_uniquekey"

    def test_delete_non_source_entity_no_repair(self):
        entry = _FakeEntry(
            data={
                CONF_EVENT_DATE_USE_ENTITY: True,
                CONF_EVENT_DATE_ENTITY_ID: "sensor.bday",
            }
        )
        hass = _FakeHass(entry.entry_id)
        cb = _setup_and_get_callback(hass, entry)

        with patch(PATCH_CREATE) as mock_create:
            cb(_make_event("remove", "sensor.unrelated"))

        mock_create.assert_not_called()

    def test_delete_trip_start_entity_creates_repair(self):
        entry = _FakeEntry(
            entry_id="trip1", title="My Trip",
            data={
                CONF_START_DATE_USE_ENTITY: True,
                CONF_START_DATE_ENTITY_ID: "sensor.dep",
                CONF_END_DATE_USE_ENTITY: True, CONF_END_DATE_ENTITY_ID: "sensor.ret",
            },
        )
        hass = _FakeHass(entry.entry_id)
        cb = _setup_and_get_callback(hass, entry)

        with patch(PATCH_CREATE) as mock_create:
            cb(_make_event("remove", "sensor.dep"))

        mock_create.assert_called_once()
        assert (
            mock_create.call_args[1]["translation_placeholders"]["entity_id"]
            == "sensor.dep"
        )


# ---------------------------------------------------------------------------
# Create / restore (action="create")
# ---------------------------------------------------------------------------

class TestEntityCreate:
    """Repairs issue is auto-resolved when source entity comes back."""

    def test_restore_source_entity_deletes_repair(self):
        entry = _FakeEntry(
            entry_id="abc123",
            data={
                CONF_EVENT_DATE_USE_ENTITY: True,
                CONF_EVENT_DATE_ENTITY_ID: "sensor.bday",
            },
        )
        hass = _FakeHass(entry.entry_id)
        cb = _setup_and_get_callback(hass, entry)

        with patch(PATCH_DELETE) as mock_delete:
            cb(_make_event("create", "sensor.bday"))

        mock_delete.assert_called_once_with(hass, DOMAIN, "entity_deleted_abc123")

    def test_restore_source_entity_triggers_coordinator_refresh(self):
        entry = _FakeEntry(
            entry_id="abc123",
            data={
                CONF_EVENT_DATE_USE_ENTITY: True,
                CONF_EVENT_DATE_ENTITY_ID: "sensor.bday",
            },
        )
        hass = _FakeHass(entry.entry_id)
        cb = _setup_and_get_callback(hass, entry)

        with patch(PATCH_DELETE):
            cb(_make_event("create", "sensor.bday"))

        hass.async_create_task.assert_called_once()

    def test_create_non_source_entity_no_effect(self):
        entry = _FakeEntry(
            data={
                CONF_EVENT_DATE_USE_ENTITY: True,
                CONF_EVENT_DATE_ENTITY_ID: "sensor.bday",
            }
        )
        hass = _FakeHass(entry.entry_id)
        cb = _setup_and_get_callback(hass, entry)

        with patch(PATCH_DELETE) as mock_delete:
            cb(_make_event("create", "sensor.unrelated"))

        mock_delete.assert_not_called()
        hass.async_create_task.assert_not_called()


# ---------------------------------------------------------------------------
# Auto-migration data correctness
# ---------------------------------------------------------------------------

class TestAutoMigrate:
    """Config entry data is correctly updated on rename, preserving all other fields."""

    def test_migrated_data_preserves_other_fields(self):
        entry = _FakeEntry(data={
            CONF_EVENT_DATE_USE_ENTITY: True,
            CONF_EVENT_DATE_ENTITY_ID: "sensor.old",
            "event_type": "milestone",
            "other_field": "preserved",
        })
        hass = _FakeHass(entry.entry_id)
        cb = _setup_and_get_callback(hass, entry)

        cb(_make_event("update", "sensor.new", changes={"entity_id": "sensor.old"}))

        new_data = hass.config_entries.async_update_entry.call_args[1]["data"]
        assert new_data["event_type"] == "milestone"
        assert new_data["other_field"] == "preserved"
        assert new_data[CONF_EVENT_DATE_ENTITY_ID] == "sensor.new"

    def test_async_update_entry_receives_entry_reference(self):
        """async_update_entry is called with the correct entry object."""
        entry = _FakeEntry(
            data={
                CONF_EVENT_DATE_USE_ENTITY: True,
                CONF_EVENT_DATE_ENTITY_ID: "sensor.old",
            }
        )
        hass = _FakeHass(entry.entry_id)
        cb = _setup_and_get_callback(hass, entry)

        cb(_make_event("update", "sensor.new", changes={"entity_id": "sensor.old"}))

        call_positional = hass.config_entries.async_update_entry.call_args[0]
        assert call_positional[0] is entry


# ---------------------------------------------------------------------------
# _check_entity_source_availability (called on every setup / HA restart)
# ---------------------------------------------------------------------------

PATCH_ER_GET = "custom_components.whenhub.er.async_get"


def _make_entity_reg(existing_ids: list[str]) -> MagicMock:
    """Return a mock entity registry where only the given IDs exist."""
    reg = MagicMock()
    reg.async_get = lambda eid: MagicMock() if eid in existing_ids else None
    return reg


class TestCheckEntitySourceAvailability:
    """_check_entity_source_availability() recreates or clears the Repairs issue on
    setup.
    """

    def test_missing_entity_creates_issue_on_setup(self):
        """If source entity is absent from registry → create issue (e.g. after HA
        restart).
        """
        entry = _FakeEntry(
            entry_id="abc123", title="My Birthday",
            data={
                CONF_EVENT_DATE_USE_ENTITY: True,
                CONF_EVENT_DATE_ENTITY_ID: "sensor.bday",
            },
        )
        hass = _FakeHass(entry.entry_id)

        with patch(PATCH_ER_GET, return_value=_make_entity_reg([])), \
             patch(PATCH_CREATE) as mock_create, patch(PATCH_DELETE):
            _check_entity_source_availability(hass, entry)

        mock_create.assert_called_once()
        kwargs = mock_create.call_args[1]
        assert kwargs["translation_key"] == "entity_source_deleted_milestone"
        assert kwargs["translation_placeholders"]["entity_id"] == "sensor.bday"

    def test_present_entity_deletes_issue_on_setup(self):
        """If source entity exists → delete any lingering issue."""
        entry = _FakeEntry(
            entry_id="abc123",
            data={
                CONF_EVENT_DATE_USE_ENTITY: True,
                CONF_EVENT_DATE_ENTITY_ID: "sensor.bday",
            },
        )
        hass = _FakeHass(entry.entry_id)

        with patch(PATCH_ER_GET, return_value=_make_entity_reg(["sensor.bday"])), \
             patch(PATCH_DELETE) as mock_delete, patch(PATCH_CREATE):
            _check_entity_source_availability(hass, entry)

        mock_delete.assert_called_once_with(hass, DOMAIN, "entity_deleted_abc123")

    def test_no_entity_source_deletes_lingering_issue(self):
        """Entry without entity sources clears any leftover issue (e.g. user disabled
        source).
        """
        entry = _FakeEntry(entry_id="abc123", data={"event_type": "milestone"})
        hass = _FakeHass(entry.entry_id)

        with patch(PATCH_DELETE) as mock_delete, patch(PATCH_CREATE):
            _check_entity_source_availability(hass, entry)

        mock_delete.assert_called_once_with(hass, DOMAIN, "entity_deleted_abc123")

    def test_trip_with_one_missing_source_creates_issue(self):
        """Trip where only one source entity is missing still creates the issue."""
        entry = _FakeEntry(
            entry_id="trip1",
            data={
                CONF_START_DATE_USE_ENTITY: True,
                CONF_START_DATE_ENTITY_ID: "sensor.dep",
                CONF_END_DATE_USE_ENTITY: True, CONF_END_DATE_ENTITY_ID: "sensor.ret",
            },
        )
        hass = _FakeHass(entry.entry_id)

        # Only start entity exists, end entity is gone
        with patch(PATCH_ER_GET, return_value=_make_entity_reg(["sensor.dep"])), \
             patch(PATCH_CREATE) as mock_create, patch(PATCH_DELETE):
            _check_entity_source_availability(hass, entry)

        mock_create.assert_called_once()

    def test_trip_with_all_sources_present_deletes_issue(self):
        entry = _FakeEntry(
            entry_id="trip1",
            data={
                CONF_START_DATE_USE_ENTITY: True,
                CONF_START_DATE_ENTITY_ID: "sensor.dep",
                CONF_END_DATE_USE_ENTITY: True, CONF_END_DATE_ENTITY_ID: "sensor.ret",
            },
        )
        hass = _FakeHass(entry.entry_id)

        with (
            patch(
                PATCH_ER_GET,
                return_value=_make_entity_reg(["sensor.dep", "sensor.ret"]),
            ),
            patch(PATCH_DELETE) as mock_delete,
            patch(PATCH_CREATE),
        ):
            _check_entity_source_availability(hass, entry)

        mock_delete.assert_called_once()


# ---------------------------------------------------------------------------
# Restore listener (registered when entity is missing, for retry-mode resolution)
# ---------------------------------------------------------------------------

def _call_check_and_get_restore_cb(
    hass: _FakeHass, entry: _FakeEntry, missing_ids: list[str]
):
    """Run _check_entity_source_availability with missing entities and return restore
    callback.
    """
    captured = [None]

    def capture_listen(event_name, cb):
        captured[0] = cb
        return MagicMock()

    hass.bus.async_listen.side_effect = capture_listen

    with patch(PATCH_ER_GET, return_value=_make_entity_reg([])), \
         patch(PATCH_CREATE), patch(PATCH_DELETE):
        _check_entity_source_availability(hass, entry)

    return captured[0]


class TestRestoreListener:
    """One-shot listener registered while entry is in retry mode."""

    def test_restore_listener_registered_when_entity_missing(self):
        entry = _FakeEntry(
            entry_id="abc123",
            data={
                CONF_EVENT_DATE_USE_ENTITY: True,
                CONF_EVENT_DATE_ENTITY_ID: "sensor.bday",
            },
        )
        hass = _FakeHass(entry.entry_id)

        with patch(PATCH_ER_GET, return_value=_make_entity_reg([])), \
             patch(PATCH_CREATE), patch(PATCH_DELETE):
            _check_entity_source_availability(hass, entry)

        hass.bus.async_listen.assert_called_once()
        assert hass.data[DOMAIN][_RESTORE_LISTENER_KEY].get("abc123") is not None

    def test_restore_listener_not_registered_when_entity_present(self):
        entry = _FakeEntry(
            entry_id="abc123",
            data={
                CONF_EVENT_DATE_USE_ENTITY: True,
                CONF_EVENT_DATE_ENTITY_ID: "sensor.bday",
            },
        )
        hass = _FakeHass(entry.entry_id)

        with patch(PATCH_ER_GET, return_value=_make_entity_reg(["sensor.bday"])), \
             patch(PATCH_DELETE), patch(PATCH_CREATE):
            _check_entity_source_availability(hass, entry)

        hass.bus.async_listen.assert_not_called()

    def test_restore_listener_fires_on_correct_entity_create(self):
        """When missing entity is created → issue deleted + reload triggered."""
        entry = _FakeEntry(
            entry_id="abc123",
            data={
                CONF_EVENT_DATE_USE_ENTITY: True,
                CONF_EVENT_DATE_ENTITY_ID: "sensor.bday",
            },
        )
        hass = _FakeHass(entry.entry_id)
        cb = _call_check_and_get_restore_cb(hass, entry, ["sensor.bday"])

        with patch(PATCH_DELETE) as mock_delete:
            cb(_make_event("create", "sensor.bday"))

        mock_delete.assert_called_once_with(hass, DOMAIN, "entity_deleted_abc123")
        hass.async_create_task.assert_called_once()

    def test_restore_listener_ignores_remove_action(self):
        entry = _FakeEntry(
            data={
                CONF_EVENT_DATE_USE_ENTITY: True,
                CONF_EVENT_DATE_ENTITY_ID: "sensor.bday",
            },
        )
        hass = _FakeHass(entry.entry_id)
        cb = _call_check_and_get_restore_cb(hass, entry, ["sensor.bday"])

        with patch(PATCH_DELETE) as mock_delete:
            cb(_make_event("remove", "sensor.bday"))

        mock_delete.assert_not_called()
        hass.async_create_task.assert_not_called()

    def test_restore_listener_ignores_update_action(self):
        entry = _FakeEntry(
            data={
                CONF_EVENT_DATE_USE_ENTITY: True,
                CONF_EVENT_DATE_ENTITY_ID: "sensor.bday",
            },
        )
        hass = _FakeHass(entry.entry_id)
        cb = _call_check_and_get_restore_cb(hass, entry, ["sensor.bday"])

        with patch(PATCH_DELETE) as mock_delete:
            cb(_make_event("update", "sensor.bday", changes={"name": "old"}))

        mock_delete.assert_not_called()
        hass.async_create_task.assert_not_called()

    def test_restore_listener_ignores_wrong_entity(self):
        entry = _FakeEntry(
            data={
                CONF_EVENT_DATE_USE_ENTITY: True,
                CONF_EVENT_DATE_ENTITY_ID: "sensor.bday",
            },
        )
        hass = _FakeHass(entry.entry_id)
        cb = _call_check_and_get_restore_cb(hass, entry, ["sensor.bday"])

        with patch(PATCH_DELETE) as mock_delete:
            cb(_make_event("create", "sensor.unrelated"))

        mock_delete.assert_not_called()
        hass.async_create_task.assert_not_called()

    def test_previous_restore_listener_canceled_on_retry(self):
        """On each retry, old restore listener is unsubscribed before new one is
        registered.
        """
        entry = _FakeEntry(
            entry_id="abc123",
            data={
                CONF_EVENT_DATE_USE_ENTITY: True,
                CONF_EVENT_DATE_ENTITY_ID: "sensor.bday",
            },
        )
        hass = _FakeHass(entry.entry_id)

        old_unsub = MagicMock()
        hass.data[DOMAIN].setdefault(_RESTORE_LISTENER_KEY, {})["abc123"] = old_unsub

        with patch(PATCH_ER_GET, return_value=_make_entity_reg([])), \
             patch(PATCH_CREATE), patch(PATCH_DELETE):
            _check_entity_source_availability(hass, entry)

        old_unsub.assert_called_once()

    def test_restore_listener_unsubscribes_itself_on_fire(self):
        """After firing, the listener removes itself from restore_listeners."""
        entry = _FakeEntry(
            entry_id="abc123",
            data={
                CONF_EVENT_DATE_USE_ENTITY: True,
                CONF_EVENT_DATE_ENTITY_ID: "sensor.bday",
            },
        )
        hass = _FakeHass(entry.entry_id)
        cb = _call_check_and_get_restore_cb(hass, entry, ["sensor.bday"])

        with patch(PATCH_DELETE), patch(PATCH_CREATE):
            cb(_make_event("create", "sensor.bday"))

        assert "abc123" not in hass.data[DOMAIN].get(_RESTORE_LISTENER_KEY, {})


# ---------------------------------------------------------------------------
# async_remove_entry — permanent removal clears the Repairs issues (#28)
# ---------------------------------------------------------------------------

class TestAsyncRemoveEntry:
    """The removal hook deletes every Repairs issue of the entry."""

    async def test_deletes_all_issues_of_the_entry(self):
        entry = _FakeEntry(entry_id="abc123")
        hass = _FakeHass(entry.entry_id)

        with patch(PATCH_DELETE) as mock_delete:
            await async_remove_entry(hass, entry)

        assert [call.args for call in mock_delete.call_args_list] == [
            (hass, DOMAIN, "entity_deleted_abc123"),
            (hass, DOMAIN, "expired_abc123"),
            (hass, DOMAIN, "date_order_abc123"),
        ]


class TestRemoveEntryEndToEnd:
    """Unloading keeps the entity_source_deleted repair (#19), removing clears it (#28).
    """

    @staticmethod
    async def _entry_with_deleted_source(hass):
        """Load a milestone, then delete its date source entity so the issue exists."""
        from homeassistant.helpers import entity_registry as entity_reg
        from homeassistant.helpers import issue_registry as ir
        from pytest_homeassistant.common import MockConfigEntry

        registry = entity_reg.async_get(hass)
        source = registry.async_get_or_create(
            "sensor", "demo", "source_uid", suggested_object_id="holiday_start"
        )
        hass.states.async_set(source.entity_id, "2027-01-01", {"device_class": "date"})

        entry = MockConfigEntry(
            domain=DOMAIN,
            data={
                "event_type": "milestone",
                "target_date": "2027-01-01",
                "image_path": "",
                CONF_EVENT_DATE_USE_ENTITY: True,
                CONF_EVENT_DATE_ENTITY_ID: source.entity_id,
            },
            title="Deadline",
            version=2,
        )
        entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        registry.async_remove(source.entity_id)
        await hass.async_block_till_done()

        issue_id = f"entity_deleted_{entry.entry_id}"
        assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is not None
        return entry, issue_id

    async def test_unloading_keeps_the_issue(self, hass):
        """Regression for #19: the issue must survive a restart, i.e. an unload."""
        from homeassistant.helpers import issue_registry as ir

        entry, issue_id = await self._entry_with_deleted_source(hass)

        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()

        assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is not None

    async def test_removing_the_entry_clears_the_issue(self, hass):
        """Fix for #28: no repair left behind for an event that no longer exists."""
        from homeassistant.helpers import issue_registry as ir

        entry, issue_id = await self._entry_with_deleted_source(hass)

        await hass.config_entries.async_remove(entry.entry_id)
        await hass.async_block_till_done()

        assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None
