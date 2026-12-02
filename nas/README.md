# NAS-side state (AOOSTAR / TrueNAS Scale 25.10 Goldeye)

The NAS lives at `192.168.1.65` (`nas.mati-lab.online`). It runs TrueNAS
Scale and hosts apps via the official catalog. Unlike `compute/` and
`network/` in this repo, NAS apps are **not** managed by Ansible or Docker
Compose — TrueNAS owns the container lifecycle. This directory holds
operational notes per app: what was deployed, where data lives, and where
backups end up.

## Apps deployed (Phase 2)

| App | URL | Data location | Notes |
|---|---|---|---|
| Jellyfin | `jellyfin.mati-lab.online` | `bulk/data/media` | AMD VAAPI hardware transcoding (renderD128 + h264 encode for browsers) |
| vpn-stack (Gluetun + qBittorrent + Prowlarr + FlareSolverr) | `qbit.mati-lab.online` + `prowlarr.mati-lab.online` (FlareSolverr LAN-only :30030) | `bulk/data/torrents` + `fast/databases/{qbittorrent-config,prowlarr/config}` + `fast/databases/vpn-stack/.env` | All four containers share Gluetun's network namespace and egress through ProtonVPN WireGuard (Switzerland). Killswitch ON. LAN + docker-bridge subnets bypass VPN. See [vpn-stack/notes.md](vpn-stack/notes.md); per-app: [qbittorrent/notes.md](qbittorrent/notes.md), [prowlarr/notes.md](prowlarr/notes.md), [flaresolverr/notes.md](flaresolverr/notes.md). |
| Sonarr | `sonarr.mati-lab.online` (LAN + Authelia 2FA) | `fast/databases/sonarr/config` | TV + anime; hardlink imports onto `bulk/data/media/{tv,anime}`. See [sonarr/notes.md](sonarr/notes.md) |
| Radarr | `radarr.mati-lab.online` (LAN + Authelia 2FA) | `fast/databases/radarr/config` | Movies; hardlink imports onto `bulk/data/media/movies`. See [radarr/notes.md](radarr/notes.md) |
| Bazarr | `bazarr.mati-lab.online` (LAN + Authelia 2FA) | `fast/databases/bazarr/config` | Subtitles for Sonarr + Radarr libraries. See [bazarr/notes.md](bazarr/notes.md) |
| Recyclarr | (cron-driven, no exposed UI) | `fast/databases/recyclarr/config.yml` | TRaSH-Guides quality sync into Sonarr/Radarr; weekly Sun 04:30 UTC. See [recyclarr/notes.md](recyclarr/notes.md) |
| Jellyseerr | `requests.mati-lab.online` (LAN + Tailscale/WireGuard, Jellyfin auth) | `fast/databases/jellyseerr/config` | Request portal backed by Jellyfin user DB. See [jellyseerr/notes.md](jellyseerr/notes.md) |
| Immich | deferred | `bulk/photos` + `fast/databases/immich-pgdata` | blocked on `pgvecto_upgrade`; Task 3 of Phase 2 plan |
| obsidian-couchdb | `obsidian.mati-lab.online` (LAN/VPN) | `bulk/obsidian-couchdb` + plain-file mirror at `bulk/obsidian-vault` | Phase 5; see [obsidian/notes.md](obsidian/notes.md) |
| qdrant | `qdrant.mati-lab.online` (LAN/VPN, Authelia) | `fast/qdrant-data` | Phase 6; vector store for RAG. See [qdrant/notes.md](qdrant/notes.md) |
| rag-watcher | (background daemon) | `/mnt/fast/databases/rag-watcher/.env` | Phase 6; tails `bulk/obsidian-vault`, embeds via LiteLLM, upserts to Qdrant. See [rag-watcher/notes.md](rag-watcher/notes.md) |
| alloy | (background daemon) | `/mnt/fast/databases/alloy/` | Ships every NAS container's logs to Loki on Pi (`192.168.1.252:3100`); replaced Promtail 2026-10-29. See [alloy/notes.md](alloy/notes.md) |
| Frigate | `frigate.mati-lab.online` (LAN/VPN, Authelia 2FA + Frigate login) | `fast/databases/frigate` (config, DB, model) + `bulk/frigate` (recordings, 1 TiB quota) | NVR for the G5 Flex via the Protect relay; OpenVINO CPU + YOLOv9-s, VAAPI decode; HA integration + away-mode alerts. See [frigate/notes.md](frigate/notes.md) |
| litellm-postgres | (sidecar to litellm; not exposed) | `/mnt/fast/databases/litellm-pgdata` | Phase 7; backs LiteLLM's virtual-keys store. See [litellm/notes.md](litellm/notes.md) "Architecture" |

Future phases will add: LiteLLM, OpenClaw, Gitea, CouchDB, file watcher
for code repos (Phase 6.2).

## Supporting pieces wired up in Phase 2

- **Caddy + Authelia** on the Pi front every NAS service at `*.mati-lab.online`.
  Jellyfin routes unauth'd (own login); qBittorrent sits behind Authelia 2FA
  with LAN-only reach.
- **Uptime Kuma** monitors `jellyfin` and `qbittorrent` (ntfy push on
  failure). Inventory in [network/uptime-kuma/monitors.md](../network/uptime-kuma/monitors.md).
- **ZFS snapshots** on `bulk/photos` (hourly+daily) and `bulk/data` (daily, 14d).
  Full policy in [snapshots.md](snapshots.md). `bulk/downloads` intentionally
  unprotected.
- **Prometheus + Grafana** pulling NAS metrics through a
  Netdata-Graphite-to-Prometheus bridge. Dashboard + pipeline in
  [monitoring.md](monitoring.md). Dashboard UID `truenas-nas-overview`.

## Backups

Snapshot tasks for Phase 2 datasets are configured (local rollback, same pool
— not disaster-proof). Logical backups (`pg_dump` for Postgres),
off-box replication (ZFS `send | receive`), and restore drills land in
**Phase 8**. Until then, assume: `bulk/photos` is safe against
human mistakes for 2 weeks hourly + 90 days daily; media is convenience-only;
downloads are throwaway; disaster scenarios (fire/theft/double-disk-death)
are not covered yet.

## Restore drill

Empty until Phase 8D. When drills run, procedures get documented per service
in the relevant `nas/<service>/notes.md`.

## File map

- `README.md` — this file (index + phase state)
- `snapshots.md` — ZFS snapshot policy, UI restore paths, manual operations
- `monitoring.md` — TrueNAS → Graphite → Prometheus → Grafana pipeline
- `qbittorrent/notes.md` — qBit install, storage mapping gotcha, privacy
  toggles, credential model
- `jellyfin/notes.md` — (to add when deeper notes are needed; see
  [docs/superpowers/plans/2026-04-17-phase-2-nas-media-stack.md](../docs/superpowers/plans/2026-04-17-phase-2-nas-media-stack.md)
  Task 2 for the install context)
