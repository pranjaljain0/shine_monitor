"""Shared base entity classes for the Shine Monitor integration."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ShineMonitorDataUpdateCoordinator


def plant_device_info(coordinator: ShineMonitorDataUpdateCoordinator) -> DeviceInfo:
    """Return DeviceInfo for the Shine Monitor solar plant."""
    return DeviceInfo(
        identifiers={(DOMAIN, coordinator.plant_id)},
        name=coordinator.plant_name,
        manufacturer="Shine Monitor",
        model="Solar Plant",
    )


def collector_device_info(
    coordinator: ShineMonitorDataUpdateCoordinator,
    pn: str,
    name: str,
) -> DeviceInfo:
    """Return DeviceInfo for a Shine Monitor datalogger/collector."""
    return DeviceInfo(
        identifiers={(DOMAIN, f"collector_{pn}")},
        name=name,
        manufacturer="Shine Monitor",
        model="Datalogger",
        serial_number=pn,
        via_device=(DOMAIN, coordinator.plant_id),
    )


def inverter_device_info(
    coordinator: ShineMonitorDataUpdateCoordinator,
    device_key: str,
    device: dict,
) -> DeviceInfo:
    """Return DeviceInfo for an inverter or monitored device."""
    return DeviceInfo(
        identifiers={(DOMAIN, f"device_{device_key}")},
        name=device.get("alias") or f"Device {device_key}",
        manufacturer="Shine Monitor",
        model=f"Inverter ({device.get('devcode', 'unknown')})",
        serial_number=device.get("sn") or None,
        via_device=(DOMAIN, coordinator.plant_id),
    )


class ShineMonitorPlantEntity(CoordinatorEntity[ShineMonitorDataUpdateCoordinator]):
    """Base entity attached to the plant device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: ShineMonitorDataUpdateCoordinator) -> None:
        """Initialize the plant entity."""
        super().__init__(coordinator)
        self._attr_device_info = plant_device_info(coordinator)
