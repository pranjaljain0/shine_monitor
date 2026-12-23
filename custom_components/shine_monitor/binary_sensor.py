"""Binary sensor platform for the Shine Monitor integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ShineMonitorDataUpdateCoordinator
from .entity import (
    ShineMonitorPlantEntity,
    collector_device_info,
    inverter_device_info,
)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Shine Monitor binary sensor platform from a config entry."""
    coordinator: ShineMonitorDataUpdateCoordinator = hass.data[DOMAIN][
        config_entry.entry_id
    ]
    data = coordinator.data or {}
    entities: list[BinarySensorEntity] = []

    if data.get("plant_online") is not None:
        entities.append(PlantOnlineBinarySensor(coordinator))

    for collector in data.get("collectors") or []:
        if collector.get("online") is not None:
            entities.append(
                CollectorOnlineBinarySensor(
                    coordinator,
                    collector["pn"],
                    collector["name"],
                )
            )

    for device_key, device in (data.get("devices") or {}).items():
        if device.get("has_warning_data"):
            entities.append(
                DeviceWarningBinarySensor(coordinator, device_key, device)
            )

    if entities:
        async_add_entities(entities)


class PlantOnlineBinarySensor(ShineMonitorPlantEntity, BinarySensorEntity):
    """Binary sensor indicating whether the solar plant is online."""

    _attr_name = "Online"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(self, coordinator: ShineMonitorDataUpdateCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.plant_id}_online"

    @property
    def is_on(self) -> bool | None:
        """Return True if the plant reports online."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.get("plant_online")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose raw plant metadata attributes."""
        if self.coordinator.data is None:
            return {}
        attrs: dict[str, Any] = {}
        for key in ("plant_status", "address", "timezone"):
            value = self.coordinator.data.get(key)
            if value is not None:
                attrs[key] = value
        return attrs


class CollectorOnlineBinarySensor(
    CoordinatorEntity[ShineMonitorDataUpdateCoordinator], BinarySensorEntity
):
    """Binary sensor indicating whether a datalogger/collector is online."""

    _attr_has_entity_name = True
    _attr_name = "Online"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self,
        coordinator: ShineMonitorDataUpdateCoordinator,
        pn: str,
        name: str,
    ) -> None:
        """Initialize the collector connectivity sensor."""
        super().__init__(coordinator)
        self._pn = pn
        self._attr_unique_id = f"{coordinator.plant_id}_collector_{pn}_online"
        self._attr_device_info = collector_device_info(coordinator, pn, name)

    @property
    def is_on(self) -> bool | None:
        """Return True if this collector is online."""
        if self.coordinator.data is None:
            return None
        for collector in self.coordinator.data.get("collectors") or []:
            if collector.get("pn") == self._pn:
                return collector.get("online")
        return None


class DeviceWarningBinarySensor(
    CoordinatorEntity[ShineMonitorDataUpdateCoordinator], BinarySensorEntity
):
    """Binary sensor indicating active warnings/faults on a device."""

    _attr_has_entity_name = True
    _attr_name = "Warning"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(
        self,
        coordinator: ShineMonitorDataUpdateCoordinator,
        device_key: str,
        device: dict[str, Any],
    ) -> None:
        """Initialize the device warning sensor."""
        super().__init__(coordinator)
        self._device_key = device_key
        self._attr_unique_id = f"{coordinator.plant_id}_{device_key}_warning"
        self._attr_device_info = inverter_device_info(coordinator, device_key, device)

    def _get_warnings(self) -> list[dict[str, Any]]:
        """Return active warnings list for this device."""
        if self.coordinator.data is None:
            return []
        device = (self.coordinator.data.get("devices") or {}).get(self._device_key)
        if not device:
            return []
        return device.get("warnings") or []

    @property
    def is_on(self) -> bool:
        """Return True if the device has any active warning."""
        return len(self._get_warnings()) > 0

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose active warning details."""
        warnings = self._get_warnings()
        return {
            "count": len(warnings),
            "warnings": warnings[:20],
        }
