# Shine Monitor

<img src="custom_components/shine_monitor/logo.png" alt="Shine Monitor Logo" width="200"/>

Shine Monitor integration for Home Assistant. This integration allows you to monitor your solar power production, energy totals, inverter telemetry, device health, and environmental impact using the Shine Monitor cloud API.

- **Latest Release:** `v1.2.0`
- **Minimum Home Assistant:** `2024.12.0`
- **Polling Interval:** 5 minutes (automatic token re-authentication every 24 hours; device discovery refreshed hourly)

## Features

### Core Plant Sensors (always created)
- **Current Solar Production** (`kW`)
- **Daily Solar Production** (`kWh`) — preserves `unique_id` suffix `_total_energy` for backward compatibility
- **Solar Profit** (uses API-reported currency when available, defaulting to `₹`)
- **Coal Saving** (`kg`)
- **CO2 Reduction** (`kg`)
- **SO2 Reduction** (`kg`)
- **Last Updated** (diagnostic timestamp of the last successful refresh)

### Additional Sensors & Binary Sensors (automatically created when supported by your portal/inverter)
- **Monthly / Yearly / Lifetime Solar Production** (`kWh`)
- **Total Solar Profit** & **Trees Saved**
- **Installed Capacity** (`kW`, diagnostic)
- **Plant Online** & **Datalogger/Collector Online** (`connectivity` binary sensors)
- **Active Warnings** count sensor & per-device **Warning** (`problem` binary sensor with warning details in attributes)
- **Dynamic Inverter Telemetry** (only for metrics actually reported by your device):
  - PV power, PV1/PV2 voltage, current, and power
  - Battery SoC, power, voltage, current, and daily charge/discharge energy
  - Grid power, voltage, frequency, and total import/export energy
  - Load power, output power, and inverter temperature

All entities are grouped under Plant, Datalogger, and Inverter devices in Home Assistant.

## Installation

### Manual Installation

1. Download the `shine_monitor` folder from this repository.
2. Copy the `shine_monitor` folder to your Home Assistant's `custom_components` directory.
3. Restart Home Assistant.

### HACS Installation

1. Ensure that [HACS](https://hacs.xyz/) is installed.
2. Go to HACS > Integrations.
3. Click on the three dots in the top right corner and select "Custom repositories".
4. Add the repository URL: `https://github.com/pranjaljain0/shine_monitor` and select the category as "Integration".
5. Click "Add".
6. Find and install the "Shine Monitor" integration.
7. Restart Home Assistant.

## Configuration

1. Go to **Settings > Devices & Services**.
2. Click **Add Integration** and search for **Shine Monitor**.
3. Enter your credentials and select your plant.

To update credentials later, open the integration's **Configure** (options) dialog.

## Required Fields

- `username`: Your Shine Monitor username.
- `password`: Your Shine Monitor password.
- `company_key`: Your company key (often shown as `company-key` or company ID in the login request).

### How to Get the Company Key

1. Open your web browser and go to your Shine Monitor login page.
2. Open the developer tools (usually by pressing `F12` or `Ctrl+Shift+I`).
3. Go to the "Network" tab.
4. Log in to your Shine Monitor account.
5. Look for the authentication request sent to `*.shinemonitor.com`.
6. The `company-key` parameter is included in the authentication request.

## Updating & Compatibility (v1.2.0)

- **Backward compatible history:** `Daily Solar Production` keeps the existing `_total_energy` `unique_id` suffix (it is backed by `queryPlantEnergyDay`). True cumulative generation is added separately as **Lifetime Solar Production** (`_energy_total`).
- **Dynamic entities:** Optional plant, datalogger, warning, and inverter telemetry entities are registered only when your portal/device returns data on startup. Newly added devices or collectors are picked up on integration reload.
- **Options flow:** Updating credentials in **Configure** now re-authenticates, persists the refreshed token, and reloads the integration automatically.
- **Minimum HA version:** Requires Home Assistant **2024.12.0** or newer.
- **Notable fixes in v1.2.0:** Registered and fixed **Last Updated** timestamp sensor, migrated sensors to `native_value`, switched `Solar Profit` to state class `TOTAL` with API-reported currency, reused Home Assistant's shared `aiohttp` session with 30s timeouts, bounded `ERR_NO_AUTH` retries, and added translations and duplicate-plant protection.

## Troubleshooting

Because white-label Shine Monitor portals expose different optional endpoints and telemetry field names, unsupported optional actions are skipped automatically after detection so core sensors continue updating normally.

To inspect which endpoints or fields your portal returns, enable debug logging in `configuration.yaml`:

```yaml
logger:
  default: info
  logs:
    custom_components.shine_monitor: debug
```

## Screenshots

<img src="screenshots/1.png" alt="Screenshot 1" width="400"/>
<img src="screenshots/2.png" alt="Screenshot 2" width="400"/>
<img src="screenshots/3.png" alt="Screenshot 3" width="400"/>
<img src="screenshots/4.png" alt="Screenshot 4" width="400"/>

## Support

For any issues or feature requests, please open an issue on the [GitHub repository](https://github.com/pranjaljain0/shine_monitor/issues).

## License

This project is licensed under the MIT License.
