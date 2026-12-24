# Comelit SimpleHome/Vedo (Fork with UI Config Flow & Enhanced Thermostats)

Fork of [`gicamm/homeassistant-comelit`](https://github.com/gicamm/homeassistant-comelit) (v1.1.8) maintained by [@YassirJabane](https://github.com/YassirJabane), adding a full **UI Config Flow**, **Options Flow**, **Device Registry**, **automatic YAML migration**, and enhanced thermostat, dehumidifier, and ViP intercom support.

> **Upstream attribution & licensing**
> - Core integration (`custom_components/comelit/`): based on [`gicamm/homeassistant-comelit`](https://github.com/gicamm/homeassistant-comelit) — **Apache License 2.0** (see [`LICENSE`](LICENSE)).
> - Optional native ViP audio bridge (`custom_components/comelit/vip_audio/`): protocol implementation from [`ttmx/comelit-vip`](https://github.com/ttmx/comelit-vip) — **GPL-3.0-or-later** (see [`custom_components/comelit/vip_audio/vendor/LICENSE`](custom_components/comelit/vip_audio/vendor/LICENSE)).

---

## What's Added in This Fork

- **UI Config Flow & Options Flow (`config_flow.py`)**
  - Guided setup from **Settings → Devices & Services → Add Integration → Comelit SimpleHome/Vedo** with TCP connectivity checks, `reconfigure` support, and Italian/English translations (`translations/it.json`, `translations/en.json`).
  - **Automatic YAML migration** (`SOURCE_IMPORT`): existing `comelit:` blocks in `configuration.yaml` are imported automatically while preserving **100% of existing `unique_id`s, entity IDs, custom names, areas, and history**.
  - **Options panel** to tweak `scan_interval` and toggle optional platforms (`enable_doorbell`, `enable_dehumidifier`, `enable_climate_select`).
  - **Device Registry** grouping for Hub and Vedo entities.
- **Anti-blackout Async MQTT (`hub.py`)**
  - Uses `connect_async()` with exponential backoff (`reconnect_delay_set(1, 30)`) so Home Assistant never aborts integration setup if the Hub is temporarily unreachable at boot.
  - Proper `round(temperature * 10)` setpoint encoding and `sub_type == 20` thermostat/humidity support.
- **Enhanced Thermostats (`climate.py` + `hub.py`)**
  - Confirmed setpoint workflow (`SETPOINT_CONFIRM_TIMEOUT`, `_command_lock`, `_wait_for_state`, `reported_target_temperature`, `setpoint_pending`, `setpoint_error`).
  - Per-thermostat MQTT live subscriptions and authoritative live snapshot merging.
  - Native `TURN_ON` / `TURN_OFF` features and **`Auto` / `Manuale` presets** (`ClimateEntityFeature.PRESET_MODE`).
  - Bitwise demand check (`status & 1`), `native_*` properties, `comelit_season` (`winter`/`summer`), and `comelit_auto_man` / `comelit_control_mode` attributes.
- **Independent Dehumidifiers (`humidifier.py`)**
  - Dedicated `dehumidifier` entities (`auto_man_umi`, `soglia_attiva_umi`, bitwise `status & 4` drying detection) independent from heating/cooling.
- **Native ViP Doorbell Events (`event.py`)**
  - `event.comelit_campanello` (`VIP#APARTMENT`) with reconnect false-ring protection and `_pending_requests` response filtering.
- **Optional Native ViP Intercom Audio (`vip_audio/`, GPL-3.0-or-later)**
  - Admin-only authenticated WebSocket bridge (`comelit/vip_audio/start`, `comelit/vip_audio/control`) using G.711 A-law over TCP `:64100` (opens no connection unless started).

---

## Installation

### Via Home Assistant Marketplace / HACS (Custom Repository)
1. Open **Settings → Marketplace** (or **HACS** on HA ≤ 2026.10).
2. Add custom repository: `https://github.com/YassirJabane/homeassistant-comelit` (category: **Integration**).
3. Install **Comelit SimpleHome/Vedo (Fork)** and restart Home Assistant.
4. Go to **Settings → Devices & Services → Add Integration → Comelit SimpleHome/Vedo** (or, if you already have a `comelit:` block in `configuration.yaml`, it will be imported automatically on first restart — verify your devices, then remove the old YAML block).

---

## Syncing & Contributing Upstream
This fork keeps each feature in separate commits on top of `upstream/master` (`v1.1.8`). Note that `vip_audio/` is **GPL-3.0-or-later** and should remain separate from PRs targeting upstream Apache 2.0 code.
