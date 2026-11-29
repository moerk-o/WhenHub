""""Today" follows the Home Assistant time zone and rolls over at local midnight.

Each case freezes a UTC instant, sets the Home Assistant time zone and checks
what the coordinator, the sensors and the calendar report (#37). Before the fix
"today" came from the process time zone (UTC in a container), and the next day
only showed up with the hourly refresh.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.whenhub.const import DOMAIN

DAYS_UNTIL = "sensor.deadline_days_until"
IS_TODAY = "binary_sensor.deadline_is_today"
CALENDAR = "calendar.whenhub_calendar"

# 15 June 2026, 00:00:00 in Berlin (CEST, UTC+2)
BERLIN_MIDNIGHT = datetime(2026, 6, 14, 22, 0, 0, tzinfo=UTC)


async def _setup_milestone(hass: HomeAssistant, target_date: str) -> MockConfigEntry:
    """Set up a milestone event named "Deadline" for the given date."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"event_type": "milestone", "target_date": target_date},
        title="Deadline",
        version=1,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _setup_calendar(hass: HomeAssistant) -> MockConfigEntry:
    """Set up a calendar entry that shows all events."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"entry_type": "calendar", "calendar_scope": "all"},
        title="WhenHub Calendar",
        version=1,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_today_is_the_local_date_east_of_utc(
    hass: HomeAssistant, freezer
) -> None:
    """Berlin, 15 June 00:30 local: today is the 15th although UTC is the 14th."""
    freezer.move_to("2026-06-14 22:30:00+00:00")
    await hass.config.async_set_time_zone("Europe/Berlin")
    entry = await _setup_milestone(hass, "2026-06-20")

    assert entry.runtime_data.data["today"] == "2026-06-15"
    assert hass.states.get(DAYS_UNTIL).state == "5"


async def test_today_is_the_local_date_west_of_utc(
    hass: HomeAssistant, freezer
) -> None:
    """Los Angeles, 14 June 22:00 local: today is the 14th although UTC is the 15th."""
    freezer.move_to("2026-06-15 05:00:00+00:00")
    await hass.config.async_set_time_zone("America/Los_Angeles")
    entry = await _setup_milestone(hass, "2026-06-20")

    assert entry.runtime_data.data["today"] == "2026-06-14"
    assert hass.states.get(DAYS_UNTIL).state == "6"


async def test_midnight_refresh_rolls_the_day_over(
    hass: HomeAssistant, freezer
) -> None:
    """At 00:00:00 local the sensors switch to the new day, not up to an hour later.

    Setup runs at 23:30 local, so the hourly refresh is not due until 00:30;
    only the midnight listener can update the sensors at 00:00:00.
    """
    freezer.move_to(BERLIN_MIDNIGHT - timedelta(minutes=30))
    await hass.config.async_set_time_zone("Europe/Berlin")
    await _setup_milestone(hass, "2026-06-15")
    assert hass.states.get(DAYS_UNTIL).state == "1"
    assert hass.states.get(IS_TODAY).state == "off"

    freezer.move_to(BERLIN_MIDNIGHT)
    async_fire_time_changed(hass, BERLIN_MIDNIGHT)
    await hass.async_block_till_done()

    assert hass.states.get(DAYS_UNTIL).state == "0"
    assert hass.states.get(IS_TODAY).state == "on"
    assert hass.states.get(IS_TODAY).last_changed == BERLIN_MIDNIGHT


async def test_midnight_listener_removed_on_unload(
    hass: HomeAssistant, freezer
) -> None:
    """After the entry unloads, the next local midnight refreshes nothing."""
    freezer.move_to(BERLIN_MIDNIGHT - timedelta(minutes=30))
    await hass.config.async_set_time_zone("Europe/Berlin")
    entry = await _setup_milestone(hass, "2026-06-15")
    coordinator = entry.runtime_data

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()

    with patch.object(coordinator, "async_refresh", AsyncMock()) as refresh:
        freezer.move_to(BERLIN_MIDNIGHT)
        async_fire_time_changed(hass, BERLIN_MIDNIGHT)
        await hass.async_block_till_done()
    refresh.assert_not_awaited()


async def test_calendar_uses_the_local_date(hass: HomeAssistant, freezer) -> None:
    """Berlin, 15 June 00:30 local: a milestone on the 15th makes the calendar on."""
    freezer.move_to("2026-06-14 22:30:00+00:00")
    await hass.config.async_set_time_zone("Europe/Berlin")
    await _setup_milestone(hass, "2026-06-15")
    await _setup_calendar(hass)

    state = hass.states.get(CALENDAR)
    assert state.state == "on"
    assert state.attributes["message"] == "Deadline"


async def test_calendar_turns_on_at_local_midnight(
    hass: HomeAssistant, freezer
) -> None:
    """The calendar state is written at 00:00:00 local, not with the next poll.

    Setup runs 30 seconds before midnight, so the 60-second entity poll is not
    due until 30 seconds after it.
    """
    freezer.move_to(BERLIN_MIDNIGHT - timedelta(seconds=30))
    await hass.config.async_set_time_zone("Europe/Berlin")
    await _setup_milestone(hass, "2026-06-15")
    await _setup_calendar(hass)
    assert hass.states.get(CALENDAR).state == "off"

    freezer.move_to(BERLIN_MIDNIGHT)
    async_fire_time_changed(hass, BERLIN_MIDNIGHT)
    await hass.async_block_till_done()

    state = hass.states.get(CALENDAR)
    assert state.state == "on"
    assert state.last_changed == BERLIN_MIDNIGHT
