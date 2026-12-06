# Security automations: audit and proposal

Status: **Frigate layer built 2026-12-02, Alarmo core built 2026-12-02 (branch `ha/security-alarmo`, untested end to
end, see section 8).** The Frigate automations still key on `zone.home`; that is equivalent to the alarm state, since
Alarmo arms 5 min after `zone.home` hits 0. Swapping them to the Alarmo state is optional.

Goal: **critical** notifications, which break through Do Not Disturb and silent mode, when
**everybody is away** and something suggests an intruder. That means breaking glass, a person,
motion (but never the Dreame) or physical interaction. Around that sits a slightly broader layer
of safety alerts and tamper alerts.

---

## 1. What we have today (audit)

### Signals that can detect an intruder

| Signal | Entity | Notes |
|---|---|---|
| **Person on camera** | `binary_sensor.g5_flex_person_occupancy`, MQTT `frigate/reviews` | Indoor G5 Flex, Frigate on the NAS, `track: [person]`. The Dreame is not a COCO class, so the robot never matches. |
| **Glass / shatter / smash / breaking / yell** | Frigate audio → review item (`frigate/reviews`, labels in `after.data.audio`) | **Enabled on the camera** (global `audio.enabled: false` is just the opt-in default). glass/shatter/smash/breaking are review **alerts**; `yell` is a detection only. The G5 Flex mic only hears the living room, kitchen and maybe the hallway. Ambient about −62 to −65 dBFS. |
| **Smoke alarm / fire alarm sound** | Frigate audio | Picks up an existing standalone smoke detector beeping, if it is within earshot of the camera. |
| **Motion: hallway** | `binary_sensor.przedpokoj_przedpokoj_motion` (Hue). A second hallway motion entity is `binary_sensor.przedpokoj_czujnik_przedpokoj_motion` | Also reports illuminance. **The Dreame triggers it.** |
| **Motion: bedroom** | `binary_sensor.bedroom_czujnik_sypialnia_motion` (Hue) | **The Dreame triggers it.** |
| **Raw camera motion** | `binary_sensor.g5_flex_motion` | Pixel motion, so it reacts to light changes and the robot. Masks cover the balcony curtains and the TV. The user asked for motion alerts when away, so `frigate_motion_away` alerts on it **with the Dreame exclusion** (below); with Alarmo, prefer it as corroboration. |
| **Physical interaction** | `event.*` for 7 Hue buttons and dimmers (hallway, corridor ×2, kitchen, Lampa, office); manual light changes; `media_player.*` (LG TV, Apple TV, JBL) turning on | Nobody presses a light switch or turns on the TV in an empty flat. These are strong, cheap signals with **no false positives from the robot**. |
| **Window open (heuristic)** | `binary_sensor.*_thermostat_window_open` ×4 (Aqara W600, detected by a temperature drop) | Unreliable until the Zigbee routers are in (HA.1). |
| **Sudden temperature drop** | `sensor.{living_room,bedroom,bathroom}_sensor_temperature` (Aqara T1) | In winter, a broken or opened window shows up as a fall of more than about 1.5 °C in 10 minutes. This is a derived signal with no extra hardware. |

### Presence

- `person.mateusz_goral` and `person.kinga_grabowska` come from the iPhone Companion app (GPS plus
  Wi-Fi). `zone.home` holds the count of people at home.
- There is no UniFi integration, so presence does not use Wi-Fi association. The GPS lag when coming
  home is the main false-alarm risk, so section 3 includes an arrival grace period.

### Channels

- `notify.mobile_app_iphone_mateusz` and `notify.mobile_app_iphone_kinga`. **Critical Alerts are
  allowed on both phones (2026-12-01)**; a critical test push with the live camera was verified on
  Mateusz's phone. Payload used: `push: {sound: {name: default, critical: 1, volume: 1.0}}`.
  **Test pushes go to Mateusz only**, never Kinga.
- Independent channels that already exist in the homelab are **ntfy** on the Pi and **Hermes**
  (Telegram bot). Either works as a second path if Apple push or the HA app is broken.
- Apple Home (the HASS Bridge) has its own Security System tile and critical alerts for an
  `alarm_control_panel` entity.

### Safety and infrastructure signals already available

- Weather warnings from Burze.dzis.net (`binary_sensor.global_burze_dzis_net_*`, including frost
  and storm) and IMGW.
- `binary_sensor.raspberry_pi_power_status` (Pi power supply),
  `binary_sensor.zigbee2mqtt_bridge_connection_state`, and Frigate `sensor.frigate_status`.
  Camera FPS: `sensor.g5_flex_camera_fps_frigate` (an MQTT sensor on `frigate/stats`, goes
  unavailable when Frigate stops publishing). The integration's own `sensor.g5_flex_camera_fps` is
  **disabled** by default; don't build on it.
- Errors and warnings from the Daikin units, the thermostat valves and the Dreame.

### Gaps (hardware we don't have)

- **No door contact on the entrance door.** This is the biggest gap.
- No dedicated glass-break or vibration sensor on the windows or the balcony door.
- No water leak sensor and no Zigbee smoke detector, so HA can't see one.
- **No siren.** The Aqara hub is gone, so nothing in the flat makes a sound.
- No alarm state: nothing records whether the flat is "armed".

### What is already built (Frigate layer, 2026-12-02)

"Away" is `zone.home` = `0` everywhere below. All of these are in `ha/config/automations.yaml`.

| Automation | Does | Maps to |
|---|---|---|
| `frigate_alert_notify` | Frigate person that has **moved** (`frigate/events` `position_changes` ≥ 1, not a false positive; still look-alikes never alert) or a review alert with glass-break audio → **critical** to both phones when away (person: snapshot; audio: live camera; tap opens the clip). smoke/fire audio → critical **always**. 1 min cooldown | I1, I2, S1 |
| ~~`frigate_motion_away`~~ | **Removed 2026-12-04**: raw pixel motion sent critical pushes on light changes (lights off as the house emptied, night IR noise). Real movement is covered by Alarmo's Hue motion sensors; Frigate still records motion clips (14 days) while away | — |
| `frigate_privacy_home` | Recording + object detection **off whenever anyone is home**, on only when `zone.home` is exactly `0` (fails closed). Audio stays on | privacy |
| `frigate_camera_offline_away` | fps < 1 for 2 min or the sensor unavailable for 3 min while away → time-sensitive push to Mateusz | T1 (not critical yet) |
| `frigate_feed_heartbeat` | Pushes to Uptime Kuma `frigate-camera-feed` every minute while fps ≥ 1 (24/7 feed monitoring outside HA) | T1 backstop |

Consequences for the Alarmo work:
- **Alerts need recording.** Frigate creates review items only while recording is on, and privacy
  mode turns it off whenever someone is home. So an `armed_night` camera or glass alert (S5) only
  works if the privacy automation is changed to keep recording on in that mode.
- Swap the `zone.home` conditions for `alarm_control_panel.alarmo` states. Use `armed_away` /
  `armed_vacation` for I1–I3 and privacy-off; keep smoke/fire unconditional.
- The response script (section 3) should **reuse** the payload shape above. Frigate notification
  media goes through the integration proxy (`/api/frigate/notifications/<id>/snapshot.jpg`,
  `…/<camera>/clip.mp4`).
- Walk test 2026-12-02: person 0.90–0.93, review alert reached HA over MQTT within 1 s.

---

## 2. The core: an alarm state

Everything else hangs off one entity that answers "is the flat armed?".

**Recommendation: [Alarmo](https://github.com/nielsfaber/alarmo)**, from the Marketplace. It gives you:

- an `alarm_control_panel.alarmo` with modes `disarmed`, `armed_home`, `armed_night`, `armed_away`
  and `armed_vacation`
- per-mode sensor lists, exit and entry delays, a "bypass this sensor" option, and arming with a
  check for open sensors
- **Exposure through the HomeKit bridge as a Security System**, so Apple Home shows it, can arm and
  disarm it, and raises Apple's own critical "Alarm triggered" alert. That gives you a second
  critical path that doesn't depend on the HA app.

A lighter option is `input_select.security_mode` plus template automations. It has fewer moving
parts, but no HomeKit Security System tile and no entry delay logic. Not recommended.

### Arming and disarming

| Event | Action |
|---|---|
| `sensor.house_empty_hours` ≥ 5 min (restart-proof) | Arm **away** (exit delay 0, because you're already gone) |
| First person enters home (person → `home`) | **Disarm**. Also disarm with an actionable notification button or from Apple Home. |
| Both away for more than 36 h | Upgrade to **vacation** (turns on presence simulation, see 4.3) |
| Optional: both home, 00:30–06:00, no motion for 30 min | Arm **night** (only the hallway motion and camera alerts are active) |

**False-alarm guards**

- **Arrival grace.** Ignore triggers for 3 minutes after any person's GPS gets within about 300 m.
  Alternatively, add a `zone.home_area` radius of 1 km and treat entering it as "arriving".
- **Entry delay** of 45 s on the hallway motion sensor only, so the person walking in can disarm
  first. The camera, glass-break audio and buttons stay instant.
- **Dreame exclusion** applies to the Hue motion sensors (section 3).

---

## 3. Intrusion alerts (critical, armed away/vacation only)

| # | Trigger | Condition | Why it is a strong signal |
|---|---|---|---|
| I1 | Frigate review with severity `alert` and label `person` | armed away | Object detection, not pixel motion; immune to the robot |
| I2 | Frigate **audio** `glass`, `shatter`, `smash` or `breaking` | armed away (glass is **critical even when home + night**) | Breaking glass. Requires `audio.enabled: true` on the camera (HA.15). |
| I3 | Hue motion, hallway or bedroom | armed away **and Dreame not active** (below) | Covers the rooms the camera doesn't see |
| I4 | Any Hue button or dimmer `event.*`, or a light turned on **not by HA** (`context.user_id` and `parent_id` both null) | armed away | Someone physically inside |
| I5 | LG TV, Apple TV or JBL turned on | armed away, not by HA or a schedule | Same idea; the TV backlight follows the TV, so the trigger is the TV itself |
| I6 | A room's temperature falls by more than 1.5 °C in 10 min (derivative or statistics sensor), when it's below 10 °C outside | armed away | A window or the balcony door has been opened or broken, with no extra hardware |
| I7 | (future) Entrance door contact opens | armed away → entry delay 45 s → alarm | The classic one; see hardware |

**Dreame exclusion** (I3, also for any future PIR):

```yaml
condition:
  - condition: not
    conditions:
      - condition: state
        entity_id: vacuum.x40_ultra
        state: [cleaning, returning, paused]   # check the real state list on the entity
  - condition: template   # and it hasn't moved in the last 2 min (docking or undocking)
    value_template: "{{ now() - states.vacuum.x40_ultra.last_changed > timedelta(minutes=2) }}"
```

A better option for the hallway: require **two signals within 60 s**. For example, Hue motion plus
the Frigate camera's motion, or Hue motion while the robot is docked. A robot alone can't produce a
Frigate "person".

### What happens when Alarmo triggers

1. A **critical** push to both phones: `push: {interruption-level: critical, sound: {name: default,
   critical: 1, volume: 1.0}}`. It includes the Frigate snapshot when there is one, and a `url`
   that opens the clip or live view. Action buttons: **Disarm**, **All lights on**, **Open camera**.
2. **A second channel at the same time:** ntfy priority 5 (urgent) and/or Hermes on Telegram.
   This fires even if the HA app's push token has expired.
3. **Deterrence:** all lights to 100 %, the TV backlight and Govee bars red, a TTS message or alarm
   sound on the JBL bar at volume 60 %, and the blinds **up** in daytime so the flat can be seen
   from outside. Optional: a real siren once one exists.
4. **Evidence:** force Frigate recording to continuous for 30 min. `switch.g5_flex_recordings` is on
   while away, but privacy mode turns it **off** when anyone is home, so for `armed_night` the
   response must turn it on explicitly. Alerts are already kept 60 days.
5. **Escalation:** if nobody presses Disarm or acknowledges within 3 min, send a second critical
   alert ("still active"). Optionally notify a trusted neighbour or family member through ntfy.
6. A logbook entry and an entry in the daily digest.

---

## 4. The broader layer

### 4.1 Safety (critical, **always**, whether or not anyone is home)

| # | Trigger | Notes |
|---|---|---|
| S1 | Frigate audio `smoke_detector` or `fire_alarm` | Catches an existing standalone smoke detector beeping, in range of the camera |
| S2 | (future) Zigbee smoke or CO detector | Also triggers the siren |
| S3 | (future) Water leak sensor (kitchen sink, washing machine, bathroom) | Later: a Zigbee water valve |
| S4 | A room's temperature is below 10 °C or above 35 °C | A heating failure or an open window in winter; fire as a last resort |
| S5 | Glass break while armed **night** | Same as I2, but at night with you asleep |

### 4.2 Tamper and health (time-sensitive, bundled)

| # | Trigger | Notes |
|---|---|---|
| T1 | Camera offline: `sensor.g5_flex_camera_fps_frigate` < 1 or unavailable for 2 min, or Frigate status ≠ running | **Built** as `frigate_camera_offline_away` (time-sensitive, Mateusz) plus a Kuma push heartbeat. With Alarmo: make it **critical when armed away**, since a cut camera is itself a signal. |
| T2 | HA restarted while armed away | Startup trigger plus an Alarmo state check; it could be a power cut |
| T3 | `binary_sensor.raspberry_pi_power_status` on | Undervoltage, the Pi's PSU |
| T4 | Z2M bridge offline for more than 5 min, or **`permit_join` left on for more than 15 min** | An open network invites rogue devices |
| T5 | A sensor in the active Alarmo mode goes `unavailable` (battery, mesh) | Alarmo can refuse to arm, or warn |
| T6 | Daily HA backup missing, or the backup event shows a failure | Partly covered by the Phase 9 Kuma push monitor |

### 4.3 Away and vacation behaviour (no notification)

- **Presence simulation** in vacation mode: living room and kitchen lights on from sunset to about
  23:00, at randomised times (±20 min). The TV backlight on for 1–2 h. Blinds follow the normal
  schedule (that already works). Turn the Klarta and Dyson off.
- **Arming check:** when the last person leaves, report what is still on or open: lights, AC, the
  windows that the TRVs flag, and later the door. The "last leaves" automation already turns things
  off; this adds a single "left on / open" line.

### 4.4 HA itself (time-sensitive)

| # | Trigger | Notes |
|---|---|---|
| H1 | **Failed login** (a `persistent_notification` "Login attempt or request with invalid authentication") | Enable IP ban: login attempts threshold of about 5. Proxied clients come through Caddy with X-Forwarded-For, so the real IP is banned. |
| H2 | A new HA user, a new long-lived token, or a new mobile app device registered | Event `user_added`, plus a `mobile_app` config entry being created |
| H3 | A new Zigbee device joined (`device_registry_updated` → create, from mqtt) | Pairs with T4 |
| H4 | A new HomeKit pairing on the HASS Bridge | Not directly an event; watch the `homekit` entry options and logs. Low priority. |

### 4.5 Information (no push; digest or dashboard)

- **Security digest** at 18:00, appended to the existing maintenance digest. It covers Frigate
  alerts today, any Alarmo triggers, the sensors bypassed, and sensors with low battery or
  unavailable.
- A **dashboard "Security" section**: Alarmo panel, last Frigate snapshot (Advanced Camera Card),
  motion timeline (logbook card for the Hue motion sensors, camera and buttons), people with last
  change, and the camera FPS.
- An **arrival note**: when one person is away and the other arrives home, a passive notification
  "Kinga arrived, 17:42" with the camera snapshot if there is one. Optional.

---

## 4b. What was built with Alarmo (2026-12-02)

Alarmo v1.10.20 (Marketplace `nielsfaber/alarmo`) plus `alarmo-card`. Its config lives in HA `.storage/alarmo` (in the
backups, not in this repo), so it is recorded here:

| Setting | Value |
|---|---|
| Entity | `alarm_control_panel.alarmo` (area "Alarmo", one area for the flat) |
| Codes | none for arm, disarm or mode change. Arm/disarm from Apple Home (HomeKit bridge exposes it as a Security System) and the HA app |
| Modes | `armed_away`, `armed_vacation`, `armed_night`: exit 0 s, entry 45 s, trigger time 600 s. `armed_home` disabled |
| Sensors | `binary_sensor.security_hallway_motion_no_dreame` (motion, away/vacation/night, **uses the entry delay**). `binary_sensor.security_bedroom_motion_no_dreame` (motion, away/vacation, instant) |

The Dreame-filtered sensors are template helpers: the Hue motion sensor is `on` **and** the X40 is
`docked`/`idle`/`unavailable`/`unknown` **and** it has not changed state for 5 min. (The removed `frigate_motion_away` used the same rule.)

| Automation | Does |
|---|---|
| `security_arm_disarm` | Nobody home 5 min → `armed_away`; 36 h → `armed_vacation` (both from `sensor.house_empty_hours`, re-checked 2 min after an HA start; not while someone is < 500 m heading home). Disarm on arrival, when someone is < 500 m and `towards` (Proximity; arrival grace that beats the 45 s entry delay), or on the push's **Disarm** action (`ALARMO_DISARM`). |
| `security_extra_triggers` | While armed away/vacation: a Frigate person that has moved (`frigate/events` `position_changes` ≥ 1), Frigate review alert with glass/shatter/smash/breaking audio, any Hue button/dimmer press, or the TV / Apple TV / JBL turning on with no HA user/parent context → `alarm_trigger`. |
| `security_alarm_response` | `pending` → time-sensitive push with Disarm. `triggered` → **critical** push to both phones (Disarm button, live camera), all Hue rooms 100 %, Govee bars red, JBL at 60 % with a TTS warning. Second critical push after 3 min if still triggered. |
| (restore) | `security_alarm_response` also snapshots the lights and the JBL when the alarm fires (`scene.alarm_restore`), and restores them on `triggered → disarmed`. |
| `security_tamper_health` | Time-sensitive to Mateusz: Z2M permit join open 15 min (T4), HA failed login (`http-login` notification, H1), any new device registered (H3), except ztm_warsaw devices (the tram integration re-creates its per-line vehicle device every morning). |

Dashboard: Home → "Security" section (alarmo-card plus a 48 h security logbook).

**Walk test 2026-12-02** (Mateusz only, one person home): armed by hand, Hue button → critical push, lights 100 %,
Govee red, disarm from Apple Home. All worked, except: the JBL only chimed, because IoT → HA TCP 80 was blocked.
Fixed with `IoT-JBL-cast-to-HA-allow` (`network/unifi/notes.md`), and the TTS was re-tested OK. Lights did not
restore on disarm, so restore-on-disarm was added. The Disarm button is in the push (long-press to see it).

**Not built yet:**
- ntfy fallback channel (needs an ntfy topic/token: secret, user step)
- `armed_night` auto-arming (only manual for now, from Apple Home)
- camera-offline critical when armed (`frigate_camera_offline_away` is still time-sensitive)
- I6 temperature-drop heuristic (heating already pauses on it, but there is no alarm)
- IP ban (HA UI → Network → HTTP: login attempts threshold, user step)
- vacation presence simulation
- the hardware in section 5

## 5. Hardware worth adding (by value per złoty)

All of these are Zigbee via Z2M, and they benefit from the router plan (HA.1).

| Priority | Device | Covers |
|---|---|---|
| 1 | **Door contact on the entrance door**: Aqara MCCGQ11LM or P2 (MCCGQ12LM, Thread) or Sonoff SNZB-04P | I7, arming check, entry delay. The single most valuable sensor. |
| 2 | **Siren**: Heiman HS2WD-E, Frient SIRZB-110, or a smoke detector with a built-in siren | Deterrence; at the moment nothing makes a sound |
| 3 | **Zigbee smoke detector**: Heiman HS1SA or Frient SMSZB-120 (with siren) | S2. The Frient also gives a siren endpoint. |
| 4 | **Water leak** ×2–3: Aqara SJCGQ11LM | S3 |
| 5 | **Vibration** sensors on the balcony door and the ground-accessible windows: Aqara DJT11LM | Glass break and tampering in rooms where the camera mic can't hear |
| 6 | **mmWave presence**: Aqara FP1E (Zigbee) in the living room | Can be tuned to ignore a low-moving robot. Better than PIR for "someone is here". |
| 7 | Contact sensors on the balcony door and windows | Window-left-open check when leaving; replaces the TRV heuristic |

A Ring, Yale or Nuki-style **smart lock** would give "door unlocked / jammed / by whom". That's a
bigger decision; skip it for now.

---

## 6. Suggested order

1. ~~Turn on **Critical Alerts** for the HA app on both iPhones~~ (done 2026-12-01). Still to do:
   set up an ntfy topic for HA as the fallback channel.
2. **Alarmo** with auto-arm and auto-disarm from presence, plus the arrival grace period. Expose it
   to the HomeKit bridge.
3. ~~Frigate alert critical when away, quiet when home; camera audio on~~ (done 2026-12-02 on
   `zone.home`). Remaining: swap the conditions to the Alarmo state.
4. I1–I5 (camera, glass, Hue motion with the Dreame exclusion, buttons, TV) and the
   trigger→response script (section 3).
5. T1 camera-offline, T4 permit_join, H1 failed login / IP ban, and the security digest.
6. Buy the door contact and siren, then add I7 and the siren to the response.
7. Vacation presence simulation and the I6 temperature-drop heuristic (tune them over a winter week).

## 7. Testing (when built)

- Arm away manually from Apple Home with both of you at home, then walk past the hallway sensor.
  Expect a critical push on both phones, ntfy, lights to 100 %, and JBL TTS. Then disarm with the
  push button.
- Glass: play a glass-breaking clip from a phone next to the camera. Check that the Frigate audio
  event arrives and its score clears the threshold.
- Dreame: armed away, start a cleaning run. Expect **no** alert, and also check the 2 min after it
  docks.
- Arrival: come home with the alarm armed. Expect an auto-disarm before the hallway entry delay
  runs out. Repeat 3 times, because GPS lag varies.
- Camera unplugged: expect T1 within 2 min, and Kuma `frigate-camera-feed` down after about 3 min.
- Done 2026-12-02: person walk test (detection + review alert → HA). Not yet: a glass clip, and
  a real away alert on the phones.
