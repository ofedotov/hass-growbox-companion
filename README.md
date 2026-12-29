# hass-growbox-companion

HACS-ready Home Assistant custom integration pairing with the domain-agnostic ESPHome [`growbox_controller`](https://github.com/ofedotov/esphome-growbox-controller) component. Provides plant and phenophase selection, setpoint synchronization, derived physiology metrics (VPD, dew point, PPFD, DLI, GDD, PTR, root-air delta T), optimal min/max envelope sensors, and a built-in-card Lovelace dashboard generator.

## Features

- **Zero-probe-knowledge ESPHome device binding:** Bind one companion entry per growbox strictly to an ESPHome `growbox_controller` device (`device_id`). Sensor pooling and hardware filtering run exclusively inside `esphome-growbox-controller`; Companion never references individual BLE/wired probes and dynamically reads all resolved telemetry (`soil_moisture`, `soil_conductivity`, `illuminance`, `soil_temperature`, `air_temperature`, `air_humidity`, `air_vpd`, `is_day`), `number.*` setpoints, lockouts, and auto-mode switches directly from the ESPHome controller device.
- **Built-in plant catalog (5 species, bilingual EN/RU labels):**
  1. `paulownia` — Paulownia / Павловния (*Paulownia tomentosa*)
  2. `gleditsia_triacanthos` — Honey Locust / Гледичия трёхколючковая (*Gleditsia triacanthos*)
  3. `pinus_sylvestris` — Scots Pine / Сосна обычная (*Pinus sylvestris*)
  4. `corylus_colurna` — Turkish Hazel / Лещина медвежья (*Corylus colurna*)
  5. `thuja_cuttings` — Thuja Cuttings / Черенкование туи (*Thuja occidentalis*)
- **Custom catalog layers:** Built-in `data/plants.json` -> optional custom JSON directory (`*.json`) -> UI Options Flow / service overrides persisted in Home Assistant `Store`.
- **Safe setpoint synchronization:** Pushes setpoints to ESPHome `number.*` entities on plant/phase change, Advance Phase, or Apply Phase Setpoints. Does not overwrite manual ESPHome edits between switches; reports drift via `binary_sensor.*_setpoints_synced`.
- **Optimal bands, ESPHome telemetry mirrors & derived physiology:** Exposes 12 optimal envelope sensors (`optimal_*_min`, `optimal_*_max`, `optimal_*_target`), 3 ESPHome controller mirror entities (`soil_moisture`, `soil_ec`, `illuminance` with `source_entity` attribute), 10 derived physiology sensors (`air_vpd`, `dew_point`, `ppfd`, `projected_dli`, `root_air_delta_t`, `daily_gdd`, `cumulative_gdd`, `daily_dli`, `cumulative_dli`, `ptr`), and 3 status/progress sensors (`climate_status`, `phase_progress`, `phase_eta_days`).
- **Built-in cards & bundled 2.5D schematic card:** Dashboard generator emits Lovelace YAML using `sections`, `heading`, `conditional`, `tile`, `markdown`, and `history-graph` (plus optional `include_schematic: true` for the bundled `custom:growbox-schematic-card` interactive 21:9 cutaway schematic with phase-driven dome lid and 4-state telemetry overlays).
- **Localizations:** `strings.json`, `translations/en.json`, `translations/ru.json`, `translations/uk.json`.

## Installation

### Via HACS
1. Add `https://github.com/ofedotov/hass-growbox-companion` as a custom repository in HACS (category: Integration).
2. Install **GrowBox Companion** and restart Home Assistant.
3. Go to **Settings -> Devices & Services -> Add Integration -> GrowBox Companion**.

### Manual
Copy `custom_components/growbox_companion` into `<config>/custom_components/growbox_companion` and restart Home Assistant.

## Services

- `growbox_companion.apply_phase_setpoints` — push active phase setpoints to mapped ESPHome `number.*` entities.
- `growbox_companion.advance_phase` — move to next phase and push setpoints.
- `growbox_companion.reset_cycle` — clear GDD/DLI accumulators, update sow date, return to first phase.
- `growbox_companion.set_sow_date` — update sow/start date without resetting GDD/DLI.
- `growbox_companion.set_cycle_state` — set or migrate sow date, phase start date, and accumulated GDD/DLI counters for an in-progress batch.
- `growbox_companion.upsert_plant` — create or override a plant profile in storage.
- `growbox_companion.delete_plant` — delete a custom plant or revert a built-in override.
- `growbox_companion.reload_catalog` — reload built-in, directory JSON, and stored overrides.
- `growbox_companion.generate_dashboard` — returns Lovelace YAML (`SupportsResponse.ONLY`).

## Example Dashboard

See [dashboards/growbox_companion_dashboard.yaml](dashboards/growbox_companion_dashboard.yaml), generated via `dashboard.generate_dashboard_yaml()`.

## Host Tests

```bash
python3 -m unittest discover -s tests -p "test_*.py" -v
```
