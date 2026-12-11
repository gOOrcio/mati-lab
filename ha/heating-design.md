# Heating design: W600 thermostats + Aqara T1 + Daikin boost

Status: **all of it live 2026-12-02** (Better Thermostat + engine steps 2–7). Tuning follows from the charts. The gate in section 2 was run and the decision is Better Thermostat.

## 1. Decisions

| Topic | Decision |
|---|---|
| Who decides what | **HA sends the setpoints.** It sends exact °C per room on every change, from helpers editable on the dashboard. Scheduler is optional; plain automations are fine where they can do more. |
| Regulation input | **Better Thermostat** (decided 2026-12-02 after the gate test and research, section 2) |
| Billing | Metered (heat meters / allocators), so setbacks are worth it |
| Rhythm | Mostly working from home; presence handles the days out |
| Away | Tiered, with pre-heat when heading home (section 5) |
| Windows | Drop in the T1 temperature (section 6); the valves' built-in detection goes off |
| Manual change (knob / Apple Home) | Wins **until the next scheduled block** |
| Daikin AC | **Boost only**, and only when outdoor ≥ **+3 °C** (no condensate/base-pan heater outside) |

## 2. Gate result: Better Thermostat, not the W600 external input

**Research (2026-12-02):**
- The W600 external temperature input is **unreliable on firmware `0.0.0_2848`**, which all four of ours run.
  [Z2M #33267](https://github.com/Koenkk/zigbee2mqtt/issues/33267) (open) reports that the display shows the
  external value while the valve keeps regulating on the internal probe.
- The 2848 arming fix ([ZHC PR #13244](https://github.com/Koenkk/zigbee-herdsman-converters/pull/13244), merged
  Sep 2026) helped some users, not all. Aqara said "looking into it" on 2026-10-28, with no fix date.
- The valve **is proportional** (0–100 %, a PI controller per Aqara), not binary. But `position` reporting is unreliable:
  values over 100 % have been seen, it does not always update on its own, and it can lag what the radiator does.
  Use it only as a rough indicator.
- `local_temperature_calibration` sync is the common workaround. It is limited to ±5 °C, and frequent writes may
  wear the flash.

**Bedroom test (2026-12-02, 09:27–10:00):**
- The first `external_temperature_input` write was rejected because it was sent before `sensor: external` had applied.
  Send the mode, then the value, a few seconds apart.
- With 20.7–20.8 fed in (setpoint 22), the valve reported 0 % / idle for about 15 min. It then reported about 20 %
  heating, while the radiator stayed hot the whole time.
- So the result is inconclusive, and the reported position did not match what the radiator was doing.

**Decision:** Better Thermostat for all rooms. All four W600s are back on `sensor: internal`, with
`local_temperature_calibration: 0` and `window_detection: OFF`. Retest the external input on one valve if Aqara
ships a fixed firmware.

### Better Thermostat setup (live 2026-12-02, BT 2.0.0)

| BT entity | TRVs | Room sensor | Window flag |
|---|---|---|---|
| `climate.living_room_heating` | living_room_thermostat_left + _right | `sensor.living_room_sensor_temperature` (+ humidity) | `input_boolean.heat_living_room_window_open` |
| `climate.bedroom_heating` | bedroom_thermostat | `sensor.bedroom_sensor_temperature` (+ humidity) | `input_boolean.heat_bedroom_window_open` |
| `climate.bathroom_heating` | bathroom_thermostat | `sensor.bathroom_sensor_temperature` (+ humidity) | `input_boolean.heat_bathroom_window_open` |

Common settings:
- outdoor sensor = the Daikin outdoor unit, with `off_temperature` 18 (BT turns heating off above 18 °C outside)
- `tolerance` 0.3
- `target_temp_step` 0.5, no BT presets
- window delays 0, because our T1-drop logic does the debouncing
- per TRV: `calibration: target_temp_based`, which shifts the TRV setpoint, so no calibration writes and no flash wear
- `calibration_mode: heating_power_calibration` (the BT 2.0 default, which learns heating power)
- `protect_overheating` on

Expect the raw TRV setpoints to look odd, for example 27–28 when heating hard, or 5–8.5 to close.

**Everything sets the BT entities, never the raw `climate.*_thermostat`.** That covers the engine, Apple Home and
the dashboard. The HomeKit bridge exposes the three `climate.*_heating` entities instead of the four raw TRVs. In the
Home app they are new accessories ("Bathroom Heating", etc.) and need rooms assigned once.

The window flags are plain helpers for now. Section 6 automations will set them.

## 3. Per-room targets (helpers, °C)

| Room | Comfort | Setback | Time windows |
|---|---|---|---|
| Living room (L + R, always the same setpoint) | **22** | **18** | 22 from 07:30, 18 from 22:30 |
| Bedroom (inverted: warm at night) | **21** (night) | **18** (day) | 21 by 20:00, so start ~19:00; 18 from 08:30 |
| Bathroom | **24** | **21** | 24 for 19:30–21:30 (used 20–21 ~90 %), so start **18:00** (was 19:15, too late, see section 11); 21 otherwise |
| All, away tier 2 | 18 | | |
| All, vacation | 14 | | |

Helpers: `input_number.heat_<room>_comfort`, `_setback`, plus `input_number.heat_away`, `heat_vacation`,
`heat_away_short_delta` (1.5). Times: `input_datetime.heat_<room>_comfort_start` and `_end`, so they can be edited
on the dashboard without editing automations. The pre-heat lead (~60 min bedroom, ~45 min bathroom) is a helper too.
Once a week of data exists, it gets tuned from the measured warm-up rate.

## 4. Engine: one "compute + apply" automation

Rather than many small time-based automations:

- A **template sensor per room**, `sensor.heat_target_<room>`. It computes the wanted setpoint from mode +
  time windows + window-open + manual-override state.
- **One apply automation** sends `climate.set_temperature` **to the BT entity** when a target changes, **only if** it differs from the
  valve's current setpoint by ≥ 0.5, plus a resend every hour. This keeps Zigbee traffic and battery use low.
- Mode helper `input_select.heat_mode`: `auto` / `away_short` / `away` / `vacation` / `off`, set by presence logic or
  by hand from the dashboard and Apple Home. In Apple Home it can appear as switches on the HomeKit bridge.

### Manual override = until the next block

If a valve's setpoint changes and the context is **not** the apply automation, set
`input_boolean.heat_<room>_override` on. The room target then holds the manual value. The override is cleared at the
next comfort↔setback boundary for that room, or on any mode change (away, vacation).

## 5. Presence: tiered away

| Condition | Mode |
|---|---|
| `sensor.house_empty_hours` ≥ 0.5 | `away_short` (each room's normal target **−1.5 °C**) |
| `sensor.house_empty_hours` ≥ 3 | `away` (all rooms **18**) |
| `sensor.house_empty_hours` ≥ 36 | `vacation` (all rooms **14**) |
| First person home, someone **enters the 30 km Near home zone** from outside, or `heat_return_at` − 3 h | back to `auto` (pre-heat) |

- Needs the **Proximity** integration (zone Home, both persons, tolerance about 50 m).
- **Changed 2026-12-11:** the original 12 km + Proximity `approaching` pre-heat was dropped (noisy direction,
  only ~15–25 min gain in town). In-town returns recover after arrival (AC boost, section 7, helps); trip returns
  pre-heat on Near home zone entry or 3 h before the manual "returning at" `input_datetime.heat_return_at`.

## 6. Windows: T1 drop

- Per room: if the T1 drops **≥ 1.0 °C in 5 min** (derivative or a statistics `change` sensor) while heating, set
  `input_boolean.heat_<room>_window` on. The room target becomes **anti-freeze (5)**, so the valve closes.
- Back to normal when the T1 recovers by 0.5 °C or after 20 min, whichever comes first.
- The W600 built-in `window_detection` is set **off** on all four, so the two methods don't fight. Today it is on for
  living room L/R and the bathroom, and off for the bedroom.
- Bathroom caveat: showers *raise* the temperature and humidity, so no false positives in that direction. Opening the
  window after a shower is exactly the case to catch.

## 7. Daikin AC boost

Rooms: **living room** (`climate.salon`) and **bedroom** (`climate.sypialnia`). The office (`climate.gabinet`)
has no radiator thermostat, so it stays out of this; it could get its own AC-only schedule later.

- **On** when all of these hold:
  - room T1 is **≥ 2.0 °C below target**
  - outdoor temperature (`sensor.living_room_salon_climatecontrol_outdoor_temperature`) **≥ +3 °C**
  - someone is home or the flat is in pre-heat
  - it is not night in the bedroom (noise; decide when building)
- AC set to heat at the room target, fan auto.
- **Off** when the T1 reaches target −0.5, when the outdoor temperature drops below +3 °C (hard stop), or after 90 min
  at most.
- Never in `away` or `vacation`, and never while the room's window flag is on.

## 8. Device configuration (all four W600s)

| Setting | Value | Why |
|---|---|---|
| `system_mode` | heat | HA drives the setpoints; no on-device `auto` schedule |
| `sensor` | internal | BT handles the room sensor (section 2) |
| `local_temperature_calibration` | 0 | BT target-temp mode compensates; set 2026-12-02 |
| `window_detection` | off | HA T1-drop logic instead |
| `child_lock` | off | Nobody to lock it against |
| `anti_freeze_temperature` | 5 | Default; floor for the window-open action |
| `temperature_control_abnormal_notification` | **off** | Z2M's `valve_alarm` mirrors this alert. With Better Thermostat it false-alarms: BT sets 5 °C to close the valve, and the TRV reports "abnormal" when the room stays far above that (bathroom, 2026-12-02 11:06). |
| Weekly schedule on the device | cleared | Avoids a hidden second schedule |
| Calibration | run `calibrate` once per valve after rollout | Valve stroke learning |

## 9. Monitoring

Added to the 18:00 maintenance digest:
- any `external_temperature_problem`
- any valve `valve_alarm`
- a room more than 2 °C below target for over 2 h while the mode is `auto`
- a W600 not seen for over 2 h (mesh)

Dashboard "Climate" view: per room, target vs T1 vs valve `position` over 24 h. That is the data for tuning the
pre-heat leads.

## 10. Build order

1. ~~Gate test (section 2)~~ → done; Better Thermostat live for all three rooms.
2. ~~Helpers + target template sensors + apply automation~~ → **live 2026-12-02**:
   - Helpers: `input_number.heat_<room>_{comfort,setback}`, `input_datetime.heat_<room>_comfort_{start,end}`
     (the pre-heat lead is folded into the start time: bedroom 19:00, bathroom 19:15),
     `input_number.heat_{away,vacation,away_short_delta}` and `input_select.heat_mode` (auto/away_short/away/vacation/off).
   - Template helpers `sensor.heat_target_<room>`.
   - Automation `heating_apply_targets` sends targets to `climate.<room>_heating` on a room's target change, on a mode
     change and on HA start. It sends only when the difference is ≥ 0.5, and has no hourly resend, so a manual change
     holds until that room's next block (the section 4 override requirement is met without extra helpers).
   - The three draft heating automations are deleted.
   - Dashboard: "Heating schedule" section on the Climate view.
3. ~~Override detection~~ → not needed; the apply automation only sends on block changes (see step 2).
4. ~~Presence tiers + Proximity~~ → **live**:
   - Proximity integration (zone Home, both persons, tolerance 50 m) gives
     `sensor.home_<person>_{distance,direction_of_travel}`.
   - Automation `heating_presence_mode`: away_short after 30 min, away after 3 h, vacation after 36 h. Back to auto on
     arrival, on Near home (30 km) zone entry, or 3 h before `input_datetime.heat_return_at` (12 km `towards` logic
     removed 2026-12-11). Manual Alarmo `armed_vacation` → vacation at once.
   - It never touches mode `off`. Proximity sensors are still used by the alarm's 500 m arrival disarm.
5. ~~Window T1-drop~~ → **live**:
   - Statistics helpers `sensor.heat_<room>_temp_change_5min` (characteristic `change`, max age 5 min).
   - Automation `heating_window_t1_drop`: change < −1.0 sets `input_boolean.heat_<room>_window_open`, and BT turns the
     room off. The flag clears when T1 is back to the trigger value +0.5 or after 20 min.
   - Logbook entries are named "Heating".
6. ~~AC boost~~ → **live**: automation `heating_ac_boost`, every 5 min, for the living room (`climate.salon`) and the
   bedroom (`climate.sypialnia`).
   - Start when all hold: T1 ≤ target − 2, outdoor ≥ +3, mode auto, window closed, AC currently off (a manually used AC
     is never touched), and for the bedroom not 22:00–08:00.
   - Stop (only ACs it started, tracked by `input_boolean.heat_<room>_ac_boost`) at T1 ≥ target − 0.5, outdoor < +3,
     window open, mode change, bedroom night, or after 90 min.
   - The AC setpoint is the room target, at least the unit's min (18 for Sypialnia).
7. ~~Device config, monitoring, dashboard~~ → **live**:
   - All W600s: child lock off, anti-freeze 5, `temperature_control_abnormal_notification` **OFF** (it false-alarmed under
     BT, see section 8). The calibrate button was
     not run, because they already report `calibrated: ready`.
   - Automation `heating_health_alert` sends a time-sensitive push to Mateusz when a W600 or BT entity is unavailable
     for 30 min, or a room ≥ 2 °C below target for 2 h (mode auto, window closed).
   - Dashboard Climate view, section "Heating – live": mode, return-at, proximity, window and boost flags, outdoor
     temperature, and per-room 24 h charts of target vs T1 vs valve position.

### Open / tune later

- Pre-heat leads: bedroom 19:00 is fine (21 reached in 24–45 min); bathroom moved to 18:00 on 2026-12-05.
- Zone-entry pre-heat on trip returns: watch the Heating logbook (`back to auto (near_zone)`).
- Window detection is replaced by contact sensors once bought (section 11).
- The bathroom T1 sits in a humid room. Check showers don't cause odd drops.
- Daikin Salon has shown cloud-offline spells (HA.7). The boost simply won't start then.

## 11. Audit after 3 days (2026-12-02 → 12-05)

Measured from HA history (target vs T1 vs BT `hvac_action`, outdoor −3…+3 °C):

| Room | Comfort reached after block start | Held during comfort | Setback actually reached? | Radiator duty |
|---|---|---|---|---|
| Living room (22 from 07:30) | 30–90 min (from 21.3–21.6) | 21.5–22.5 | **No**: overnight min 21.3 at target 18 | 0–16 % of the day, 59 % in a morning catch-up |
| Bedroom (21 from 19:00) | 24–45 min | 20.5–21.5 | **No**: day 20–21.3 at target 18 | 8–15 % at night |
| Bathroom (24 from 19:15) | **24 / 81 / 121 min** (~0.7 °C/h, 75 % duty) | 23–24 | **No**: ≥ 22.5 at target 21 | 22–75 % in the window |

Findings:
- **Comfort works**: Better Thermostat holds about ±0.5 °C. The flat holds heat (neighbours, insulation), so setbacks
  and the away tiers save little. The real cost lever is the comfort value itself. The user is happy with 22 / 21 and
  will change them themselves if needed.
- **Bathroom too slow** → start 18:00 (`input_datetime.heat_bathroom_comfort_start`) so 24 is there for 19:30–21:30.
- **Presence tiers never fired** on 2026-12-04 (out 18:07–19:51): the Onecta update restarted HA at 18:21, and a
  `for: 30 min` trigger does not survive a restart. Same weakness in alarm arming (`for: 5 min`, 36 h) and in rules
  using `zone.home.last_changed` (Dreame 20 h, presence sim 3 h), which a restart also resets. **Fixed**: restart-proof
  `input_datetime.house_empty_since` / `house_occupied_since` + `sensor.house_empty_hours` (see `ha/notes.md`).
- **Window detection is blind**: the T1s report every 20–30 min (median), so "−1 °C in 5 min" can never be seen.
  0 events (and the flat isn't aired in winter). Kept as a harmless placeholder until Zigbee contact sensors replace it
  (followup HA.22).
- **AC boost never ran**: outdoor stayed below the +3 °C gate, and no room was ever 2 °C under target. It's a
  shoulder-season feature, so nothing to change.
