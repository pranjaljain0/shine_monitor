# Shine Monitor (`shine_monitor`)

Home Assistant custom integration (HACS-compatible) for monitoring solar power production, energy totals, profit, environmental savings, collectors, warnings, and inverter telemetry via the ShineMonitor cloud HTTP API.

- **Domain:** `shine_monitor` (`const.py`)
- **Repository:** `https://github.com/pranjaljain0/shine_monitor` (MIT License)
- **Codeowner:** `@pranjaljain0`
- **Manifest Version:** `1.2.0` (git tags: `v1.0.0`, `v1.0.1`, `v1.2.0`)
- **Minimum Home Assistant:** `2024.12.0` (`manifest.json` & `hacs.json`)
- **IoT Class:** `cloud_polling`
- **Platforms:** `sensor`, `binary_sensor`
- **Dependencies / Requirements:** `aiohttp`

## Repository Structure

```text
.
├── .gitignore
├── custom_components/shine_monitor/
│   ├── __init__.py          # Setup/unload, options reload listener, coordinator init
│   ├── api.py               # Shared ShineMonitor API client, SHA-1 signing, typed errors
│   ├── binary_sensor.py     # Plant/collector connectivity & device warning binary sensors
│   ├── config_flow.py       # 2-step UI config flow + credential-updating options flow
│   ├── const.py             # Domain, intervals, config keys, API base URL, defaults
│   ├── coordinator.py       # DataUpdateCoordinator (core + optional plant/device polling)
│   ├── entity.py            # Shared DeviceInfo helpers & ShineMonitorPlantEntity base
│   ├── logo.png             # Integration logo
│   ├── manifest.json        # HA integration metadata (v1.2.0)
│   ├── sensor.py            # Core, optional plant-level, and dynamic device telemetry sensors
│   ├── strings.json         # Base UI strings
│   └── translations/en.json # English config/options flow labels & errors
├── screenshots/             # README screenshots (1.png - 4.png)
├── hacs.json                # HACS metadata (content_in_root: false, HA 2024.12.0)
└── README.md                # User docs (install, company_key steps, features)
```

No CI workflow or committed test suite exists in this repo yet.

## Runtime Architecture

1. **`__init__.py`**
   - `PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR]`.
   - Reads `username`, `password`, `company_key` from `entry.options` falling back to `entry.data`.
   - Creates `ShineMonitorDataUpdateCoordinator` passing `plant_name` and `config_entry` (so refreshed tokens persist to `entry.data`).
   - Registers `entry.add_update_listener(_async_update_listener)` to reload on option changes.
2. **`api.py`**
   - Reuses HA's shared `aiohttp.ClientSession` via `async_get_clientsession(hass)` with `REQUEST_TIMEOUT_SECONDS = 30`.
   - Typed exceptions: `ShineMonitorError`, `ShineMonitorAuthError`, `ShineMonitorNoRecordError`, `ShineMonitorConnectionError`.
   - Functions: `authenticate()`, `signed_request()`, `fetch_plants()`.
   - URL-encodes `username` and `company_key` before signing so `sign` matches the transmitted action string.
3. **`config_flow.py`**
   - `ShineMonitorConfigFlow` (`VERSION = 1`): 2 steps (`user` -> `plant`), deduplicates plants via `async_set_unique_id(plant_id)` + `_abort_if_unique_id_configured()`, maps exceptions to translation keys (`invalid_auth`, `cannot_connect`, `no_plants`, `unknown`).
   - `ShineMonitorOptionsFlowHandler`: uses HA 2024.12+ automatic `self.config_entry` (no deprecated assignment in `__init__`), re-authenticates on submit, updates `token`/`secret` in `entry.data`, and saves updated credentials to `entry.options`.
4. **`coordinator.py`**
   - `UPDATE_INTERVAL = 5 min`, `REAUTH_INTERVAL = 24 hours`, `DEVICE_REFRESH_INTERVAL = 1 hour`, `MAX_DEVICES_TO_POLL = 10`, `MAX_REAUTH_RETRIES = 1`.
   - Bounded retry loop (no unbounded recursion) on `ShineMonitorAuthError` (`ERR_NO_AUTH`).
   - Persists re-authenticated `token` and `secret` back to `config_entry.data`.
   - Core endpoints fail the poll on non-auth errors; optional endpoints run via `_optional_get()` which gracefully returns `None` and remembers explicitly unsupported actions (`_UNSUPPORTED_ERROR_MARKERS`) to avoid redundant requests.
5. **`entity.py`**
   - Groups entities under `DeviceInfo` for the solar plant, each datalogger (`via_device`), and each discovered inverter (`via_device`), with `_attr_has_entity_name = True`.

## ShineMonitor API Protocol

- **Base URL:** `http://api.shinemonitor.com/public/` (plain HTTP)
- **Salt:** `str(int(time.time() * 1000))` (epoch ms)
- **Signing (SHA-1 hex digest):**
  - Auth: `sha1(salt + sha1(password) + action)`
  - Authenticated calls: `sha1(salt + secret + token + action)`
- **Response Convention:** `err == 0` indicates success; otherwise `desc` holds error codes (`ERR_NO_AUTH`, `ERR_NO_RECORD`, etc.).

### Core Actions (required)

| Action | Used In | Extracted Fields | `ERR_NO_RECORD` |
| --- | --- | --- | --- |
| `auth` (`&usr={u}&company-key={k}`) | `api.py` | `dat.token`, `dat.secret` | Raises `ShineMonitorAuthError` |
| `queryPlants` | `api.py` | `dat.plant[]` (`pid`, `name`) | Raises `ShineMonitorNoRecordError` |
| `queryPlantsActiveOuputPowerCurrent` (sic: `Ouput`) | `coordinator.py` | `dat.outputPower` (`float`, kW) | Returns `0.0` |
| `queryPlantEnergyDay` | `coordinator.py` | `dat.energy` (`float`, kWh — **today's energy**, mapped to `total_energy` key) | Returns `0.0` |
| `queryPlantsProfitOneDay` | `coordinator.py` | `dat.plant[0].{profit, coal, co2, so2}` (+ optional `currency`, `tree`/`trees`) | Returns zeros |

### Optional Enriched Actions (degrade gracefully)

| Action | Purpose | Extracted Data |
| --- | --- | --- |
| `queryPlantInfo` (`&pid={id}`) | Plant status & metadata | `online`, `status`, `capacity`, `currency`, `energy_total`, `profit_total`, `address`, `timezone` |
| `queryPlantEnergyMonth` (`&plantid={id}&date=YYYY-MM`) | Monthly energy | `energy_month` (scalar or summed series) |
| `queryPlantEnergyYear` (`&plantid={id}&date=YYYY`) | Yearly energy | `energy_year` (scalar or summed series) |
| `queryPlantEnergyTotal` (`&plantid={id}`) | Lifetime energy | `energy_total` (fallback: `queryPlantInfo` / `queryPlantsProfit`) |
| `queryPlantsProfit` (`&page=0&pagesize=50`) | Lifetime profit & savings | `currency`, `profit_total`, `energy_total`, `trees` |
| `queryCollectors` (`&plantid={id}&page=0`) | Datalogger status | `collectors[]` (`pn`, `name`, `online`, `status`) |
| `queryPlantDeviceView` (`&plantid={id}`) | Device discovery (refreshed hourly) | Up to 10 `{key, pn, devcode, devaddr, sn, alias, status}` |
| `queryDeviceLastData` (fallback: `querySPDeviceLastData`) | Live inverter telemetry | Normalized metrics via `TELEMETRY_ALIASES` (PV, battery, grid, load, output power, temperature) |
| `queryDeviceWarning` | Active device warnings/faults | Normalized active warnings (`code`, `message`, `time`, `status`) |
| `queryAlarmNum` (`&plantid={id}`) | Plant active alarm count | `active_warnings` (fallback: sum of device warnings) |

## Entities

### Sensors (`sensor.py`) — all use `native_value`

- **Always registered (7):**
  - `CurrentSolarPowerSensor` (`{plant_id}_current_power`, `POWER`, `MEASUREMENT`, `kW`)
  - `TotalSolarProductionSensor` (`{plant_id}_total_energy`, display name `"Daily Solar Production"`, `ENERGY`, `TOTAL_INCREASING`, `kWh` — backed by `queryPlantEnergyDay`)
  - `ProfitSensor` (`{plant_id}_profit`, `MONETARY`, `TOTAL`, dynamic currency defaulting to `"₹"`)
  - `CoalSavingSensor` (`{plant_id}_coal`, `TOTAL_INCREASING`, `kg`)
  - `CO2ReductionSensor` (`{plant_id}_co2`, `TOTAL_INCREASING`, `kg`)
  - `SO2ReductionSensor` (`{plant_id}_so2`, `TOTAL_INCREASING`, `kg`)
  - `LastUpdatedSensor` (`{plant_id}_last_updated`, `TIMESTAMP`, diagnostic, timezone-aware `datetime`)
- **Conditionally registered when returned on first refresh:**
  - `MonthlySolarProductionSensor` (`_energy_month`), `YearlySolarProductionSensor` (`_energy_year`), `LifetimeSolarProductionSensor` (`_energy_total`)
  - `PlantCapacitySensor` (`_capacity`, diagnostic), `TotalProfitSensor` (`_profit_total`), `TreesSavedSensor` (`_trees`)
  - `ActiveWarningsCountSensor` (`_active_warnings`, diagnostic, with `warnings` attribute)
  - `DeviceTelemetrySensor` (`{plant_id}_{device_key}_{metric_key}`) for each metric in `TELEMETRY_SENSOR_DESCRIPTIONS` actually present in the device payload

### Binary Sensors (`binary_sensor.py`) — conditionally registered

- `PlantOnlineBinarySensor` (`{plant_id}_online`, `CONNECTIVITY`)
- `CollectorOnlineBinarySensor` (`{plant_id}_collector_{pn}_online`, `CONNECTIVITY`, diagnostic)
- `DeviceWarningBinarySensor` (`{plant_id}_{device_key}_warning`, `PROBLEM`, with `count` and `warnings` attributes)

## Remaining Notes & Follow-ups

- **Live portal verification needed:** The optional plant/collector/device endpoints (`queryPlantInfo`, `queryPlantEnergyMonth/Year/Total`, `queryPlantsProfit`, `queryCollectors`, `queryPlantDeviceView`, `queryDeviceLastData`/`querySPDeviceLastData`, `queryDeviceWarning`, `queryAlarmNum`) were added based on ShineMonitor Open Platform documentation and community clients. Verify exact response shapes and `TELEMETRY_ALIASES` against a live account and adjust any portal-specific field names.
- **Plain HTTP:** ShineMonitor public API uses `http://api.shinemonitor.com/public/`.
- **Non-standard manifest key:** `manifest.json` retains `"homeassistant"` and `"logo"` keys from the original repo (strict `hassfest` validation flags unknown manifest keys if added in CI).
- **Dynamic entity registration after startup:** Devices/collectors discovered after the initial refresh are picked up on entry reload.
- **Git history note:** Tracked `__pycache__/` files were removed from `dev`/`main` (still present in initial commit `19830b0` unless history is rewritten). Both `dev` and `main` are synced at `v1.2.0`.

## Guidelines for Future Changes

- Preserve existing `unique_id` formats (`{plant_id}_{metric}`) and config entry keys (`username`, `password`, `company_key`, `plant_id`, `plant_name`, `token`, `secret`) unless writing a config entry migration (`VERSION > 1`).
- Keep the exact ShineMonitor endpoint spelling (`queryPlantsActiveOuputPowerCurrent`).
- Keep `total_energy` fed by `queryPlantEnergyDay` (or migrate carefully) so existing `TOTAL_INCREASING` sensor history does not spike into lifetime values.
- Keep `strings.json` and `translations/en.json` in sync when changing config/options flow text or error keys.
- Run `python3 -m py_compile custom_components/shine_monitor/*.py` and JSON validation after edits, and update this `GEMINI.md` whenever architecture or features change.
