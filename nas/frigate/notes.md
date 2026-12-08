# Frigate NVR (NAS)

TrueNAS **catalogue app** `frigate` (train `community`, app 0.18.3), the NVR and object
detector for the UniFi **G5 Flex**. It replaces UniFi Protect on the UDR: the goal
(followup HA.15, net.5) is to take Protect and its camera off the 2 GB UDR, which ran
at around 87 % memory. Home Assistant is the client (Frigate integration + MQTT).

UI: `https://frigate.mati-lab.online` (Authelia 2FA, then Frigate's own login). LAN/VPN only.

## Layout

| What | Where |
|---|---|
| Web/API (authenticated, plain HTTP, TLS off in config) | host `30193` → container `8971` |
| Unauthenticated port 5000, RTSP restream, WebRTC, go2rtc API | **not published** (`bind_mode: ""`) |
| Config + DB + model cache | `/mnt/fast/databases/frigate` → `/config` (root-owned; Frigate runs as root) |
| Recordings, clips, snapshots | `/mnt/bulk/frigate` → `/media/frigate` (recordsize 1M, quota 1 TiB, so Frigate's own low-space cleanup kicks in before the pool fills) |
| Cache | tmpfs 1 GB; `/dev/shm` 256 MB |
| iGPU (VAAPI decode) | `/dev/dri/renderD128`, `LIBVA_DRIVER_NAME=radeonsi` |
| Secrets | `/home/truenas_admin/.deploy/frigate-secrets/values.conf`, see `../secrets-inventory.md` → Frigate |

Logs: no Docker socket for `truenas_admin`, so read them from Loki:
`{host="nas",container="ix-frigate-frigate-1"}`.

## Detection

- **OpenVINO on the CPU** (Ryzen 7 5825U). OpenVINO's GPU device is Intel-only, so the
  Radeon iGPU only does video decode.
- Model: **YOLOv9-s at 320×320** (`/config/model_cache/yolov9-s-320.onnx`, labelmap
  `coco-80`). Built on the dev PC with `model-export/Dockerfile`:
  `docker build nas/frigate/model-export --build-arg MODEL_SIZE=s --build-arg IMG_SIZE=320 --output <dir>`,
  then shipped with `MODEL=<dir>/yolov9-s-320.onnx nas/frigate/deploy.sh config`.
- Untried: the `-rocm` image on the iGPU (gfx90c has no documented HSA override; YOLO-NAS
  runs poorly on iGPUs per the docs).

## Deploy / update

`app-config.json` is the full app values (secrets as `__FROM_PM__<label>`),
`config.yml` is Frigate's config. `deploy.sh` stages both and runs `apply.sh` as root
through the temp-cron channel (same as Vaultwarden):

```bash
nas/frigate/deploy.sh create    # first time
nas/frigate/deploy.sh update    # app-config.json changed (app.update, full values)
nas/frigate/deploy.sh config    # config.yml (and/or MODEL=...) changed → install + app.redeploy
```

Frigate's UI config editor writes the same `config.yml`; copy UI edits back into the repo.
Secrets in `config.yml` are only `{FRIGATE_*}` env references.

## Camera source: UniFi Protect as a relay

**The G5 Flex cannot stream without Protect.** Tested 2026-12-01 on firmware
`UVC.v5.5.51`: after removing it from Protect (factory reset, `ubnt`/`ubnt` works)
the camera reports `features.rtsp: 0`, has no `nvr` block in `/api/1.1/settings`, and
silently ignores `PUT {"nvr":{"standaloneEnabled":1}}` (200, no change). The standalone
screen in its web UI is legacy code that only shows up on G3-generation cameras. Don't try again.

So Protect stays installed on the UDR **only as a relay**:

- Camera adopted in Protect, on Cameras VLAN 40 `192.168.40.243`.
- RTSPS streams created through the Protect integration API
  (`POST /proxy/protect/integration/v1/cameras/<id>/rtsps-stream`
  `{"qualities":["high","medium"]}`). Their aliases are bearer tokens, so they live in
  `values.conf` → `FRIGATE_PROTECT_ALIAS_HIGH/_MEDIUM`.
- go2rtc pulls `rtspx://192.168.1.1:7441/<alias>` (RTSPS, no cert verification):
  high (2688×1512) → record + audio; medium (1280×720) → detect at 5 fps.
- Protect OSD overlays (logo/name/date) off via `PATCH …/cameras/<id>` `osdSettings` (2026-12-01).
- **Protect recording: Never, smart detections off, Protect notifications off** (UI only: the
  integration API has no recording setting). Protect doesn't record or detect; it only relays.
- Fully freeing the UDR means a non-UniFi ONVIF/RTSP camera (followup HA.17).

Measured 2026-12-01: OpenVINO YOLOv9-s inference about 25 ms/frame on the CPU; VAAPI decode
on the Radeon at about 1 % GPU.

## Detection scope (indoor camera)

- **Placement (2026-12-02, re-aimed 2026-12-08):** high in the living-room corner. Wider view:
  sofa, hallway door at the back, kitchen and dining table on the right, balcony door with the
  Christmas tree on the right edge. Balcony curtain on the left. The TV is out of view now.
- **Motion masks:**
  - `curtains`: left edge, the curtain with blinking fairy lights.
  - `christmas_tree`: right, the tree with its blinking lights, in its final spot by the dining table (redrawn 2026-12-08 evening).
  - Remove `christmas_tree` after the holidays.
  - Coordinates are relative, on the 1280×720 detect frame. After any camera move, overlay them
    on a frame (HA `/api/camera_proxy/camera.g5_flex`) and redraw.
  - The corner plant and floor lamp need no object mask: still look-alikes never alert, because
    a person must move (see the alerts section).
- `person` `min_area: 3000` px. A person at the hallway door is about 12k px; this filters toys and pictures.
- Audio: room ambient is about −62 to −65 dBFS. Thresholds stay at the defaults (`min_volume`
  500) until real events show false positives or misses.

- Objects: `person` only. The Dreame robot isn't a COCO class, so it never becomes an object;
  it only makes *motion*, which HA filters out (below).
- Audio (camera mic): `glass`, `shatter`, `smash`, `breaking` (glass break), `smoke_detector`,
  `fire_alarm`, and `yell` (detection only). Review **alerts** = person + glass-break + smoke/fire.

## Home Assistant side

- Mosquitto app: login `frigate` added to the app options (`logins[]`).
- Frigate integration (HACS) → URL `http://192.168.1.65:30193`, user `homeassistant`,
  verify SSL off.
- **Away** = `zone.home` is `0` (both iPhones' person trackers away).
- `frigate_alert_notify` ("Kamera – alarm krytyczny"). Person: MQTT `frigate/events`, fires once
  per tracked object at the first update where it is a `person`, not `false_positive`, and
  `position_changes` ≥ 1 (it has moved). Audio: MQTT `frigate/reviews`, `type: new`, `severity: alert`
  with an audio label. **Why the move requirement (2026-12-06):** after sunset the camera is in IR
  night vision and the corner plant under the floor lamp scored as a still "person" (62–70 %) seconds
  after detection switched on, sending a critical push to both phones. Nothing moved; a burglar does.
  `security_extra_triggers` (Alarmo) uses the same rule. When away: person / glass break → **critical** push (sounds through
  silent mode / Focus) to both iPhones. Person alerts include the snapshot; audio alerts
  include the live camera. Smoke/fire alarm sounds → critical push **always**, even when home.
  Tap opens the clip. One-minute cooldown.
- ~~`frigate_motion_away`~~ (raw-motion critical push while away) was **removed 2026-12-04** after two
  false alerts on the first evening out (lights switching off, an unexplained 30 s pixel change).
  Motion clips are still recorded while away (`record.motion.days: 14`); real intrusions trip Alarmo
  via the Hue motion sensors, or via person/glass reviews.
- Critical alerts need iOS permission: HA Companion → Settings → Notifications → allow
  **Critical Alerts** (iOS asks on the first critical push).
- **Privacy** `frigate_privacy_home`: anyone home (`zone.home` > 0) → `switch.g5_flex_recordings`
  and `switch.g5_flex_detect` OFF; nobody home → ON. Audio stays on (smoke/fire). Frigate
  switches are runtime-only, so the automation also re-applies on `frigate/available: online`
  and HA start. Config defaults are ON, so between a Frigate restart and HA re-applying the
  state (about 10 s) it records.
- **Camera offline** `frigate_camera_offline_away`: `sensor.g5_flex_camera_fps_frigate` (an MQTT
  sensor on `frigate/stats` in `configuration.yaml`, `expire_after: 180`) below 1 fps for 2 min, or
  unavailable for 3 min, while away → time-sensitive push to **Mateusz only**.

Retention: motion 14 d, alerts 60 d, detections 14 d, snapshots 30 d (quality 85). Birdseye off.

**Alerts need recording on.** Frigate only creates review items (and therefore the
`frigate/reviews` MQTT messages the alert automation listens to) while recording is enabled.
Privacy mode turns recording off when someone is home, so nothing alerts then; it turns back on
when the house is empty. Verified 2026-12-02 with a walk test: person 0.90–0.93, review
`severity: alert` created, HA `sensor.g5_flex_review_status` = ALERT within 1 s. The push itself
was correctly blocked (`zone.home` = 1).

## Monitoring

| Where | What | Catches |
|---|---|---|
| Kuma `camera-g5-flex` (existing) | Ping `192.168.40.243` | camera down, `Infra-to-Cameras-allow` lost |
| Kuma `frigate` | HTTP `http://192.168.1.65:30193/api/version`, **accepted status 401** | Frigate down. 401 = nginx's auth subrequest reached the backend; a dead backend gives 502. Unauthenticated `/api/*` is always 401 on this port |
| Kuma `protect-rtsps-relay` | TCP port `192.168.1.1:7441` | Protect app stopped or uninstalled on the UDR (relay gone) |
| Kuma `frigate-camera-feed` | **Push**, heartbeat interval 180 s | No frames reaching Frigate, at any time: camera, relay, Frigate, MQTT or HA down. Pushed every minute by HA automation `frigate_feed_heartbeat` while `sensor.g5_flex_camera_fps_frigate` ≥ 1 |
| HA `frigate_camera_offline_away` | fps < 1 for 2 min while away | the same, as a phone push to Mateusz |
| Loki | `{host="nas",container="ix-frigate-frigate-1"}` | logs (ffmpeg/go2rtc errors) |

Push URL wiring: the token lives in HA `secrets.yaml` as `kuma_push_frigate_feed`
(`https://uptime-kuma.mati-lab.online/api/push/<token>?status=up&msg=OK`, a path that bypasses Authelia in
Caddy). It is used by `rest_command.kuma_push_frigate_feed` in `configuration.yaml`. After
changing the secret, **restart HA** (`rest_command` has no reload), then turn on
`automation.kamera_heartbeat_do_uptime_kuma_obraz_ok`. **Live since 2026-12-02** (Kuma monitor
created, HA push returns `{"ok":true}`). The `frigate` and `protect-rtsps-relay` Kuma monitors are
still for the user to create.

## Upgrades

TrueNAS catalogue app, so upgrades are manual (Apps → frigate → Upgrade). Before a Frigate
**minor** jump (0.18 → 0.19), read the release notes for config migrations: Frigate rewrites
`config.yml` in place on upgrade, so diff it against the repo afterwards with
`scp truenas_admin@192.168.1.65:/mnt/fast/databases/frigate/config.yml -`
(root-owned 644, readable). Re-check masks, `record.*` and `audio.*` keys, and that the
OpenVINO model still loads (look for `Loading OpenVINO model` in Loki).
