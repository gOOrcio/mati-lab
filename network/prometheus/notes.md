# Prometheus (network Pi)

`prom/prometheus`, config `prometheus.yml`, alert rules `rules/*.yml`, data in the Docker volume
`prometheus_prometheus-data` (on the SSD, `/mnt/nvme/docker/volumes`). Deploy: `cd network && make deploy-prometheus`.
Validate first: `bash network/scripts/check-configs.sh` (promtool).

## Retention

`--storage.tsdb.retention.time=400d` and `--storage.tsdb.retention.size=30GB`, whichever is hit first (since
2026-12-05; was the 15 d default). Applies to every job. Raised for the Home Assistant statistics dashboard; before
that the whole TSDB was ~0.9 GB for 15 days.

## Home Assistant scrape (job `home-assistant`)

HA's `prometheus:` integration (`ha/config/configuration.yaml`, a few noisy domains excluded) at
`http://192.168.1.155/api/prometheus`, about 3k series kept (HA's `*_created` gauges are dropped by `metric_relabel_configs`). Bearer token from
`/opt/prometheus-secrets/ha_token` on the Pi, bind-mounted read-only to `/etc/prometheus/secrets/ha_token`.
The file is outside the repo, so `git clean` in deploys never touches it. Row in `nas/secrets-inventory.md`.

**The file must exist before the container is (re)created:** if a bind-mount source is missing, Docker creates
an empty *directory* in its place. Write or rotate the token by running these lines one by one on the Pi in a
real terminal (not via Claude's `!`; `read -rs` needs stdin):

    sudo install -d -m 0755 /opt/prometheus-secrets
    read -rs T
    printf '%s' "$T" | sudo tee /opt/prometheus-secrets/ha_token >/dev/null; unset T
    sudo chown 65534:65534 /opt/prometheus-secrets/ha_token && sudo chmod 0400 /opt/prometheus-secrets/ha_token

Prometheus reads `credentials_file` on every scrape, so a rotated token needs no restart. Check:
Prometheus → Status → Targets → `home-assistant` is UP.

**Counters and HA restarts:** every HA restart resets each `automation_triggered_count_total` to 1 (not 0), so
plain `increase()` would count each restart as one trigger. Dashboard queries use
`increase(x[w]) - resets(x[w])` (clamped at 0). **Unavailable entities:** HA keeps exporting the last value while an
entity is unavailable, so "hours on" panels multiply by `homeassistant_entity_available` (unavailable = off).

Metric names follow HA's scheme `homeassistant_<domain>_<device_class/unit>` with `entity` and `friendly_name`
labels. Not exported: `media_player` and `cover` states (only availability and state-change counts), and Zigbee
LQI (the Z2M linkquality sensors are not enabled in HA). Dashboard: Grafana "Home Assistant" (uid
`home-assistant`), snapshot `network/grafana/dashboards/home-assistant.json`.

**Per-day bars:** Grafana puts 1-day steps on UTC midnight, and a `[1d]` window ends at its step. So per-day
queries are wrapped in `last_over_time((…)[1m:1m] offset -1d)`, which makes the bar labelled "Dec 5" hold Dec 5
(a UTC day, 01:00–01:00 Polish time). "Hours" panels sum minutes (`sum_over_time(…[1d:1m]) / 60`), so today's bar
shows hours so far rather than a full-day projection. Arm and session counts use rising edges
(`clamp_min(x - x offset 1m, 0)`), so an overnight arm counts once.
