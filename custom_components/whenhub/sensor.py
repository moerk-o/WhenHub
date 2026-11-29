"""Sensor platform for WhenHub integration.

This module sets up the sensor platform that creates different types of
sensors based on the event type (Trip, Milestone, Anniversary). It handles
the platform initialization and delegates sensor creation to the appropriate
sensor classes.
"""
from __future__ import annotations

import logging

from homeassistant.components.sensor import DOMAIN as SENSOR_DOMAIN
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import WhenHubConfigEntry, remove_stale_entities
from .const import (
    ANNIVERSARY_SENSOR_TYPES,
    CONF_EVENT_TYPE,
    CONF_MEMO,
    CONF_SPECIAL_CATEGORY,
    CONF_URL,
    CUSTOM_PATTERN_SENSOR_TYPES,
    EVENT_TYPE_ANNIVERSARY,
    EVENT_TYPE_MILESTONE,
    EVENT_TYPE_SPECIAL,
    EVENT_TYPE_TRIP,
    MILESTONE_SENSOR_TYPES,
    SPECIAL_SENSOR_TYPES,
    TRIP_SENSOR_TYPES,
)
from .coordinator import WhenHubCoordinator
from .sensors import (
    AnniversarySensor,
    MilestoneSensor,
    SpecialEventSensor,
    TripSensor,
    WhenHubMemoSensor,
    WhenHubUrlSensor,
)
from .sensors.custom_pattern import CustomPatternSensor

_LOGGER = logging.getLogger(__name__)

# Entities only read coordinator data and never poll, so nothing to throttle.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: WhenHubConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up WhenHub sensors based on a config entry.

    Creates sensor entities based on the event type configuration. Each event type
    (Trip, Milestone, Anniversary) has its own set of relevant sensor types that
    provide different calculations and information.

    Args:
        hass: Home Assistant instance
        config_entry: Config entry for this WhenHub integration instance
        async_add_entities: Callback to add entities to Home Assistant
    """
    coordinator = config_entry.runtime_data
    assert coordinator is not None  # event entries always have a coordinator
    event_data = dict(config_entry.data)
    event_type = event_data.get(CONF_EVENT_TYPE, EVENT_TYPE_TRIP)

    sensors = []

    try:
        # Create sensors based on event type
        if event_type == EVENT_TYPE_TRIP:
            sensors.extend(_create_trip_sensors(coordinator, config_entry, event_data))

        elif event_type == EVENT_TYPE_MILESTONE:
            sensors.extend(
                _create_milestone_sensors(coordinator, config_entry, event_data)
            )

        elif event_type == EVENT_TYPE_ANNIVERSARY:
            sensors.extend(
                _create_anniversary_sensors(coordinator, config_entry, event_data)
            )

        elif event_type == EVENT_TYPE_SPECIAL:
            special_category = event_data.get(CONF_SPECIAL_CATEGORY)
            if special_category == "custom_pattern":
                sensors.extend(
                    _create_custom_pattern_sensors(
                        coordinator, config_entry, event_data
                    )
                )
            else:
                sensors.extend(
                    _create_special_sensors(coordinator, config_entry, event_data)
                )

        else:
            # Fallback for unknown event types - use trip sensors as default
            _LOGGER.warning("Unknown event_type: %s, falling back to TRIP", event_type)
            sensors.extend(_create_trip_sensors(coordinator, config_entry, event_data))

        sensors.extend(_create_url_memo_sensors(coordinator, config_entry, event_data))

        # The URL and Memo sensors exist only while their field is set (#36)
        remove_stale_entities(hass, config_entry, SENSOR_DOMAIN, sensors)

        _LOGGER.info("Created %d sensors for %s (%s)",
                    len(sensors), config_entry.title, event_type)
        async_add_entities(sensors)

    except Exception as err:
        _LOGGER.error("Error setting up sensors for %s: %s", config_entry.title, err)
        async_add_entities([])


def _create_trip_sensors(
    coordinator: WhenHubCoordinator,
    config_entry: ConfigEntry,
    event_data: dict,
) -> list[TripSensor]:
    """Create sensor entities for Trip events.

    Trip events have start and end dates and provide sensors for:
    - Days until trip starts
    - Days until trip ends
    - Countdown text to trip start
    - Days remaining in active trip
    - Percentage of trip remaining

    Args:
        coordinator: The data update coordinator
        config_entry: Home Assistant config entry
        event_data: Trip event configuration data

    Returns:
        List of TripSensor instances
    """
    return [
        TripSensor(coordinator, config_entry, event_data, sensor_type)
        for sensor_type in TRIP_SENSOR_TYPES
    ]


def _create_milestone_sensors(
    coordinator: WhenHubCoordinator,
    config_entry: ConfigEntry,
    event_data: dict,
) -> list[MilestoneSensor]:
    """Create sensor entities for Milestone events.

    Milestone events have a single target date and provide sensors for:
    - Days until milestone date
    - Countdown text to milestone

    Args:
        coordinator: The data update coordinator
        config_entry: Home Assistant config entry
        event_data: Milestone event configuration data

    Returns:
        List of MilestoneSensor instances
    """
    return [
        MilestoneSensor(coordinator, config_entry, event_data, sensor_type)
        for sensor_type in MILESTONE_SENSOR_TYPES
    ]


def _create_anniversary_sensors(
    coordinator: WhenHubCoordinator,
    config_entry: ConfigEntry,
    event_data: dict,
) -> list[AnniversarySensor]:
    """Create sensor entities for Anniversary events.

    Anniversary events repeat annually and provide sensors for:
    - Days until next anniversary
    - Days since last anniversary
    - Countdown text to next anniversary
    - Count of total occurrences
    - Next anniversary date
    - Last anniversary date

    Args:
        coordinator: The data update coordinator
        config_entry: Home Assistant config entry
        event_data: Anniversary event configuration data

    Returns:
        List of AnniversarySensor instances
    """
    return [
        AnniversarySensor(coordinator, config_entry, event_data, sensor_type)
        for sensor_type in ANNIVERSARY_SENSOR_TYPES
    ]


def _create_custom_pattern_sensors(
    coordinator: WhenHubCoordinator,
    config_entry: ConfigEntry,
    event_data: dict,
) -> list[CustomPatternSensor]:
    """Create sensor entities for Custom Pattern events (FR09)."""
    return [
        CustomPatternSensor(coordinator, config_entry, event_data, sensor_type)
        for sensor_type in CUSTOM_PATTERN_SENSOR_TYPES
    ]


def _create_url_memo_sensors(
    coordinator: WhenHubCoordinator,
    config_entry: ConfigEntry,
    event_data: dict,
) -> list:
    """Create URL and Memo sensor entities (FR11) for any event type.

    Sensors are only created when the corresponding field is non-empty,
    so they appear immediately without a disabled→enabled transition delay.
    """
    sensors = []
    if event_data.get(CONF_URL, ""):
        sensors.append(WhenHubUrlSensor(coordinator, config_entry, event_data))
    if event_data.get(CONF_MEMO, ""):
        sensors.append(WhenHubMemoSensor(coordinator, config_entry, event_data))
    return sensors


def _create_special_sensors(
    coordinator: WhenHubCoordinator,
    config_entry: ConfigEntry,
    event_data: dict,
) -> list[SpecialEventSensor]:
    """Create sensor entities for Special events.

    Special events are holidays and astronomical events that provide sensors for:
    - Days until next occurrence
    - Days since last occurrence
    - Countdown text to next occurrence
    - Next occurrence date
    - Last occurrence date

    Args:
        coordinator: The data update coordinator
        config_entry: Home Assistant config entry
        event_data: Special event configuration data

    Returns:
        List of SpecialEventSensor instances
    """
    return [
        SpecialEventSensor(coordinator, config_entry, event_data, sensor_type)
        for sensor_type in SPECIAL_SENSOR_TYPES
    ]
