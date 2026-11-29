"""Sensor module for WhenHub integration.

This module exports the sensor classes for all WhenHub event types:
- TripSensor: Multi-day events with start and end dates
- MilestoneSensor: One-time events with a single target date
- AnniversarySensor: Recurring yearly events
- SpecialEventSensor: Holidays and astronomical events

Each sensor class inherits from BaseCountdownSensor and provides
event-specific calculations and attributes.
"""
from .anniversary import AnniversarySensor
from .milestone import MilestoneSensor
from .special import SpecialEventSensor
from .trip import TripSensor
from .url_memo import WhenHubMemoSensor, WhenHubUrlSensor

__all__ = [
    "TripSensor",
    "MilestoneSensor",
    "AnniversarySensor",
    "SpecialEventSensor",
    "WhenHubUrlSensor",
    "WhenHubMemoSensor",
]
