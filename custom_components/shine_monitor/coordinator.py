"""DataUpdateCoordinator for the Shine Monitor integration."""

from __future__ import annotations

from datetime import timedelta
import logging
import time
from typing import Any
from urllib.parse import quote

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    ShineMonitorAuthError,
    ShineMonitorError,
    ShineMonitorNoRecordError,
    authenticate,
    signed_request,
)
from .const import (
    CONF_SECRET,
    CONF_TOKEN,
    DEFAULT_CURRENCY,
    DEVICE_REFRESH_INTERVAL_HOURS,
    DOMAIN,
    MAX_DEVICES_TO_POLL,
    MAX_REAUTH_RETRIES,
    REAUTH_INTERVAL_HOURS,
    UPDATE_INTERVAL_MINUTES,
)

_LOGGER = logging.getLogger(__name__)

UPDATE_INTERVAL = timedelta(minutes=UPDATE_INTERVAL_MINUTES)
REAUTH_INTERVAL = timedelta(hours=REAUTH_INTERVAL_HOURS)
DEVICE_REFRESH_INTERVAL = timedelta(hours=DEVICE_REFRESH_INTERVAL_HOURS)

# Error descriptions indicating an endpoint isn't available for this portal/account.
_UNSUPPORTED_ERROR_MARKERS = (
    "ERR_ACTION",
    "ERR_NO_SUCH",
    "ERR_NOT_SUPPORT",
    "ERR_PERMISSION",
    "ERR_UNSUPPORT",
    "UNKNOWN_ACTION",
)

# Canonical telemetry key -> possible ShineMonitor parameter titles/keys (lowercased).
TELEMETRY_ALIASES: dict[str, tuple[str, ...]] = {
    "pv_power": (
        "pv_output_power",
        "pv power",
        "pv output power",
        "solar power",
        "ppv",
    ),
    "pv1_power": ("pv1_input_power", "pv1 power", "ppv1"),
    "pv2_power": ("pv2_input_power", "pv2 power", "ppv2"),
    "pv1_voltage": ("pv1_input_voltage", "pv1 voltage", "vpv1"),
    "pv2_voltage": ("pv2_input_voltage", "pv2 voltage", "vpv2"),
    "pv1_current": ("pv1_input_current", "pv1 current", "ipv1"),
    "pv2_current": ("pv2_input_current", "pv2 current", "ipv2"),
    "battery_soc": (
        "battery_soc",
        "battery soc",
        "soc",
        "battery capacity",
    ),
    "battery_power": ("battery_active_power", "battery power", "pbat"),
    "battery_voltage": ("battery_voltage", "battery voltage", "vbat"),
    "battery_current": ("battery_current", "battery current", "ibat"),
    "battery_charge_today": (
        "battery_energy_today_charge",
        "charge_energy_to_batter",
        "battery charge today",
    ),
    "battery_discharge_today": (
        "battery_energy_today_discharge",
        "charge_energy_from_batter",
        "battery discharge today",
    ),
    "grid_power": ("grid_active_power", "grid power", "pgrid"),
    "grid_voltage": ("grid_voltage", "grid voltage", "vac", "ac voltage", "ua"),
    "grid_frequency": ("grid_frequency", "grid frequency", "fac", "ac frequency"),
    "grid_import_total": ("e_gridin_total", "grid import total", "energy buy total"),
    "grid_export_total": ("e_gridout_total", "grid export total", "energy sell total"),
    "load_power": ("load_active_power", "load power", "ac output active power", "pload"),
    "output_power": ("output_power", "active output power", "output active power"),
    "inverter_temperature": (
        "inverter_temperature",
        "inverter temperature",
        "inner temperature",
        "temperature",
        "device temperature",
    ),
}

_ALIAS_TO_CANONICAL: dict[str, str] = {
    alias: canonical
    for canonical, aliases in TELEMETRY_ALIASES.items()
    for alias in aliases
}


def _to_float(value: Any) -> float | None:
    """Safely parse a numeric value as float."""
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_online_status(value: Any) -> bool | None:
    """Interpret ShineMonitor plant/collector online status codes."""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    text = str(value).strip().upper()
    if text in ("ONLINE", "PLANT_STATUS_ONLINE", "NORMAL", "TRUE", "1"):
        return True
    if text in (
        "OFFLINE",
        "PLANT_STATUS_OFFLINE",
        "FAULT",
        "ALARM",
        "PLANT_STATUS_FAULT",
        "FALSE",
        "0",
    ):
        return False
    return None


def _extract_energy_value(dat: Any) -> float | None:
    """Extract an energy total (kWh) from scalar or series ShineMonitor responses."""
    if isinstance(dat, dict):
        for key in ("energy", "totalsum", "totalEnergy", "energyTotal"):
            val = _to_float(dat.get(key))
            if val is not None:
                return val
        for list_key in ("perday", "permonth", "peryear", "energy"):
            series = dat.get(list_key)
            if isinstance(series, list) and series:
                values = [
                    _to_float(item.get("val"))
                    for item in series
                    if isinstance(item, dict)
                ]
                numeric = [v for v in values if v is not None]
                if numeric:
                    return round(sum(numeric), 3)
    return _to_float(dat)


def _extract_telemetry_from_payload(dat: Any) -> dict[str, float]:
    """Normalize ShineMonitor device last-data responses into canonical metrics."""
    telemetry: dict[str, float] = {}

    def _record(raw_key: Any, raw_val: Any) -> None:
        if raw_key is None:
            return
        normalized = str(raw_key).strip().lower()
        canonical = _ALIAS_TO_CANONICAL.get(normalized)
        if canonical is None:
            return
        val = _to_float(raw_val)
        if val is not None:
            telemetry.setdefault(canonical, val)

    if isinstance(dat, dict):
        # Format 1: {"title": [...], "row": [{"field": [...]}]}
        titles = dat.get("title")
        rows = dat.get("row")
        if isinstance(titles, list) and isinstance(rows, list) and rows:
            first_row = rows[0]
            fields = first_row.get("field") if isinstance(first_row, dict) else None
            if isinstance(fields, list):
                for title_item, field_val in zip(titles, fields):
                    title_name = (
                        title_item.get("title")
                        if isinstance(title_item, dict)
                        else title_item
                    )
                    _record(title_name, field_val)

        # Format 2: {"pars": [{"id": ..., "par": ..., "val": ...}]} or nested dict
        for list_key in ("pars", "data", "item"):
            items = dat.get(list_key)
            if isinstance(items, list):
                for item in items:
                    if isinstance(item, dict):
                        val = item.get("val", item.get("value"))
                        _record(item.get("par"), val)
                        _record(item.get("title"), val)
                        _record(item.get("id"), val)

        # Format 3: flat dictionary of key -> value
        for key, value in dat.items():
            if not isinstance(value, (dict, list)):
                _record(key, value)

    elif isinstance(dat, list):
        for item in dat:
            if isinstance(item, dict):
                val = item.get("val", item.get("value"))
                _record(item.get("par"), val)
                _record(item.get("title"), val)
                _record(item.get("id"), val)

    return telemetry


def _parse_warnings(dat: Any) -> list[dict[str, Any]]:
    """Extract normalized warning/fault entries from queryDeviceWarning."""
    items: list[Any] = []
    if isinstance(dat, list):
        items = dat
    elif isinstance(dat, dict):
        for key in ("warning", "warnings", "fault", "faults", "list", "row"):
            candidate = dat.get(key)
            if isinstance(candidate, list):
                items = candidate
                break

    warnings: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        status = item.get("status")
        # Ignore explicitly cleared/resolved warnings when status signals inactive.
        if status is not None and str(status).strip().lower() in (
            "cleared",
            "resolved",
            "recovered",
            "0",
            "false",
        ):
            continue
        warnings.append(
            {
                "code": item.get("code") or item.get("errCode"),
                "message": item.get("content") or item.get("msg") or item.get("desc"),
                "time": item.get("time") or item.get("occurTime") or item.get("gts"),
                "status": status,
            }
        )
    return warnings


def _extract_devices(dat: Any) -> list[dict[str, str]]:
    """Extract unique device descriptors from queryPlantDeviceView."""
    found: list[dict[str, str]] = []
    seen: set[str] = set()

    def _visit(node: Any, inherited_pn: str = "") -> None:
        if isinstance(node, list):
            for entry in node:
                _visit(entry, inherited_pn)
            return
        if not isinstance(node, dict):
            return

        pn = str(node.get("pn") or inherited_pn or "")
        devcode = node.get("devcode")
        devaddr = node.get("devaddr")
        if pn and devcode is not None and devaddr is not None:
            sn = str(node.get("sn") or "")
            key = sn or f"{pn}_{devaddr}_{devcode}"
            if key not in seen:
                seen.add(key)
                found.append(
                    {
                        "key": key,
                        "pn": pn,
                        "devcode": str(devcode),
                        "devaddr": str(devaddr),
                        "sn": sn,
                        "alias": str(
                            node.get("alias")
                            or node.get("name")
                            or node.get("devalias")
                            or sn
                            or f"Inverter {devaddr}"
                        ),
                        "status": str(node.get("status", "")),
                    }
                )

        for nested_key in ("device", "devices", "collector", "collectors", "children"):
            nested = node.get(nested_key)
            if nested:
                _visit(nested, pn)

    _visit(dat)
    return found[:MAX_DEVICES_TO_POLL]


def _extract_collectors(dat: Any) -> list[dict[str, Any]]:
    """Extract collector/datalogger entries from queryCollectors."""
    raw_list: list[Any] = []
    if isinstance(dat, list):
        raw_list = dat
    elif isinstance(dat, dict):
        for key in ("collector", "collectors", "datalogger", "list"):
            candidate = dat.get(key)
            if isinstance(candidate, list):
                raw_list = candidate
                break

    collectors: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in raw_list:
        if not isinstance(item, dict):
            continue
        pn = str(item.get("pn") or "").strip()
        if not pn or pn in seen:
            continue
        seen.add(pn)
        raw_status = item.get("status")
        collectors.append(
            {
                "pn": pn,
                "name": str(item.get("alias") or item.get("name") or f"Datalogger {pn}"),
                "online": _parse_online_status(raw_status),
                "status": raw_status,
            }
        )
    return collectors


class ShineMonitorDataUpdateCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Class to manage fetching Shine Monitor data."""

    def __init__(
        self,
        hass: HomeAssistant,
        username: str,
        password: str,
        company_key: str,
        plant_id: str | int,
        token: str,
        secret: str,
        plant_name: str | None = None,
        config_entry: ConfigEntry | None = None,
    ) -> None:
        """Initialize the data update coordinator."""
        self.username = username
        self.password = password
        self.company_key = company_key
        self.plant_id = str(plant_id)
        self.plant_name = plant_name or f"Plant {plant_id}"
        self.token = token
        self.secret = secret
        self.config_entry = config_entry
        self.last_reauth = time.time()
        self._last_device_refresh = 0.0
        self._devices_cache: list[dict[str, str]] = []
        self._unsupported_actions: set[str] = set()
        super().__init__(hass, _LOGGER, name=DOMAIN, update_interval=UPDATE_INTERVAL)

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch plant, collector, and device data from the Shine Monitor API."""
        if time.time() - self.last_reauth >= REAUTH_INTERVAL.total_seconds():
            await self._reauthenticate()

        for attempt in range(MAX_REAUTH_RETRIES + 1):
            try:
                return await self._fetch_all_data()
            except ShineMonitorAuthError as err:
                if attempt < MAX_REAUTH_RETRIES:
                    _LOGGER.info("ShineMonitor token expired; re-authenticating")
                    await self._reauthenticate()
                    continue
                raise UpdateFailed(f"Authentication failed: {err}") from err
            except ShineMonitorError as err:
                raise UpdateFailed(f"Error fetching ShineMonitor data: {err}") from err

        raise UpdateFailed("Failed to fetch ShineMonitor data after re-authentication")

    async def _fetch_all_data(self) -> dict[str, Any]:
        """Fetch core metrics plus optional enriched plant/device metrics."""
        current_power = await self._fetch_current_power()
        daily_energy = await self._fetch_total_power()
        profit_data = await self._fetch_profit_data()

        now = dt_util.now()
        month_str = now.strftime("%Y-%m")
        year_str = now.strftime("%Y")

        # Optional plant-level endpoints degrade gracefully if unsupported.
        plant_info = await self._fetch_plant_info()
        energy_month = await self._fetch_energy_period(
            "queryPlantEnergyMonth", f"&plantid={self.plant_id}&date={month_str}"
        )
        energy_year = await self._fetch_energy_period(
            "queryPlantEnergyYear", f"&plantid={self.plant_id}&date={year_str}"
        )
        energy_total = await self._fetch_energy_period(
            "queryPlantEnergyTotal", f"&plantid={self.plant_id}"
        )
        plants_profit = await self._fetch_plants_profit_summary()
        collectors = await self._fetch_collectors()

        # Refresh discovered device list periodically.
        if (
            not self._devices_cache
            or time.time() - self._last_device_refresh
            >= DEVICE_REFRESH_INTERVAL.total_seconds()
        ):
            await self._refresh_devices()

        devices_data, total_warnings, all_warnings = await self._fetch_devices_data()
        alarm_count = await self._fetch_alarm_count()

        if energy_total is None and plant_info.get("energy_total") is not None:
            energy_total = plant_info["energy_total"]
        if energy_total is None and plants_profit.get("energy_total") is not None:
            energy_total = plants_profit["energy_total"]

        currency = (
            plant_info.get("currency")
            or plants_profit.get("currency")
            or profit_data.get("currency")
            or DEFAULT_CURRENCY
        )
        profit_total = plant_info.get("profit_total")
        if profit_total is None:
            profit_total = plants_profit.get("profit_total")

        trees = profit_data.get("trees")
        if trees is None:
            trees = plants_profit.get("trees")

        active_warnings_count: int | None
        if alarm_count is not None:
            active_warnings_count = alarm_count
        elif devices_data:
            active_warnings_count = total_warnings
        else:
            active_warnings_count = None

        return {
            # Core existing keys (preserved for compatibility)
            "current_power": current_power,
            "total_energy": daily_energy,
            "profit": profit_data.get("profit", 0.0),
            "coal": profit_data.get("coal", 0.0),
            "co2": profit_data.get("co2", 0.0),
            "so2": profit_data.get("so2", 0.0),
            "last_updated": now,
            # Enriched plant-level data
            "energy_month": energy_month,
            "energy_year": energy_year,
            "energy_total": energy_total,
            "capacity": plant_info.get("capacity"),
            "plant_online": plant_info.get("online"),
            "plant_status": plant_info.get("status"),
            "currency": currency,
            "profit_total": profit_total,
            "trees": trees,
            "address": plant_info.get("address"),
            "timezone": plant_info.get("timezone"),
            # Collectors, devices, warnings & live inverter telemetry
            "collectors": collectors,
            "devices": devices_data,
            "active_warnings": active_warnings_count,
            "warnings": all_warnings,
        }

    async def _reauthenticate(self) -> None:
        """Re-authenticate, update token/secret in memory and persist if possible."""
        session = async_get_clientsession(self.hass)
        try:
            token, secret = await authenticate(
                session, self.username, self.password, self.company_key
            )
        except ShineMonitorError as err:
            raise UpdateFailed(f"Re-authentication failed: {err}") from err

        self.token = token
        self.secret = secret
        self.last_reauth = time.time()

        if self.config_entry is not None:
            updated_data = {
                **self.config_entry.data,
                CONF_TOKEN: token,
                CONF_SECRET: secret,
            }
            self.hass.config_entries.async_update_entry(
                self.config_entry, data=updated_data
            )

    async def _signed_get(self, action: str, context: str) -> Any:
        """Perform an authenticated API call using Home Assistant's shared session."""
        session = async_get_clientsession(self.hass)
        return await signed_request(session, self.token, self.secret, action, context)

    async def _optional_get(self, action_name: str, query_suffix: str) -> Any | None:
        """Call an optional endpoint, returning None on non-auth failures."""
        if action_name in self._unsupported_actions:
            return None
        try:
            return await self._signed_get(
                f"&action={action_name}{query_suffix}", action_name
            )
        except ShineMonitorAuthError:
            raise
        except ShineMonitorNoRecordError:
            _LOGGER.debug("No record for optional endpoint %s", action_name)
            return None
        except ShineMonitorError as err:
            err_upper = str(err).upper()
            if any(marker in err_upper for marker in _UNSUPPORTED_ERROR_MARKERS):
                _LOGGER.info(
                    "Disabling unsupported ShineMonitor action %s: %s",
                    action_name,
                    err,
                )
                self._unsupported_actions.add(action_name)
            else:
                _LOGGER.debug("Optional endpoint %s failed: %s", action_name, err)
            return None

    async def _fetch_current_power(self) -> float:
        """Fetch current active output power (kW)."""
        try:
            # Exact ShineMonitor endpoint spelling: "Ouput" (missing 't')
            dat = await self._signed_get(
                f"&action=queryPlantsActiveOuputPowerCurrent&plantid={self.plant_id}",
                "queryPlantsActiveOuputPowerCurrent",
            )
            value = _to_float(dat.get("outputPower")) if isinstance(dat, dict) else None
            return value if value is not None else 0.0
        except ShineMonitorNoRecordError:
            return 0.0

    async def _fetch_total_power(self) -> float:
        """Fetch today's energy production (kWh) via queryPlantEnergyDay."""
        try:
            dat = await self._signed_get(
                f"&action=queryPlantEnergyDay&plantid={self.plant_id}",
                "queryPlantEnergyDay",
            )
            value = _extract_energy_value(dat)
            return value if value is not None else 0.0
        except ShineMonitorNoRecordError:
            return 0.0

    async def _fetch_profit_data(self) -> dict[str, Any]:
        """Fetch daily profit and environmental savings data."""
        defaults: dict[str, Any] = {
            "profit": 0.0,
            "coal": 0.0,
            "co2": 0.0,
            "so2": 0.0,
            "currency": None,
            "trees": None,
        }
        try:
            dat = await self._signed_get(
                f"&action=queryPlantsProfitOneDay&plantid={self.plant_id}",
                "queryPlantsProfitOneDay",
            )
        except ShineMonitorNoRecordError:
            return defaults

        plants = dat.get("plant") if isinstance(dat, dict) else None
        if not isinstance(plants, list) or not plants:
            return defaults

        plant_data = plants[0]
        if not isinstance(plant_data, dict):
            return defaults

        raw_currency = plant_data.get("currency") or plant_data.get("moneyUnit")
        return {
            "profit": _to_float(plant_data.get("profit")) or 0.0,
            "coal": _to_float(plant_data.get("coal")) or 0.0,
            "co2": _to_float(plant_data.get("co2")) or 0.0,
            "so2": _to_float(plant_data.get("so2")) or 0.0,
            "currency": str(raw_currency).strip() if raw_currency else None,
            "trees": _to_float(plant_data.get("tree") or plant_data.get("trees")),
        }

    async def _fetch_plant_info(self) -> dict[str, Any]:
        """Fetch plant metadata, status, installed capacity, and currency."""
        dat = await self._optional_get("queryPlantInfo", f"&pid={self.plant_id}")
        if not isinstance(dat, dict):
            return {}

        raw_status = dat.get("status")
        raw_currency = dat.get("currency") or dat.get("moneyUnit")
        return {
            "status": raw_status,
            "online": _parse_online_status(raw_status),
            "capacity": _to_float(
                dat.get("nominalPower") or dat.get("capacity") or dat.get("power")
            ),
            "currency": str(raw_currency).strip() if raw_currency else None,
            "energy_total": _to_float(
                dat.get("totalsum") or dat.get("energyTotal") or dat.get("totalEnergy")
            ),
            "profit_total": _to_float(
                dat.get("money") or dat.get("totalProfit") or dat.get("profitTotal")
            ),
            "address": dat.get("address") or dat.get("city"),
            "timezone": dat.get("timezone"),
        }

    async def _fetch_energy_period(self, action_name: str, suffix: str) -> float | None:
        """Fetch monthly, yearly, or lifetime energy generation (kWh)."""
        dat = await self._optional_get(action_name, suffix)
        if dat is None:
            return None
        return _extract_energy_value(dat)

    async def _fetch_plants_profit_summary(self) -> dict[str, Any]:
        """Fetch lifetime profit/savings summary from queryPlantsProfit."""
        dat = await self._optional_get("queryPlantsProfit", "&page=0&pagesize=50")
        if not isinstance(dat, dict):
            return {}

        items = dat.get("plant") or dat.get("plants") or dat.get("list") or []
        if not isinstance(items, list):
            return {}

        match = next(
            (
                item
                for item in items
                if isinstance(item, dict) and str(item.get("pid")) == self.plant_id
            ),
            None,
        )
        if match is None:
            return {}

        raw_currency = match.get("currency") or match.get("moneyUnit")
        return {
            "currency": str(raw_currency).strip() if raw_currency else None,
            "profit_total": _to_float(
                match.get("totalprofit") or match.get("money") or match.get("profit")
            ),
            "energy_total": _to_float(
                match.get("totalenergy") or match.get("totalsum")
            ),
            "trees": _to_float(match.get("tree") or match.get("trees")),
        }

    async def _fetch_collectors(self) -> list[dict[str, Any]]:
        """Fetch datalogger/collector online status for this plant."""
        dat = await self._optional_get(
            "queryCollectors", f"&plantid={self.plant_id}&page=0"
        )
        if dat is None:
            return []
        return _extract_collectors(dat)

    async def _refresh_devices(self) -> None:
        """Discover devices linked to this plant via queryPlantDeviceView."""
        self._last_device_refresh = time.time()
        dat = await self._optional_get(
            "queryPlantDeviceView", f"&plantid={self.plant_id}"
        )
        if dat is None:
            return
        devices = _extract_devices(dat)
        if devices:
            self._devices_cache = devices

    async def _fetch_devices_data(
        self,
    ) -> tuple[dict[str, dict[str, Any]], int, list[dict[str, Any]]]:
        """Fetch live telemetry and active warnings for discovered devices."""
        devices_data: dict[str, dict[str, Any]] = {}
        total_warnings = 0
        all_warnings: list[dict[str, Any]] = []

        for device in self._devices_cache:
            pn = quote(device["pn"], safe="")
            devcode = quote(device["devcode"], safe="")
            devaddr = quote(device["devaddr"], safe="")
            sn = quote(device["sn"], safe="")

            query = f"&pn={pn}&devcode={devcode}&devaddr={devaddr}"
            if sn:
                query += f"&sn={sn}"

            telemetry_dat = await self._optional_get("queryDeviceLastData", query)
            if telemetry_dat is None:
                telemetry_dat = await self._optional_get("querySPDeviceLastData", query)
            telemetry = (
                _extract_telemetry_from_payload(telemetry_dat)
                if telemetry_dat is not None
                else {}
            )

            warning_query = f"&pn={pn}&devcode={devcode}&devaddr={devaddr}"
            warning_dat = await self._optional_get("queryDeviceWarning", warning_query)
            warnings = _parse_warnings(warning_dat) if warning_dat is not None else []
            total_warnings += len(warnings)
            for warning in warnings:
                all_warnings.append({"device": device["alias"], **warning})

            devices_data[device["key"]] = {
                **device,
                "telemetry": telemetry,
                "warnings": warnings,
                "has_warning_data": warning_dat is not None,
            }

        return devices_data, total_warnings, all_warnings

    async def _fetch_alarm_count(self) -> int | None:
        """Fetch active alarm count if supported by the portal."""
        dat = await self._optional_get("queryAlarmNum", f"&plantid={self.plant_id}")
        if isinstance(dat, dict):
            for key in ("num", "count", "alarmNum", "total"):
                val = _to_float(dat.get(key))
                if val is not None:
                    return int(val)
        elif isinstance(dat, (int, float)):
            return int(dat)
        return None
