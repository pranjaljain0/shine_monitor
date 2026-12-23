"""Sensor platform for the Shine Monitor integration."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfMass,
    UnitOfPower,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DEFAULT_CURRENCY, DOMAIN
from .coordinator import ShineMonitorDataUpdateCoordinator
from .entity import ShineMonitorPlantEntity, inverter_device_info


@dataclass(frozen=True)
class ShineMonitorTelemetryDescription(SensorEntityDescription):
    """Describe a dynamically discovered device telemetry sensor."""


TELEMETRY_SENSOR_DESCRIPTIONS: dict[str, ShineMonitorTelemetryDescription] = {
    "pv_power": ShineMonitorTelemetryDescription(
        key="pv_power",
        name="PV Power",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
    ),
    "pv1_power": ShineMonitorTelemetryDescription(
        key="pv1_power",
        name="PV1 Power",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
    ),
    "pv2_power": ShineMonitorTelemetryDescription(
        key="pv2_power",
        name="PV2 Power",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
    ),
    "pv1_voltage": ShineMonitorTelemetryDescription(
        key="pv1_voltage",
        name="PV1 Voltage",
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
    ),
    "pv2_voltage": ShineMonitorTelemetryDescription(
        key="pv2_voltage",
        name="PV2 Voltage",
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
    ),
    "pv1_current": ShineMonitorTelemetryDescription(
        key="pv1_current",
        name="PV1 Current",
        device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
    ),
    "pv2_current": ShineMonitorTelemetryDescription(
        key="pv2_current",
        name="PV2 Current",
        device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
    ),
    "battery_soc": ShineMonitorTelemetryDescription(
        key="battery_soc",
        name="Battery SoC",
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
    ),
    "battery_power": ShineMonitorTelemetryDescription(
        key="battery_power",
        name="Battery Power",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
    ),
    "battery_voltage": ShineMonitorTelemetryDescription(
        key="battery_voltage",
        name="Battery Voltage",
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
    ),
    "battery_current": ShineMonitorTelemetryDescription(
        key="battery_current",
        name="Battery Current",
        device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
    ),
    "battery_charge_today": ShineMonitorTelemetryDescription(
        key="battery_charge_today",
        name="Battery Charge Today",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
    ),
    "battery_discharge_today": ShineMonitorTelemetryDescription(
        key="battery_discharge_today",
        name="Battery Discharge Today",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
    ),
    "grid_power": ShineMonitorTelemetryDescription(
        key="grid_power",
        name="Grid Power",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
    ),
    "grid_voltage": ShineMonitorTelemetryDescription(
        key="grid_voltage",
        name="Grid Voltage",
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
    ),
    "grid_frequency": ShineMonitorTelemetryDescription(
        key="grid_frequency",
        name="Grid Frequency",
        device_class=SensorDeviceClass.FREQUENCY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
    ),
    "grid_import_total": ShineMonitorTelemetryDescription(
        key="grid_import_total",
        name="Grid Import Total",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
    ),
    "grid_export_total": ShineMonitorTelemetryDescription(
        key="grid_export_total",
        name="Grid Export Total",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
    ),
    "load_power": ShineMonitorTelemetryDescription(
        key="load_power",
        name="Load Power",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
    ),
    "output_power": ShineMonitorTelemetryDescription(
        key="output_power",
        name="Output Power",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
    ),
    "inverter_temperature": ShineMonitorTelemetryDescription(
        key="inverter_temperature",
        name="Inverter Temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
    ),
}


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Shine Monitor sensor platform from a config entry."""
    coordinator: ShineMonitorDataUpdateCoordinator = hass.data[DOMAIN][
        config_entry.entry_id
    ]
    data = coordinator.data or {}

    # Core sensors (always registered, preserving existing unique_id values)
    entities: list[SensorEntity] = [
        CurrentSolarPowerSensor(coordinator),
        TotalSolarProductionSensor(coordinator),
        ProfitSensor(coordinator),
        CoalSavingSensor(coordinator),
        CO2ReductionSensor(coordinator),
        SO2ReductionSensor(coordinator),
        LastUpdatedSensor(coordinator),
    ]

    # Optional plant-level sensors registered only when supported by the portal
    if data.get("energy_month") is not None:
        entities.append(MonthlySolarProductionSensor(coordinator))
    if data.get("energy_year") is not None:
        entities.append(YearlySolarProductionSensor(coordinator))
    if data.get("energy_total") is not None:
        entities.append(LifetimeSolarProductionSensor(coordinator))
    if data.get("capacity") is not None:
        entities.append(PlantCapacitySensor(coordinator))
    if data.get("profit_total") is not None:
        entities.append(TotalProfitSensor(coordinator))
    if data.get("trees") is not None:
        entities.append(TreesSavedSensor(coordinator))
    if data.get("active_warnings") is not None:
        entities.append(ActiveWarningsCountSensor(coordinator))

    # Dynamic inverter/device telemetry sensors
    devices = data.get("devices") or {}
    for device_key, device in devices.items():
        telemetry = device.get("telemetry") or {}
        for metric_key in telemetry:
            description = TELEMETRY_SENSOR_DESCRIPTIONS.get(metric_key)
            if description is not None:
                entities.append(
                    DeviceTelemetrySensor(coordinator, device_key, device, description)
                )

    async_add_entities(entities)


class CurrentSolarPowerSensor(ShineMonitorPlantEntity, SensorEntity):
    """Representation of current solar power sensor."""

    _attr_name = "Current Solar Production"
    _attr_device_class = SensorDeviceClass.POWER
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfPower.KILO_WATT

    def __init__(self, coordinator: ShineMonitorDataUpdateCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.plant_id}_current_power"

    @property
    def native_value(self) -> float | None:
        """Return the current solar output power in kW."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.get("current_power")


class TotalSolarProductionSensor(ShineMonitorPlantEntity, SensorEntity):
    """Representation of today's solar energy production (queryPlantEnergyDay).

    Preserves the historical unique_id suffix `_total_energy` for compatibility.
    """

    _attr_name = "Daily Solar Production"
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR

    def __init__(self, coordinator: ShineMonitorDataUpdateCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.plant_id}_total_energy"

    @property
    def native_value(self) -> float | None:
        """Return today's solar energy production in kWh."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.get("total_energy")


class MonthlySolarProductionSensor(ShineMonitorPlantEntity, SensorEntity):
    """Representation of monthly solar energy production."""

    _attr_name = "Monthly Solar Production"
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR

    def __init__(self, coordinator: ShineMonitorDataUpdateCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.plant_id}_energy_month"

    @property
    def native_value(self) -> float | None:
        """Return this month's solar energy production in kWh."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.get("energy_month")


class YearlySolarProductionSensor(ShineMonitorPlantEntity, SensorEntity):
    """Representation of yearly solar energy production."""

    _attr_name = "Yearly Solar Production"
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR

    def __init__(self, coordinator: ShineMonitorDataUpdateCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.plant_id}_energy_year"

    @property
    def native_value(self) -> float | None:
        """Return this year's solar energy production in kWh."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.get("energy_year")


class LifetimeSolarProductionSensor(ShineMonitorPlantEntity, SensorEntity):
    """Representation of lifetime cumulative solar energy production."""

    _attr_name = "Lifetime Solar Production"
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR

    def __init__(self, coordinator: ShineMonitorDataUpdateCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.plant_id}_energy_total"

    @property
    def native_value(self) -> float | None:
        """Return lifetime solar energy production in kWh."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.get("energy_total")


class PlantCapacitySensor(ShineMonitorPlantEntity, SensorEntity):
    """Representation of installed plant capacity."""

    _attr_name = "Installed Capacity"
    _attr_device_class = SensorDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.KILO_WATT
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: ShineMonitorDataUpdateCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.plant_id}_capacity"

    @property
    def native_value(self) -> float | None:
        """Return installed plant capacity in kW."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.get("capacity")


class ProfitSensor(ShineMonitorPlantEntity, SensorEntity):
    """Representation of daily solar profit sensor."""

    _attr_name = "Solar Profit"
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_state_class = SensorStateClass.TOTAL

    def __init__(self, coordinator: ShineMonitorDataUpdateCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.plant_id}_profit"

    @property
    def native_unit_of_measurement(self) -> str:
        """Return currency reported by the API, falling back to default."""
        if self.coordinator.data is None:
            return DEFAULT_CURRENCY
        return self.coordinator.data.get("currency") or DEFAULT_CURRENCY

    @property
    def native_value(self) -> float | None:
        """Return solar profit."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.get("profit")


class TotalProfitSensor(ShineMonitorPlantEntity, SensorEntity):
    """Representation of lifetime cumulative solar profit."""

    _attr_name = "Total Solar Profit"
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_state_class = SensorStateClass.TOTAL

    def __init__(self, coordinator: ShineMonitorDataUpdateCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.plant_id}_profit_total"

    @property
    def native_unit_of_measurement(self) -> str:
        """Return currency reported by the API, falling back to default."""
        if self.coordinator.data is None:
            return DEFAULT_CURRENCY
        return self.coordinator.data.get("currency") or DEFAULT_CURRENCY

    @property
    def native_value(self) -> float | None:
        """Return cumulative solar profit."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.get("profit_total")


class CoalSavingSensor(ShineMonitorPlantEntity, SensorEntity):
    """Representation of coal saving sensor."""

    _attr_name = "Coal Saving"
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfMass.KILOGRAMS

    def __init__(self, coordinator: ShineMonitorDataUpdateCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.plant_id}_coal"

    @property
    def native_value(self) -> float | None:
        """Return coal saved in kg."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.get("coal")


class CO2ReductionSensor(ShineMonitorPlantEntity, SensorEntity):
    """Representation of CO2 reduction sensor."""

    _attr_name = "CO2 Reduction"
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfMass.KILOGRAMS

    def __init__(self, coordinator: ShineMonitorDataUpdateCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.plant_id}_co2"

    @property
    def native_value(self) -> float | None:
        """Return CO2 reduction in kg."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.get("co2")


class SO2ReductionSensor(ShineMonitorPlantEntity, SensorEntity):
    """Representation of SO2 reduction sensor."""

    _attr_name = "SO2 Reduction"
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfMass.KILOGRAMS

    def __init__(self, coordinator: ShineMonitorDataUpdateCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.plant_id}_so2"

    @property
    def native_value(self) -> float | None:
        """Return SO2 reduction in kg."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.get("so2")


class TreesSavedSensor(ShineMonitorPlantEntity, SensorEntity):
    """Representation of equivalent trees planted/saved."""

    _attr_name = "Trees Saved"
    _attr_icon = "mdi:tree"
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = "trees"

    def __init__(self, coordinator: ShineMonitorDataUpdateCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.plant_id}_trees"

    @property
    def native_value(self) -> float | None:
        """Return equivalent trees saved."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.get("trees")


class ActiveWarningsCountSensor(ShineMonitorPlantEntity, SensorEntity):
    """Representation of active plant/device warnings count."""

    _attr_name = "Active Warnings"
    _attr_icon = "mdi:alert-outline"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: ShineMonitorDataUpdateCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.plant_id}_active_warnings"

    @property
    def native_value(self) -> int | None:
        """Return the active warning count."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.get("active_warnings")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose active warning details for automations and diagnostics."""
        if self.coordinator.data is None:
            return {}
        warnings = self.coordinator.data.get("warnings") or []
        return {"warnings": warnings[:20]}


class LastUpdatedSensor(ShineMonitorPlantEntity, SensorEntity):
    """Representation of the last successful coordinator update timestamp."""

    _attr_name = "Last Updated"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: ShineMonitorDataUpdateCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.plant_id}_last_updated"

    @property
    def native_value(self) -> datetime | None:
        """Return the timestamp of the last successful API refresh."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.get("last_updated")


class DeviceTelemetrySensor(
    CoordinatorEntity[ShineMonitorDataUpdateCoordinator], SensorEntity
):
    """Dynamic sensor exposing a telemetry metric for a discovered inverter/device."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: ShineMonitorDataUpdateCoordinator,
        device_key: str,
        device: dict[str, Any],
        description: ShineMonitorTelemetryDescription,
    ) -> None:
        """Initialize the device telemetry sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        self._device_key = device_key
        self._attr_unique_id = (
            f"{coordinator.plant_id}_{device_key}_{description.key}"
        )
        self._attr_device_info = inverter_device_info(coordinator, device_key, device)

    @property
    def native_value(self) -> float | None:
        """Return the latest telemetry value for this device metric."""
        if self.coordinator.data is None:
            return None
        device = (self.coordinator.data.get("devices") or {}).get(self._device_key)
        if not device:
            return None
        return (device.get("telemetry") or {}).get(self.entity_description.key)
