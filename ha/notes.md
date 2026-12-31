# Home Assistant (HAOS on the Pi 4)

Replaces Homebridge on the same Pi 4. Migration plan: `ha/migration-plan.html`.

| What | Value |
|---|---|
| Host | Raspberry Pi 4 (4 GB), `192.168.1.155` (DHCP reservation on VLAN 1, wired `end0`) |
| Boot medium | GoodRAM 256 GB SATA SSD in a JMicron JMS578 USB enclosure, blue USB 3 port |
| OS / Core | HAOS 18.5 / HA 2026.11.3 at install (2026-12-01) |
| Web UI | `http://192.168.1.155` (**port 80**, the default in this version, not 8123) and `https://ha.mati-lab.online` via Caddy (LAN/VPN only, no Authelia, no Cloudflared route) |
| SSH | `ssh root@192.168.1.155` (Terminal & SSH app, port 22, key-only) |
| Rollback | Labelled Homebridge SD card (plan R1) |

## This directory

`ha/` is the Home Assistant "device" folder of the homelab repo (next to `compute/`, `nas/`, `network/`,
`dev_pc/`), replacing the separate `homeassistant-config` repo the plan originally proposed (D6).

| Path | What |
|---|---|
| `notes.md` | this runbook |
| `migration-plan.html` | Homebridge → HA migration plan + progress log |
| `config/` | `configuration.yaml`, `automations.yaml`, `scenes.yaml`, `scripts.yaml` pulled from `/config` (no `secrets.yaml`) |
| `zigbee2mqtt/configuration.redacted.yaml` | Z2M config with network key / PAN ids / MQTT password redacted |
| `Makefile` | `make pull` refreshes the two above from the Pi |

**HA is the source of truth.** Automations are edited in the HA UI or via the config API, then `make pull`
+ commit. Nothing pushes config back. UI helpers (e.g. `input_number.office_button_step`), devices,
areas, integrations and the HomeKit bridge live in HA's `.storage/` and are only in HA backups.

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
| Govee ×3 lights | govee2mqtt app (`b9845f46_govee2mqtt`, repo `wez/govee2mqtt`) | **API key + LAN API** (`scan: 192.168.30.76,192.168.30.145,192.168.30.244`). Office bars (H6047 .244, H6056 .145) are controlled locally (instant); TV Backlight (H605C, no LAN API) stays on the cloud Platform API. Account login fails with status 454 (Govee 2FA, govee2mqtt issue #682), so no AWS-IoT push — see "Govee latency" below |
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
- `advanced.transmit_power: 20` (see Pairing lessons below).
- Network key / PAN IDs generated on first start; `coordinator_backup.json` sits next to the config.
- ZHA had grabbed the dongle from discovery (no devices). Its entry was deleted and `zigbee.db` renamed to
  `zigbee.db.zha-removed-2026-12-01`.

### Devices (Phase 7, 2026-12-01) — Aqara hub #1 now empty and unplugged

| Z2M name | HA name | Model | Area | IEEE |
|---|---|---|---|---|
| bathroom_sensor | Bathroom Sensor | T1 temp/humidity (WSDCGQ12LM) | Bathroom | 0x54ef44100173c8ce |
| bedroom_sensor | Bedroom Sensor | T1 temp/humidity | Bedroom | 0x54ef441001739d5c |
| living_room_sensor | Living Room Sensor | T1 temp/humidity | Living Room | 0x54ef441001739f99 |
| bathroom_thermostat | Bathroom Thermostat | W600 (WT-A03E) | Bathroom | 0x54ef441001860381 |
| bedroom_thermostat | Bedroom Thermostat | W600 | Bedroom | 0x54ef44100185ffdd |
| living_room_thermostat_right | Living Room Thermostat R | W600 | Living Room | 0x54ef44100182553c |
| living_room_thermostat_left | Living Room Thermostat L | W600 | Living Room | 0x54ef44100185ed4c |
| bedroom_blind_right | Bedroom Blind R | Roller Shade Driver E1 (ZNJLBL01LM) | Bedroom | 0x54ef441000c9b10d |
| bedroom_blind_left | Bedroom Blind L | Roller Shade Driver E1 | Bedroom | 0x54ef441000c9bd8f |
| living_room_blind_center | Living Room Blind Center | Roller Shade Driver E1 | Living Room | 0x54ef441000cd56fb |
| living_room_blind_right | Living Room Blind R | Roller Shade Driver E1 | Living Room | 0x54ef441000cf9a3b |
| living_room_router | Living Room Router | Sonoff Dongle Plus V2 (ZBDongle-E) with router firmware | Living Room | 0x6ce4a4fffeb1b00c |

All but `living_room_router` are battery end devices (see the mesh plan below for the router). HA cover groups `cover.bedroom_blinds`
and `cover.living_room_blinds` exist in HA only (Apple Home groups are made in the Home app). Every
device above except the groups is on the HASS Bridge (sensors: temperature + humidity only).
Thermostat setpoints restored from Apple Home: bathroom 22.5, bedroom 21, living room 23.5/23.5 (heat).
Blinds 0/50/100 % tested OK except Living Room Blind R (rope broken, untested).

### Pairing lessons

- **`advanced.transmit_power: 20`** (dBm). Ember formed the network at 5 dBm: devices were heard
  (LQI ~150) but every command to the bathroom W600 timed out, and other W600s never joined.
  Raising it fixed both. Config backup before the change: `configuration.yaml.bak-txpower`.
- **Aqara devices: delete them in the Aqara Home app while the hub is ONLINE.** The hub sends a leave,
  the device drops into Zigbee search mode and joins the open Z2M network (keep `permit_join` on,
  unplug the hub right after so it can't re-grab it). Most likely why the bathroom W600 (not reset) joined first time.
- **W600 10-second centre-button reset puts it in Bluetooth setup mode** (whole display flashing) and
  it then only joins whatever hub the Aqara app hands it, so it never tries Z2M on its own. The
  Z2M docs path ("choose Zigbee in the app, it flashes firmware, then joins any network") only applies
  when the app actually reflashes, i.e. not for units already on Zigbee firmware. The three W600s
  that were reset joined only after the dongle moved to a central spot in the flat.
- **W600s are sleepy:** commands time out unless the unit is awake. Tap the button, then retry
  `bridge/request/device/configure` and the setpoint.
- **Watch for new devices in the HA device registry, not the Z2M log** — this Z2M version does not
  log an "interview successful" line the old watcher grepped for.
- Battery/charging values on E1 and T1 can take up to 24 h to appear.

### LQI baseline — dongle central in the flat, Pi still out of the closet (2026-12-01 ~13:40)

Zigbee LQI varies ±20 between messages; "avg" = mean over the last hour of reports where available,
otherwise the last single reading. Re-measure after the Pi (and/or dongle) moves back to the corridor
closet and compare; below ~80 expect missed commands on the W600s.

| Device | LQI (avg / min–max, n) |
|---|---|
| bathroom_sensor | 152 (single reading) |
| bedroom_sensor | 168 (single) |
| living_room_sensor | 240 (single) |
| bathroom_thermostat | 156 (single) |
| bedroom_thermostat | 168 / 168–172, n=5 |
| living_room_thermostat_right | 141 / 136–144, n=3 |
| living_room_thermostat_left | 160 (single) |
| bedroom_blind_right | 182 / 176–188, n=21 |
| bedroom_blind_left | 165 / 136–180, n=21 |
| living_room_blind_center | 240 / 240–244, n=20 |
| living_room_blind_right | 204 / 204–208, n=6 |

Re-measure: `ssh root@192.168.1.155 'jq -r "to_entries[]|[.key,.value.linkquality]|@tsv" /share/zigbee2mqtt/state.json'`
(last reading per IEEE; repeat a few times or average from the Z2M log).

### Zigbee mesh plan (2026-12-01) — routers before the Pi lives in the closet

**Why:** with the Pi back in the corridor closet and the dongle plugged straight into it, every
command to all four W600s timed out (12/12 over 3 min, 13:56–13:59) and blinds dropped to LQI
132–176. Sensors only transmit, so they may keep working, but heating control is lost. All 11
devices are battery end devices and the coordinator is the only router, so nothing relays.

**Target layout:**

| Where | What | Role |
|---|---|---|
| Corridor closet | Sonoff Dongle Plus V2 (EFR32MG21) on the Pi, on a **0.5–1 m USB 2 extension** away from the SSD/USB 3 ports | Coordinator (unchanged, `transmit_power: 20`) |
| Study (centre of the flat) | 2nd Sonoff dongle (ordered 2026-12-01), **flashed with router firmware** (EFR32 → router build, not NCP/coordinator; Dongle-P/CC2652 would need a different image), on any USB power supply | Router |
| Living room | Aqara Smart Plug EU **SP-EUC01** | Router + plug |
| Bedroom | Aqara Smart Plug EU **SP-EUC01** | Router + plug |

- Aqara routers on purpose: Aqara end devices are known to drop off some third-party routers.
  T1/W600/E1 are Zigbee 3.0 and should be fine on the Sonoff router too.
- **Hue bulbs don't help:** they are on the Hue bridge's own Zigbee network (channel 25), not this mesh.
- **Order:** join the study router first, then the plugs (nearest to farthest). SP-EUC01 pairing:
  `permit_join`, plug in, hold the button ~5 s until the LED blinks blue.
- End devices only re-parent when they lose their parent or rejoin. The W600s can't reach the
  coordinator from the closet, so they should move by themselves; tap each to wake it, re-pair any
  that don't.
- **Done when:** the setpoint re-send test passes for all four W600s with the Pi in the closet, the Z2M
  network map shows the end devices under the routers, and LQI is compared to the baseline above.

**Status 2026-12-02: the router is in and the W600s work from the closet.**

- **Router:** the second Sonoff Dongle Plus V2 (ZBDongle-E, EFR32MG21, IEEE `0x6ce4a4fffeb1b00c`), flashed
  on the dev PC from coordinator EZSP 7.4.4.0 to **Nerivec `sonoff_zbdonglee_zigbee_router_8.2.2.0_115200_sw_flow.gbl`**
  (release `v2025.6.2-update1`, the latest stable with a ZBDongle-E router build; darkxst builds only NCP/RCP):
  `uvx universal-silabs-flasher flash --device /dev/ttyUSB0 --firmware <gbl> --bootloader-reset rts_dtr`.
  The first run left it in the Gecko bootloader; a second run with `--probe-methods bootloader:115200`
  wrote the image, and sending `2` (run) at 115200 on the serial port started it. The dev PC user is not
  in `dialout`: `sudo chmod a+rw /dev/ttyUSB0` for the session.
- Joined on the first `permit_join`, no button press; Z2M model "Silabs series 2 router".
- **Location: living room, permanently** (on a USB charger), not the study. From the study it did not
  reach the living-room and bedroom W600s. Z2M name `living_room_router`, HA area Living Room.
- **Lesson: an orphaned W600 stays silent until a router is in range AND it is woken.** The living room
  L/R and bedroom W600s had been silent since 2026-12-01 13:28 / 22:56 / 13:41. Commands failed within
  2–3 s (no route), a tap on its own did nothing, and it took the router in the living room plus a tap
  for all three to rejoin within seconds.
- **Results with the Pi in the closet:** a read (`local_temperature`) and a setpoint re-send
  (`occupied_heating_setpoint`, same value) succeeded on all four W600s. LQI: living room L 160,
  R 152, bedroom 152, bathroom 156. The living-room blinds route via the router (route records
  show relay 36467 = the router, last-hop LQI 144–160).
- The two Aqara SP-EUC01 plugs (living room, bedroom) are still planned, as extra routers and redundancy.
- Living Room Blind R has a broken cable and does not respond (hardware, not the mesh).
- **Z2M log gotcha:** `ha apps logs` returns only the last 100 lines. With debug logging that is about
  1 minute, so check `/share/zigbee2mqtt/log/<run>/log.log` instead.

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

## Audit 2026-12-01 (thermostats excluded)

- **People:** `person.mateusz_goral` (iphone_mateusz) and `person.kinga_grabowska` (iphone_kinga). Presence
  automations use `zone.home` (count of people home), so they cover both. Companion app location must be
  "Always" + precise on both phones.
- **Removed:** Matter Server app (234 MB RAM), Git pull app, Matter/Thread/Radio Browser/Shopping list
  integrations. Apps now: File editor, Terminal & SSH, Mosquitto, govee2mqtt, Zigbee2MQTT.
- **Zigbee2MQTT:** `availability` on (active 10 min / passive 1500 min = 25 h) and `advanced.last_seen:
  ISO_8601`, so a silent device turns *unavailable* instead of showing its last LQI forever.
- **Energy dashboard:** Daikin yearly heating/cooling consumption per unit (6 series). No grid meter.
- **Dashboard** (`/dashboard-info`, system-wide default panel; replaced the first `/home-dashboard`
  and the empty `/lovelace`). Information-first: Apple Home does the toggling, this shows state,
  history and analytics. Views: Home (people, weather, waste TrashCard + week calendar + per-type
  next pickup, rooms, batteries, Dreame map, Scheduler), Climate, Air (incl. Klarta/Dyson state),
  Energy (Daikin + Powercalc), System (Z2M LQI, HA/Pi health, updates, automations last run).
  Snapshot in `dashboards/dashboard-info.json`: edit in the UI, then `make pull-dashboard`
  (`make push-dashboard` restores it). `dashboards/generator.py` is the v1 generator, kept for the
  card patterns only. TrashCard needs explicit Polish `pattern`s; the English defaults match nothing.
  **Layout 2026-12-02:** Home has one section per room side by side (Living Room, Bedroom, Bathroom,
  Matt's Office), with temperature, humidity, the Better Thermostat zone, the AC, the blinds and the
  room's devices. Climate has a "Heating" column (mode, return-at, proximity, window and boost flags, away
  targets), then one column per room: the schedule helpers and charts of room vs target vs radiator,
  valve, and humidity. The scheduler-card section was dropped because heating uses its own engine
  (`heating-design.md`). System cards are `grid_options.columns: full`. A card in a span-2 section
  otherwise only fills half of it.
- **Klarta regulates on the bedroom T1** (`klarta_humidity_hold`, 2026-12-02). From 20:00 to 09:00 with
  someone home it turns on below `input_number.bedroom_humidity_target` − 3 (default 45 %) and off
  above target + 2. The Klarta's own target stays at 75 (max), because its sensor sits next to the unit
  and reads about 26 %. The 20:00 turbo and 21:00 night-mode automations only turn it on when the room
  is below target − 3. Keep the target ≤ 50 % in frost to avoid condensation on the windows.
- **Areas fixed:** Govee bars → Matt's Office; TV backlight, LG TV, JBL → Living Room.
- **Consumables at audit time:** Dyson HEPA + carbon 25 % (order), Klarta filter reads 0 (unclear if
  supported). **Klarta water level** (tuya-local DP 101, unmapped): `1` = water present, `0` = empty
  (seen 2026-12-01 on refilling). Turbo spray 4 falls back to 2 on an empty tank, so the 20:00
  automation re-sends 4 after 15 s, but only with water present, Dreame filter 51 % / side brush 63 %, hallway Hue motion sensor battery **5 %**.
- **New automations:** movie mode (TV on after dark → Lampa + kitchen to 20 %, restore on TV off),
  02:00 safety off (Govee bars/backlight + Gabinet and Salon AC), daily 18:00 maintenance digest
  (batteries < 25 % or offline, Dyson filters ≤ 10 %, Dreame brushes/filter ≤ 10 %, sensors ≤ 5 %).
- Ideas parked in `docs/followups.md` HA.9–HA.12.

## Govee latency (2026-12-01)

- **Commands** (HA, Apple Home, office Hue button, automations): LAN API, practically instant.
- **The bars' own physical button:** seen only at govee2mqtt's next LAN status poll, **hard-coded
  every 30 s** (`periodic_state_poll` → `sleep(30s)` in `src/commands/serve.rs`, no option), so
  0–30 s delay. Unsolicited devStatus replies to UDP 4002 are discarded unless a query is in flight, so
  HA can't poll faster from outside. HA's core `govee_light_local` also polls every 30 s, has no
  manual-IP option (multicast-only discovery, doesn't cross VLANs) and would fight over UDP 4002.
- Homebridge felt ~1 s because it used the account login → Govee's AWS-IoT push. That needs Govee 2FA,
  unsupported upstream (issue #682, open PRs #652/#656/#689). The community fork
  `fleshinachair/govee2mqtt-revived` supports it but was **rejected** (pre-release, mostly AI-maintained,
  182 commits / 91 files off upstream, unreviewable diff, would hold the Govee account) — followup HA.13.
- **Use the office Hue button** (instant) rather than the bars' own button.

## Marketplace add-ons (2026-12-01)

| Item | Kind | Status |
|---|---|---|
| Spook (`frenck/spook`) | integration | configured; flags references to missing entities/blueprints. First run: no automation issues; 3 unused default blueprints deleted |
| Waste Collection Schedule (`mampfes/hacs_waste_collection_schedule`) | integration | configured (warszawa19115, by the user). `calendar.global_waste_collection_schedule_warsaw` drives the 19:00 evening-before reminder to both phones (calendar trigger, offset −5 h on the 00:00 all-day events); per-type sensors on the Home dashboard |
| Better Thermostat | integration | **live 2026-12-02**: `climate.{living_room,bedroom,bathroom}_heating` regulate the W600s on the room T1 (target-temp-based). The W600 external input is unreliable on FW 2848. See `heating-design.md` section 2. |
| Frigate (`blakeblackshear/frigate-hass-integration`) | integration | **configured 2026-12-01** → `http://192.168.1.65:30193`, Frigate user `homeassistant`. Camera `camera.g5_flex` + switches/sensors; automations `frigate_*` (away alerts, privacy mode, camera offline, Kuma heartbeat). See `nas/frigate/notes.md` |
| mini-graph-card, battery-state-card, Bubble Card, gauge-card-pro | dashboard cards | mini-graph (24 h temp/humidity per room) and battery-state-card are on the Home dashboard |
| pyscript | integration | **removed** (unused; deprecated-constant warning) |

**Second batch (2026-12-01):** Scheduler (+ card, for editable heating/Klarta/Dyson schedules), Thermal
Comfort (Living Room / Bedroom / Bathroom: dew point, absolute humidity, frost/mould risk), Meteo IMGW-PIB
(station Warszawa 12375), Burze.dzis.net (user's free API key), ZTM Warsaw (one config entry per line —
"Add service" = new line reusing the token; lines 18 and 20 at Śliwice 03, pole 1010/03), Powercalc
(global config done by the user in the UI; its API flow rejected scripted submission), cards: Xiaomi
Vacuum Map (Dreame `camera.x40_ultra_map`), TrashCard, Advanced Camera Card (for Frigate later).
Adaptive Lighting installed then **removed** (would fight Hue scenes).

**Assist / Ollama:** core `ollama` integration → `http://192.168.1.48:11434`, conversation agent
`conversation.ollama_qwen3_5_9b` (qwen3.5:9b, Assist API "Device control", num_ctx 8192, keep_alive -1,
think off). Default pipeline uses it with **prefer local intents** (HA handles plain commands itself; the
LLM only gets the rest). Same model LiteLLM uses on the 3070, so no extra VRAM. Quality: fine for simple
control/questions (~1.5–8 s), weak at judgement (called 28 % RH "humid") — don't build anything critical
on it. The 3070's IntelliJ FIM models (`qwen2.5-coder:7b-base`, `3b-base`) were deleted (FIM no longer used).

**Mosquitto reinstalled 2026-12-01** (HA.3): new service credentials (`addons` password hash changed). The new
broker starts with no retained messages, so HA showed Zigbee/Govee entities unknown/unavailable until the
**MQTT config entry was reloaded** (HA birth message → Z2M and govee2mqtt republish).

## Claude Code access

`home-assistant` MCP server (HTTP, `https://ha.mati-lab.online/api/mcp`, long-lived token header). Only
entities exposed under Settings → Voice assistants → Expose are visible. The claude.ai web connector would
need a public, path-limited Cloudflare Tunnel route; deferred.

## Notifications, watchdog, Dreame, weather (2026-12-02)

**Notification policy**
- `notify.family` is a group of both iPhones (`configuration.yaml` `notify:` platform group).
- Interruption levels:
  - **critical**: alarm, camera intrusion, smoke
  - **time-sensitive**: needs action soon (failed to arm, watchdog, tamper, health, extreme weather, window open
    when leaving)
  - **passive**: information (18:00 digest, waste reminder, armed/disarmed confirmations, Dreame notes)
- Presence routing: the waste reminder only goes to people who are home.
- No second channel (ntfy) for now, by decision.
- Actionable: alarm **Disarm** (`ALARMO_DISARM`), Klarta water **Remind me in 1 h** (`KLARTA_SNOOZE`, handler
  `klarta_water_snooze`).
- Cooldowns: heating health 30 min; tamper 10 min (failed logins always notify); weather 12 h per warning.

**Alarm extras:** `security_confirmations` sends passive armed/disarmed pushes, plus a time-sensitive push when
Alarmo refuses to arm (`alarmo_failed_to_arm`: reason plus the blocking sensors). `security_test_reminder` fires at
10:00 on 1 Mar/Jun/Sep/Dec. Night mode: not automated, by decision.

**Watchdog (`automation_watchdog`)**, time-sensitive to Mateusz, when:
- a security/heating/Frigate automation is off or unavailable for 5 min
- one of them logs an ERROR (`system_log: fire_event: true` in `configuration.yaml`)
- there has been no successful automatic backup for 48 h (checked 09:00/21:00)

HA-down monitoring from outside is Uptime Kuma (already in place).

**18:00 digest** also lists **offline devices across all integrations**: a device counts as offline only when *all*
its relevant entities (not update/button/select/number/switch/image/event/scene/text/time/camera) have been
unavailable for over 1 h, so partially unavailable devices like the Dreame, Daikin and Frigate don't false-alarm.
The LG TV is ignored.

**Dreame**
- The 03:00 (vacuum/CleanGenius) and 11:00 (Master Bedroom) schedules stay in the **Dreame app**.
- `dreame_away_guard`: if the robot starts while nobody is home and HA didn't start it
  (`input_boolean.dreame_ha_run` off), it is sent back to the dock, with a passive note.
- `dreame_clean_before_return`: at 03:00, if nobody is home and `input_datetime.heat_return_at` (the same
  "Returning at" as heating) is within 24 h, run a full-house CleanGenius **deep** clean, then restore the
  CleanGenius setting.

**Dreame dashboard** (`/dashboard-dreame`, snapshot `dashboards/dashboard-dreame.json`, `make pull-dashboard` pulls
both): map, status, station, schedules, away/return, consumables, history. The Dreame parts were removed from the
main dashboard.

**Dreame schedules moved to HA (2026-12-02)**
- `script.dreame_clean` takes `rooms` = `all_but_master` (segments 1–9) | `master` (10) | `all`, and `mode` =
  `vacuum` (CleanGenius off, customized off, `select.x40_ultra_cleaning_mode` = sweeping – mops detach) |
  `cleangenius` (routine, vacuum + mop in one pass) | `deep` | `custom` (CleanGenius off + per-room app settings).
- It skips when nobody is home (unless `force`) or when the robot is busy, and sets `dreame_ha_run` for the guard.
- Segment ids come from `vacuum.x40_ultra.rooms`. The numbers on the map are the *cleaning order*, not the ids.
- Scheduler entries (entity ids still say `custom`, names say vacuum):
  - 03:00 Mon/Wed/Fri rooms **vacuum**
  - 03:00 Sun/Tue/Thu/Sat rooms CleanGenius
  - 11:00 Mon/Wed/Fri Master Bedroom CleanGenius
  - 11:00 Tue/Thu Master Bedroom **vacuum**
- Gotcha: `scheduler.edit` with a new `name` deletes the switch and never recreates it (storage is saved).
  Reload the Scheduler config entry afterwards; the old entity ids come back.

**Dreame frozen cloud state + mode verification (2026-12-17)**
- The Tasshack integration can silently stop getting updates (no log errors). 2026-12-15 and 12-17 it showed
  "washing" for hours/a day after the robot had finished, so later runs were skipped as "busy" (Tue 11:00,
  Wed 03:00), and the 12-17 03:00 CleanGenius request never reached the robot – it ran "Default mode" with
  the global mode on **Mopping** (mop-only). A config-entry reload shows the real state immediately.
- Trigger on 12-17: a manual app run on 12-16 17:05 ("Selected Room Mopping", Default mode) left the robot on
  CleanGenius off + Mopping; HA had been frozen since ~11:06 and still showed CleanGenius routine, so the
  03:00 select did not take and the robot mopped only.
- `script.dreame_clean` now always runs `script.dreame_refresh` (reload the config entry, ~18 s) before the
  busy check and again before reading the mode back (retry once). If the robot didn't take the mode it
  skips with a passive push instead of running the wrong mode.
- Audit 2026-12-17: variable scope verified live (a `variables` step inside `repeat` updates the top-level
  `mode_ok`, seen by `until` and after the loop). In vacuum mode the cleaning-mode select can still be
  unavailable right after CleanGenius goes off; the refresh + retry pass covers that. `deep` no longer
  restores the previous CleanGenius setting (every scheduled run sets its own mode).
- 2026-12-17 08:22 the integration got updated to v2.0.4, whose `vacuum_clean_segment` raises
  `clean_segment() got an unexpected keyword argument 'water_stain_cleaning'` (upstream #2010) → the
  12-17 11:00 and 12-18 03:00 runs errored silently at the start command. Fixed by v2.0.5 (installed
  2026-12-18 + core restart; test: master vacuum 6 m², "Mop pad: Not installed" = mops detached).
  The script now has `continue_on_error` on the clean command and, if the robot isn't cleaning within
  5 min, stops with a passive push ("didn't start").
- `dreame_state_watchdog`: `sensor.x40_ultra_state` unchanged 90 min while the vacuum isn't docked/idle →
  reload the config entry.
- `dreame_stuck` (2026-12-31): vacuum `paused`/`error` for 15 min → push. On 12-28 the clean stopped at 04:04
  (`wet_mop_pad` while washing the mops) and sat paused all day unnoticed. The watchdog reload flips paused →
  unavailable → paused, so it pushes once per `script.dreame_clean` start (or after 12 h).
- `dreame_away_guard` loop (2026-12-31 05:16): after a finished clean the robot washes its mops at the dock for
  ~3 min and the vacuum entity says `cleaning`. `dreame_ha_run` was already off, so the guard sent
  return_to_base + a push every few seconds. It now needs `cleaning` for 10 s and a task status that is not
  `completed`; its pushes share a tag, so repeats replace each other.
- **`mixed` mode (2026-12-21)** – Mon/Wed/Fri 03:00 rooms schedule (entity id still `…_custom`).
  `dreame_clean` now runs a list of passes: pass 1 `vacuum` over all selected rooms (mops off), then,
  after the robot is docked with `sensor.x40_ultra_task_status` = completed and a 1-min pause, pass 2
  `mop` (cleaning mode `mopping`, route `intensive`, pad humidity `moist`) over the wet rooms in the
  selection: Kitchen 1, Bathroom 2 4, Bathroom 7 (all tile). Room order in the robot already puts
  Kitchen (8) → Bathroom 2 (9) → Bathroom (10) last, so bathroom dirt isn't carried into the kitchen.
  Each pass sets and reads back its own mode; the vacuum pass resets the route to `standard`
  (the mopping routes `intensive`/`deep` only exist in mopping mode).
- 2026-12-25: the mop-only pass was blocked by the bathroom mats ("Blocked by detected carpet" in the
  cleaning history: 12-23 both bathrooms, 12-25 Bathroom 2), so pass 2 is now `sweeping_and_mopping`
  (CleanGenius vacuum+mop runs cross the mats fine), route `standard` (intensive/deep are mop-only).
  `mixed` runs both passes on suction `quiet` (lowest of quiet/standard/strong/turbo) for night noise;
  other modes reset suction to `standard`.
- 2026-12-30: Hallway 3 (segment 5, entrance, wood floor) added to pass 2 → `wet_rooms` = 1, 4, 5, 7.
  In the robot's saved room order it is 4th, so it should be mopped before the kitchen and bathrooms.
  The 12-30 run (first with vacuum+mop in pass 2) mopped 10 m² with no blocked rooms.

**Dyson automatic starts (2026-12-21):** `fan.turn_on` resumes the last mode, so an arrival on 12-18
12:16 started it heating to 27.2 °C. Every automatic start now goes through `script.dyson_auto_start`
(`climate.set_hvac_mode: cool` – turns it on with heat off – then preset `Auto`, night mode on
21:00–09:00). Used by `first_arrives_welcome` and `dyson_day_air_quality`; the latter also got a
09:00 trigger (+ PM2.5 > 25 condition) so pollution that was already high before the window opened
isn't missed. Manual starts (app, remote, `script.watch_dyson` toggle) keep the last mode.

**Weather:** `weather_extreme_alert` pushes to the family for **level 3 only**, from IMGW-PIB
(`sensor.warszawa_weather_alert`) or the Burze.dzis.net forecast warnings (frost/heat/wind/rain/storm/tornado).

**Leaving reminder:** `leaving_window_reminder` fires when the last person leaves while a T1-drop window flag is on.
It only catches windows opened shortly before leaving; contact sensors would fix that.

## Security additions + Homebridge decommission (2026-12-02, later)

- `security_camera_offline_armed`: Alarmo armed and the G5 Flex fps < 1 for 2 min or unavailable for 3 min →
  **critical** push to Mateusz only. The ntfy/Kuma heartbeat remains the outside-HA path.
- `presence_simulation_vacation`: only while Alarmo is `armed_vacation`. At sunset+0–40 min, living room Lampa
  + kitchen on; about 21:00–22:00 living room off, bedroom on; about 22:45–23:45 all off.
  - Every switch raises `input_boolean.presence_sim_quiet` for about 2 min, and `frigate_motion_away` now ignores
    motion while it is on (+1 min), because a lamp switching in the camera's view looks like motion.
- Homebridge is decommissioned (followup HA.6 lists the owner steps left). The pulled Homebridge SD (rollback R1) is
  no longer a fallback; the HA restore path is in `nas/disaster-rebuild.md`.

## Trips vs. being out + "Near home" zone + automation audit fixes (2026-12-03)

Principle: **how long nobody has been home** decides "real trip" behaviour; **distance** only decides "how fast can we
be home" (pre-heat) and "who is around" (reminders). A first version used a 20 km Warszawa zone for trips, but it
classed a family visit in Wola Gołkowska (~25 km, near Piaseczno) as "out of town", so it was replaced the same day.

- **Zone "Near home"** (`zone.warszawa`, the entity id kept from the first version): centred on home, **30 km**, not
  passive. It covers Warsaw, Piaseczno and the family. A person in it shows state `Near home`.
- **Dreame** (`script.dreame_clean`, `dreame_away_guard`): skipped or stopped **only on a real trip**, i.e. nobody
  home for **> 20 h** or Alarmo `armed_vacation`. Cleaning while you are out (town, family) works, including the 11:00
  bedroom clean and remote starts from the app.
- **Heating and alarm vacation**: back to **36 h nobody home** only (no distance trigger).
  **Update 2026-12-10/11 (#270–#273):** arming Alarmo `armed_vacation` by hand (nobody home) switches `heat_mode`
  to `vacation` at once (trigger `manual_vacation`). **Restart trap:** the `input_select.heat_mode` helper has
  `initial: auto` (in `.storage`, not settable from the UI), so every HA restart resets it to `auto`; the 2-min
  `recheck` restores `vacation` first while Alarmo is `armed_vacation` and nobody is home, otherwise the time tier.
  (A manual `off` is still lost on restart.)
- **Pre-heat on return (simplified 2026-12-11, #273):** direction of travel is **no longer used for heating**. It
  was noisy (a stale Proximity `towards` blocked `away_short` on 2026-12-10; it flipped to `towards` from London)
  and 12 km gained only ~20 min in town. Back to `auto` now: arrival, **entering the 30 km Near home zone from
  outside** (trip return; leaving or sitting at the airport never fires it), or `heat_return_at` − 3 h. Away tiers
  are purely time-based. Trade-off, accepted: after a few hours in town you come home to `away` (18 °C) and it
  recovers after arrival (a 5 km zone would not win meaningful time either).
- **Presence simulation** (`presence_simulation_vacation`): any evening while Alarmo is armed (away or vacation) and
  nobody has been home for **3 h+**. Each delayed step re-checks this.
- **Waste reminder**: goes to whoever is home or `Near home`.

**Audit fixes**
- `movie_mode` restores the pre-movie scene only if that TV session actually dimmed something
  (`input_boolean.movie_mode_dimmed`) and someone is home. Previously "everyone left → TV off" re-lit the lamp and
  kitchen in an empty flat, and a daytime TV session could restore a stale scene.
- `safety_off_2am` also clears the AC-boost flags (it switches the Salon AC off).
- `frigate_camera_offline_away` stays quiet while Alarmo is armed; `security_camera_offline_armed` sends the critical
  alert then.
- `hallway_motion_light` and `night_path_light_bedroom_motion` require someone home (no lights for the Dreame or an
  empty flat).
- `mateusz_leaves_office_off` needs 2 min away and a real state (not `unknown`/`unavailable`).
- Startup `'value_json' is undefined` template errors at 12:44 on 2026-12-02 came from the plug rename (old retained
  Z2M topics cleared with empty payloads). One-off.

## Toilet cleanup (2026-12-03)

The toilet Hue bulb was removed. The empty Hue room "Toilet" left `light.toilet_toilet` unavailable, which showed up in
the 18:00 digest. Removed from `security_alarm_response` (lights + restore snapshot) and the dashboard; its two entities
are disabled and the `toilet` HA area is deleted. HA can't delete Hue devices: **delete the empty "Toilet" room in the
Hue app** and the device disappears from HA by itself.

## Movie mode switch + automation categories (2026-12-04)

- **HA 2026.12.0** auto-updated 2026-12-04 14:23; automations paused for the ~75 s restart only.
- **Movie mode** had been disabled since 2026-12-02 (the "empty flat re-lit" incident). It is back on and reworked:
  - `input_boolean.movie_mode` ("Movie mode") is the user-facing switch: on → snapshot, **Lampa off**,
    kitchen to 20 % (if on), **living-room blinds down** if not already closed (blinds are not reopened); off → restore if this session dimmed something
    and someone is home (`input_boolean.movie_mode_dimmed` is still the internal flag).
  - Auto-on only when the TV turns on after dark **and** (Kinga is not home **or** it is 22:00–05:00).
    A 22:00 trigger also kicks in if the TV is already on. TV off → switch off → restore.
  - The switch is on the HomeKit bridge (`input_boolean` domain + entity added to the include list),
    so it works from the Apple Home tile, Siri ("turn on Movie mode"), Apple Home scenes and the HA app.
- **Automation categories** (Settings → Automations → filter by category): Lights, Presence, Heating,
  Air (Klarta, Dyson), Security, Camera, Dreame, Monitoring & reminders. All 46 are assigned. Categories
  live in the HA registries (not in `automations.yaml`), so re-assign any new automation in the UI.
- Pattern for future "shortcut" actions: logic stays in HA automations, and a HomeKit-exposed
  `input_boolean` (or script) is the trigger. Apple Home scenes and Siri just flip it.



## False motion alerts on the first evening out + Spook cleanup (2026-12-04, evening)

- Both "🚨 Kamera – ruch w domu" pushes came from `frigate_motion_away` (raw pixel motion, gated on
  `zone.home == 0`, not on Alarmo). 18:07:54 was 1 s after the house emptied, when "last person leaves"
  switched the lights off. 18:43:09 was a 30 s pixel change: no Frigate person, both Hue motion sensors quiet,
  Dreame docked. **Alarmo never triggered.**
- **Removed `frigate_motion_away`** and dropped it from the watchdog. Coverage while away:
  Alarmo's Hue motion sensors (Dreame-filtered) plus person/glass reviews → alarm → critical. Frigate keeps
  motion clips for 14 days.
- The 18:21 restart was the Daikin Onecta update. It deleted the `*_indoorunit_firmware_update` entities
  and two `*_gateway_ratelimit_remaining_day` sensors. Spook repairs fixed: dashboard-info references
  removed, orphaned statistics cleared.
- **Fixed (same evening):** `camera.g5_flex` HA stream pointed at Frigate's RTSP restream `192.168.1.65:8554`,
  which is deliberately unpublished. So live view in pushes failed, and the stream worker retried every ~5 min
  until a restart. The Frigate integration option **RTSP URL template** (needs Advanced mode) is now
  `rtsps://192.168.1.1:7441/<medium alias>?enableSrtp`, the UniFi Protect relay. The alias lives only in HA's
  config entry, never in the repo. Verified: HLS 720p HEVC + audio (iOS fine; desktop Chrome may only show stills).

## Restart-proof "away for X hours" + heating audit (2026-12-05)

- **Problem:** `for:` timers on `zone.home` die on an HA restart, and `zone.home.last_changed` resets on every restart.
  HA restarts several times a week (Core, Onecta, …), so "away 30 min / 3 h / 20 h / 36 h" logic was unreliable.
  On 2026-12-04, heating never went to `away_short` because the Onecta restart at 18:21 killed the 30 min timer.
- **Fix:**
  - `input_datetime.house_empty_since` / `house_occupied_since` (persistent helpers).
  - Automation `presence_house_empty_tracker` sets them only on real transitions: zone.home ≥1 → 0 and 0 → ≥1. HA
    start recounts zone.home up from 0 and is ignored. If nobody is home 1 min after a start and the last event was
    an arrival (someone left while HA was down), `empty_since` = now (conservative).
  - Template helper `sensor.house_empty_hours` = hours since `empty_since` while zone.home = 0, else 0.
  - Consumers switched:
    - `heating_presence_mode` (0.5 / 3 / 36 h)
    - `security_arm_disarm` (0.083 h = 5 min / 36 h)
    - `dreame_away_guard` + `script.dreame_clean` (> 20 h)
    - `presence_simulation_vacation` (≥ 3 h)
  - Heating and security also re-check 2 min after HA start (trigger id `recheck`). Security never auto-arms
    while someone is < 500 m heading home.
- `leaving_window_reminder` still uses a 2 min `for:`. A restart in that window only loses one reminder, so it's
  acceptable.
- **Heating audit** results are in `ha/heating-design.md` section 11. Bathroom comfort now starts 18:00. Window
  detection waits for contact sensors (HA.22).

## Statistics in Grafana (2026-12-05)

HA now exports metrics through the built-in `prometheus:` integration (`configuration.yaml`). The `select`,
`number`, `text`, `button`, `image`, `event` and `geo_location` domains are excluded. The Pi's Prometheus scrapes
it every 30 s (job `home-assistant`, dedicated token `prometheus-pi`) and now keeps about a year of data. Grafana
dashboard **Home Assistant** (uid `home-assistant`) has these rows:
- **House & presence:** hours away per day, home % per person, alarm arms and triggers.
- **Heating:** room vs target, radiator heating demand % per day, outdoor temperature, Daikin kWh.
  The demand panel uses Better Thermostat's `climate.*_heating` action (2026-12-25). The TRVs' own
  `hvac_action` is unreliable: the living-room left TRV reports `heating` even when closed at 5 °C.
- **Air:** humidity, PM2.5 and Dyson indexes, Klarta/Dyson hours.
- **Lights & devices:** light hours per day, TV hours via the TV backlight, movie-mode nights.
- **Automations:** triggers per day, 7/30-day counts, not fired in 30 days, busiest entities.
- **Dreame:** cleans and m² per day, lifetime totals.
- **HA health:** unavailable entities, event rate, updates, backup size, lowest batteries, and the HA Pi itself:
  CPU/RAM/disk/swap %, CPU temperature, load, pressure (PSI), Ethernet throughput, and memory/disk in absolute units.
  These come from **System Monitor** (added 2026-12-05). Most of its sensors are disabled by default; 22 are
  enabled: processor use and temperature, memory and swap, disk (root and config), load 1/5/15, uptime, Ethernet
  (`end0`) throughput and totals, and the 60 s CPU/IO/memory pressure averages. The loopback, docker and IP-address
  sensors stay off.

Details and token handling are in `network/prometheus/notes.md`. Trends start on go-live; there is no backfill.
The HA dashboard's System view stays for at-a-glance state.

## Christmas plugs (2026-12-08)

Three plugs drive Christmas lights:
- **Living room:** Hue `light.hue_smart_plug_1` **Choinka** and `light.hue_smart_plug_2` **Lampki**. They are `light.*` entities.
- **Bedroom:** Aqara `switch.bedroom_plug`. It is a switch, not a light.
- `switch.matts_office_plug` (also named "Christmas lights") has nothing plugged in and is left out.

**`xmas_living_room`** (Choinka + Lampki):
- **On:**
  - at 07:00 if someone is home and movie mode is off;
  - when the first person arrives (`zone.home` from 0) between 07:00 and 23:00, outside movie mode.
- **Off:**
  - at 23:00;
  - when movie mode starts. Their state is first saved in `scene.xmas_before_movie`.
- **Movie mode ends** (07–23, someone home): the saved state is restored, so a tree switched off by hand stays off.
- **Everyone leaving:** `everyone_left_all_off` turns off every light.
- **Away:** the presence simulation turns the Choinka on with the evening lights and off at the late and night steps.

**`xmas_bedroom`** (Aqara):
- **On:**
  - when `cover.bedroom_blinds` has been open for 1 min (not from unavailable/unknown, which filters Zigbee blips), 05:00–12:00, with someone home;
  - when the first person arrives 05:00–20:30, unless a wall lamp (kinkiet) is already on after 19:30.
- **Off:**
  - at 20:30;
  - when a kinkiet turns on after 19:30;
  - when everyone leaves (`everyone_left_all_off` now also turns off `switch.bedroom_plug`).

**Both automations:**
- **Manual changes are kept:** only the triggers above act, and a second person arriving doesn't re-light anything.
- **After an HA restart:** a plug that shouldn't be on is switched off; nothing is switched on at start.
- **Testing:** each automation's decision is one template variable (`decision` = `on`/`off`/`restore`/`none`). It can be tested through `/api/template` by injecting `trigger`, `home`, `movie`, `t` (and `kinkiet_on`).

## Presence: Wi-Fi as a second signal + bigger home zone (2026-12-08)

- **Problem:** Kinga's iPhone often showed "Near home" long after she got back (Dec 6: ~24 h,
  Dec 7: ~3 h, Dec 8: 30 min) and only flipped when she opened the app. Background GPS updates on the way
  were fine. iOS misses or delays *entering* the small home geofence; once parked, the phone sends nothing
  until it moves ~500 m or the app is opened. "Near home" (`zone.warszawa`, 30 km) means trips in town
  never exit a zone, so the home-zone entry is the only trigger. Known iOS Companion App limitation.
- **Fix 1: home radius 100 → 150 m** (Settings → System → General; stored in `.storage`, not in this repo).
  Phones pick up the new geofence after the app is opened once.
- **Fix 2: UniFi Network integration** (host 192.168.1.1, local-only UniFi admin `homeassistant`,
  Network: View Only, no 2FA; password in Vaultwarden). Each person now has two trackers:
  - `person.mateusz_goral`: `device_tracker.iphone_mateusz` (GPS) + `device_tracker.iphone_mateusz_wifi`
    (UniFi, MAC `d4:ce:40:65:65:65`).
  - `person.kinga_grabowska`: `device_tracker.iphone_kinga` (GPS) + `device_tracker.iphone_kinga_wifi`
    (UniFi, private MAC `d2:43:fe:ef:58:68`; "Apple iPhone 17 58:68" in the UniFi app).
  - HA's person logic: a router tracker reporting `home` wins; otherwise the latest GPS fix. So joining
    the home Wi-Fi marks the person home even when GPS is late. On leaving, UniFi waits ~5 min (detection
    time) before `not_home`, then GPS takes over, so "everyone left" fires a few minutes later than before.
  - The iPhones' **Private Wi-Fi Address must stay "Fixed"** for `konewka`. If it changes (Rotating, or
    "Forget this network"), the MAC changes and the Wi-Fi tracker silently stops matching: enable the new
    UniFi client tracker and swap it into the person.
  - Only the two phone trackers are enabled. The integration's default AP/switch trackers and all 33
    network sensors are disabled by user (keeps the recorder small); the 6 firmware `update.*` entities
    stay on. `device_tracker.iphone` is an Electrolux appliance on `konewka_iot` that calls itself
    "iPhone"; it is disabled.
- **Also:** Kinga no longer swipes the HA app away. Last resort if arrivals are still late: an iOS
  Shortcuts automation "When I join konewka → Home Assistant: Update Location".
- **Discovered integrations to ignore:** ZHA (the dongle runs Zigbee2MQTT), Matter/Thread (removed on
  purpose 2026-12-01), UniFi Protect (Frigate covers the camera), PlayStation Network (optional).
  UniFi's offer to pair with the Apple TV over Matter is not needed (Apple Home already gets things via
  Homebridge).

## Apple Watch buttons for the bedroom (2026-12-08)

The iOS Companion App's watch shows only scripts and scenes, so each bedroom control is a small
`script.watch_*` (all in `ha/config/scripts.yaml`):

| Script | Does |
|---|---|
| `watch_kinkiet_k` / `watch_kinkiet_m` | `light.toggle` on the K / M wall lamp |
| `watch_bedroom_blinds` | `cover.toggle` on `cover.bedroom_blinds` (closed → open, open → close, moving → stop) |
| `watch_dyson` | `fan.toggle` on `fan.bedroom_dyson` |
| `watch_bedroom_ac` | `climate.toggle` on `climate.sypialnia` (Daikin; turns on in its last mode) |
| `watch_bedroom_warmer` / `_cooler` | bedroom heating (`climate.bedroom_heating`) target ±0.5 °C, kept within 16–24 °C, mode queued so taps add up |

- **Setup is per phone:** HA app on the iPhone → Settings → Companion App → Apple Watch → add the
  scripts, order them, pick colours (colours can only be set on the device). Then open the HA app on the
  watch once to sync.
- Turning on a wall lamp after 19:30 from the watch also switches off the bedroom Christmas lights
  (`xmas_bedroom`), as designed.
- A heating schedule can later override a manual ±0.5 °C change.

## Office TV light bars: always static on (2026-12-15)

- **Problem:** the Govee RGBIC TV light bars sometimes came on colourful and sound-reactive instead of
  static warm. A plain `light.turn_on` (office automations, Apple Home) lets the bars resume the mode
  they last remembered, and govee2mqtt does not report music modes, so HA still showed a static colour.
- **Fix:** `office_tv_bars_static`: on every `off → on` of `light.rgbic_tv_light_bars`, whatever the
  source, send `rgb_color: [255, 100, 0]` (same warm orange as the gaming bars), brightness untouched.
  A colour command always switches the bars to static mode. A ~1 s flash of the old mode is possible.
- To change the colour: set it in the Govee app, read `rgb_color` from HA, update the automation.

## Thermostat dial turns: adopt the final value (2026-12-16)

Turning a W600 dial (e.g. 5 → 24) left the room target at 5.5. Debug log showed why: Better
Thermostat 2.0.1 adopts the **first** click (5 → 5.5), immediately writes its own valve setpoint
to the TRV, and then rejects every further click as `NOT adopted (... target_temperature_received=False)`
until the TRV confirms that write, which it never does while the dial is moving. Setting the
target in Apple Home / HA worked fine.

- **Fix:** automation `heating_knob_turn_adopt`. On a 0.5 °C setpoint step on any of the four
  W600s it waits until the dial is quiet for 3 s, and if there were ≥ 2 consecutive 0.5 steps it
  sends the last dial value to the room's `climate.<room>_heating`. BT's own writes during the
  turn (usually 5 or 30) are ignored rather than ending the turn: the first version stopped at
  BT's write 0.6 s into a bedroom turn, which only worked because the turn was already over.
  Holds until the room's next target change (same as an app change).
- **Why "≥ 2 consecutive 0.5 steps" means a hand:** BT does nudge the TRV by 0.5 sometimes, but its
  write budget never lets it write twice within ~16 s. A single click is adopted by BT natively.
- **After a turn the TRV display jumps to BT's valve command** (30 ≈ open, 5 = closed); the room
  target is on the "… Heating" entity. That is expected.
- **Tested** by injecting a fake 30 → 29.5 → 29 → 28.5 burst via `POST /api/states`: Bathroom
  Heating went to 28.5 (then restored to 24). Re-tested after the fix with a BT-style jump to 5
  after the clicks: target = last click, jump ignored. **Real dial test passed** in the bedroom
  (22 → 23, Bedroom Heating 23, valve opened).

## Klarta: alert when an automation wants it on but the tank is empty (2026-12-16)

Before, only `klarta_water_low` alerted (water 1 → 0 while running). With an already-empty tank the
humidity hold silently skipped (it requires DP101 = 1), and the 20:00 / 21:00 starts turned it on
regardless.

- New `script.klarta_no_water_alert` (field `reason`): push to Mateusz with the "Remind me in 1 h"
  button + logbook line, then a 1 h delay. `mode: single` + `max_exceeded: silent` makes that
  delay the cooldown (the hold retries every 10 min). 22:00–07:00 the push is `passive` (no sound).
- `klarta_evening_turbo`, `klarta_night_mode`: when humidity is low, `water_level = 0` → alert
  instead of `humidifier.turn_on`.
- `klarta_humidity_hold`: extra branch, same "would turn on" conditions but water 0 → alert.
- Called via `script.turn_on` so the automations don't wait out the cooldown.
- Only `state: '0'` alerts; `unavailable` (Tuya offline) does not.
- **Tested** 2026-12-16 08:50 with an empty tank: target 45 → 60 → hold fired the alert, Klarta
  stayed off; target back to 45, cooldown reset with `script.turn_off`.

### Klarta regulates on condensation risk, not only on % (2026-12-16)

The Klarta's own target stays 75 % (max) on purpose so it never stops itself; HA decides. New
template helpers (UI helpers, stored in `.storage`, so the templates are recorded here):

- `sensor.bedroom_dew_point_limit` (°C) = estimated window inner surface − 2 °C:
  ```
  {% set tin = states('sensor.bedroom_sensor_temperature') | float(20) %}
  {% set tout = states('sensor.living_room_salon_climatecontrol_outdoor_temperature') | float(-10) %}
  {% set f = 0.4 %}{% set surface = tin - (tin - tout) * f %}{{ (surface - 2) | round(1) }}
  ```
  `f = 0.4` is a cautious guess for ordinary double glazing incl. frames. At 20.4 °C inside this
  allows: +6 °C out → 61 % RH, 0 → 52 %, −5 → 46 %, −10 → 40 %, −15 → 35 %. **If glass/frames fog
  up, raise `f` (e.g. 0.5); if never, it can be lowered.**
- `binary_sensor.bedroom_wants_humidifying` = T1 humidity > 0 and < target − 3 **and**
  `sensor.bedroom_comfort_dew_point` (Thermal Comfort) < limit − 1.5.

Automations: the 20:00 / 21:00 starts and the hold's "on" / "no water" branches use the binary
sensor; the hold turns off at humidity > target + 2 **or** dew point ≥ limit. Unavailable sensors
fail dry (dew point → 99, limit → −99). `input_number.bedroom_humidity_target` (45 %) is now the
comfort cap. The limit is plotted on Climate → Bedroom → "Humidity & dew point".
All inputs (humidity, temperature → Thermal Comfort dew point) are the Aqara T1
`bedroom_sensor`; the Klarta's own humidity reading is not used.

Tested 2026-12-16: empty tank → no-water push, Klarta stays off; refilled + wants=on (faked) →
hold turns it on @75; limit faked to 9 °C (< dew point 12.2) → hold turns it off with the reason
in the logbook; tank drained while running → existing "Water tank is empty" push. Note: at 58 %
/ 12.2 °C dew point the real guard already blocks humidifying (limit 13.2 − 1.5).

### Klarta: 19:00 reminder to change stale water (2026-12-16)

Automation `klarta_water_fresh` + UI helper `input_datetime.klarta_water_last_filled`. The helper
is set to now when DP101 water_level goes 0 → 1 (held 1 min, i.e. tank emptied and refilled) or
when the push's **"Water changed"** button (`KLARTA_WATER_CHANGED`) is tapped. Daily at 19:00, if
water_level = 1, someone is home and the fill date is ≥ 3 calendar days ago → push to Mateusz;
repeats every evening until reset. Topping up without the tank reading empty does not reset it
(by design; use the button). Tested: backdated helper → push text OK; button → helper reset to
now + logbook "water marked fresh (Water changed button)".

## Zigbee router freeze (2026-12-24/25)
- 12-24 ~11:21 the living-room router stick (Sonoff Dongle-E, Nerivec router fw 2025.6.2, IEEE
  0x6ce4a4fffeb1b00c, on a 20 W USB charger) froze without leaving the network: occasional last_seen,
  pings failing. Both Aqara plugs (`bedroom_plug`, `matts_office_plug`) dropped within 20 min and only
  flickered online afterwards; ~100 delivery failures/h to thermostats + blinds
  (ROUTE_ERROR_MANY_TO_ONE_ROUTE_FAILURE for many nodes). Better Thermostat raised "living_room_thermostat_right
  does not take the target" (21 °C never delivered). Coordinator (Sonoff Dongle Plus V2, ember, EZSP 7.4.4,
  ch 15) was fine; the HA 2026.12.3 update was unrelated.
- Z2M restart alone did not help; a 10 s power-cycle of the stick and both plugs (12-25 08:44) did –
  failures back to a few/10 min (sleepy thermostats). Suggested a ~1 m USB extension for the stick.
  If it freezes again: consider flashing newer router fw (2026.6.x was still pre-release in Dec 2026).
- `zigbee_router_offline`: any of the three mains routers unavailable 15 min → push (power-cycle hint);
  "back online" push only after an outage longer than 15 min.
