# Home Assistant (HAOS on the Pi 4)

Replaces Homebridge on the same Pi 4. Migration plan: `docs/home-assistant/migration-plan.html`.

| What | Value |
|---|---|
| Host | Raspberry Pi 4 (4 GB), `192.168.1.155` (DHCP reservation on VLAN 1, wired `end0`) |
| Boot medium | GoodRAM 256 GB SATA SSD in a JMicron JMS578 USB enclosure, blue USB 3 port |
| OS / Core | HAOS 18.5 / HA 2026.11.3 at install (2026-12-01) |
| Web UI | `http://192.168.1.155` (**port 80**, the default in this version, not 8123) and `https://ha.mati-lab.online` via Caddy (LAN/VPN only, no Authelia, no Cloudflared route) |
| SSH | `ssh root@192.168.1.155` (Terminal & SSH app, port 22, key-only) |
| Rollback | Labelled Homebridge SD card (plan R1) |

## Gotchas

- **`http:` in `configuration.yaml` is deprecated** (ignored, removal in 2027.2). Port, reverse proxy and
  IP banning live in Settings → System → Network → HTTP server. Reverse proxy must have
  X-Forwarded-For on and `192.168.1.252` (Caddy) as trusted proxy, or HA answers 400 through Caddy.
- Add-ons are called **Apps** in the UI.
- **HACS does not exist on HA ≥ 2026.11.** Use the built-in Settings → Marketplace (custom repos via
  "Add from link"; GitHub device sign-in only needed for custom repos). The HACS installer refuses to run.
- The SSD enclosure dropped off USB every ~6 s when it sat behind a hub on the dev PC (power). On the Pi
  it is on a direct port with the official PSU; if HA ever goes read-only or vanishes, check
  `ha host logs | grep -i usb` for disconnects first.
- After the OS swap the SSH host key for `.155` changed. Remove the old one with
  `ssh-keygen -R 192.168.1.155`.

## Backups

- NAS dataset `bulk/backups/homeassistant`, NFS share id 3, hosts `192.168.1.155` only, maproot root.
- HA mount `nas_backups` (usage backup, NFS, default backup location):
  `ha mounts add nas_backups --usage backup --type nfs --server 192.168.1.65 --path /mnt/bulk/backups/homeassistant`
- Automatic daily encrypted backups, keep 14, configured in Settings → System → Backups.
  The encryption key is in Vaultwarden (`homelab/home-assistant/backup-encryption-key`); without it no
  backup can be restored.
- The `bulk/backups` snapshot tasks are non-recursive, so this child dataset has no ZFS snapshots. HA's own
  14-backup retention is the history.

## Integrations (Phase 5, 2026-12-01)

| Device / service | Integration | Notes |
|---|---|---|
| MQTT broker | Mosquitto app (`core_mosquitto`), watchdog on | Was installed but **stopped** after first boot; started and set to watchdog. Clients use the supervisor MQTT service (no app-level logins) |
| Govee ×3 lights | govee2mqtt app (`b9845f46_govee2mqtt`, repo `wez/govee2mqtt`) | **API key only.** Govee account login fails with status 454 (govee2mqtt issue #76), and with email/password set the app refuses to start, so they are left out |
| Hue | core `hue` | Bridge `192.168.30.221`, Zigbee channel **25** |
| Apple TV (Living Room) | core `apple_tv` | |
| Daikin ×3 | Marketplace `jwillemsen/daikin_onecta` | Application credentials **reused from the Homebridge Daikin developer app**; its redirect URI now points at `https://my.home-assistant.io/redirect/oauth`, so Homebridge rollback would need it changed back |
| Klarta Humea | `make-all/tuya-local` (added by link; GitHub connected to Marketplace) | Bedroom |
| Dreame X40 Ultra | Marketplace `Tasshack/dreame-vacuum` | |
| Dyson HP04 | Marketplace `libdyson-wg/ha-dyson` (domain `dyson_local`) | `192.168.30.104` |

## Zigbee2MQTT

- App `45df7312_zigbee2mqtt` (repo `zigbee2mqtt/hassio-zigbee2mqtt`), watchdog on, sidebar panel.
- **`data_path: /share/zigbee2mqtt`**, not the app's private config dir, so it is reachable over SSH and
  goes into backups (`share` is in the backup `include_folders`; without it the network key and device
  DB would be missing from every backup).
- Dongle: `/dev/serial/by-id/usb-Itead_Sonoff_Zigbee_3.0_USB_Dongle_Plus_V2_…-if00-port0`, `adapter: ember`
  (EmberZNet 7.4.4), 115200, no RTS/CTS.
- **Channel 15**: Wi-Fi uses 1/6/11 (covering Zigbee 11–14, 16–19, 21–24), Hue is on 25.
- Network key / PAN IDs generated on first start; `coordinator_backup.json` sits next to the config.
- ZHA had grabbed the dongle from discovery (no devices). Its entry was deleted and `zigbee.db` renamed to
  `zigbee.db.zha-removed-2026-12-01`.

## HomeKit Bridge (Phase 6, 2026-12-01)

- One bridge, **"HASS Bridge"** (port 21064, bridge mode, include list). Setup code in Vaultwarden
  `homelab/home-assistant/homekit-bridge-setup-code`. Works on Wi-Fi and mobile data (Apple TV hub).
- Included: Govee `light.rgbic_tv_backlight`, `light.rgbic_gaming_light_bars`, `light.rgbic_tv_light_bars`;
  Daikin `climate.salon`, `climate.sypialnia`, `climate.gabinet` (heater_cooler); Klarta
  `humidifier.bedroom_klarta_humea`; Dyson `fan.bedroom_dyson`, `climate.bedroom_dyson` ("Dyson Heater",
  heater_cooler), `sensor.bedroom_dyson_pm_2_5` / `_temperature` / `_humidity`.
- **Not on the bridge:** Hue (paired to Apple Home natively, re-added 2026-12-01 after its Apple pairing was
  removed by mistake; Hue's own rooms/scenes live on the bridge and were unaffected), LG TV and JBL
  (native AirPlay), Dreame (optional).
- **Naming trick:** HomeKit takes the HA friendly name, which for `has_entity_name` entities is
  "device + entity". Setting the entity registry `name` to `""` leaves just the device name
  (e.g. Daikin "Salon" instead of "Salon Room Temperature"); Siri depends on these matching the old
  Apple Home names.
- Homebridge bridges (main, Govee, Daikin, WoL, Dreame) removed from Apple Home 2026-12-01. Aqara hub #1
  stays until Phase 7 is done.

## Areas

English, matching Apple Home rooms: Living Room, Kitchen, Bedroom, Hallway, Bathroom, Toilet, Corridor,
Matt's Office. The Hue integration had created Polish duplicates (Salon, Sypialnia, Przedpokój, Korytarz,
Łazienka); they were merged/renamed on 2026-12-01 (area ids `korytarz`, `lazienka`, `study` keep their old ids).

## Known issues

- **Daikin Salon offline** since at least 2026-12-01: the Onecta cloud reports `cloud_connection: false` for
  that unit (it was "No Response" under Homebridge too). Unit/Wi-Fi adapter side, not HA.

## Claude Code access

`home-assistant` MCP server (HTTP, `https://ha.mati-lab.online/api/mcp`, long-lived token header). Only
entities exposed under Settings → Voice assistants → Expose are visible. The claude.ai web connector would
need a public, path-limited Cloudflare Tunnel route; deferred.
