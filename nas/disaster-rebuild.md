# Disaster rebuild runbook

The honest doc. If the NAS is gone — fire, theft, dual-disk death,
ransomware that touches the array, accidental `zpool destroy`, etc. —
this is the sequence to come back up.

**Per the Phase-8 scope decision: there is no off-box copy.** Anything
not separately versioned (the `mati-lab` repo, GitHub-mirrored personal
repos, password manager) is **lost**. Don't pretend otherwise; the rest
of this document is honest about what survives and what doesn't.

## What survives (because it lives somewhere else)

| Asset | Where it survives | How it survives |
|---|---|---|
| `mati-lab` repo (this repo) | Gitea on NAS — *gone* if NAS is gone. **Fallback: GitHub push-mirror** at `github.com/<your-mirror>/mati-lab`. | Phase-4 mirror config |
| Personal repos (sentinel-trader, smart-resume, restorate, dietly-scraper, madrale, etc.) | GitHub mirrors per-repo | Phase-4 mirror config; `~/.git-mirrors-status` on dev box has the inventory |
| All long-lived secrets | Password manager | `nas/secrets-inventory.md` is the index — every PM label is `homelab/<service>/<role>` |
| Phase docs + plans | `docs/superpowers/plans/*.md` are gitignored — local on dev box only | Dev box is a separate machine; **also captured nightly to NAS via dev-PC restic backup** (`compute/dev_pc/backup/`) |
| Master plan (`docs/design/homelab-master-plan.md`) | Gitignored, dev-box-local | Same — separate machine + dev-PC restic |
| Memory entries | `~/.claude/projects/-home-gooral-Projects-mati-lab/memory/*.md` on dev box | Separate machine + dev-PC restic |
| Pi 4 Home Assistant (HAOS) | Daily encrypted HA backups on the NAS (`bulk/backups/homeassistant`, NFS mount `nas_backups`) + a local copy, 14-day retention | Key in PM `homelab/home-assistant/backup-encryption-key`; lost only if the NAS is also gone |

If the dev box dies in the same incident (apartment fire), your last
hope is: GitHub-mirrored repos + password manager (cloud-replicated).
Memory + master plan + plan docs are captured to the NAS via the
dev-PC restic job, but if the NAS is *also* gone in the same
incident, those are lost too. That's the off-box gap (followup 8.1)
— closing 8.1 with an off-box restic repo target would also fix the
dev-PC-and-NAS-both-gone scenario in one move.

## What's gone forever

| Asset | What's lost |
|---|---|
| Obsidian vault content | All notes since the last surviving Mac-client local copy. If your Mac is healthy, the vault IS on the Mac (LiveSync mirrors both ways). If both NAS and Mac are gone, vault is gone. |
| Immich photos | All photos. Hopefully also on phone(s) and a separate cloud (your call to make). |
| Jellyfin media | All media. Re-acquire from sources. |
| qBittorrent downloads in flight | Whatever was downloading. Re-add the .torrent. |
| vzdump archives | Last surviving VM snapshots. Phases 1–7 can rebuild VMs from Ansible/scratch; you lose VM state since whenever they were last redeployed from the playbooks. |
| OpenClaw pairing tokens / device approvals | Re-pair every device after rebuild. |
| Authelia user sessions, TOTP enrolments | Re-enrol TOTP on every account; existing browser sessions fail closed. |
| Gitea contents | Everything in Gitea. Push-mirrored repos restore from GitHub; non-mirrored content (issues, PRs, releases) is gone. |
| Qdrant vectors | Rebuildable from vault content via `make bulk-index` once vault is back. |

## Rebuild order (Phases 1 → 8)

Each phase has its own plan file (`docs/superpowers/plans/...`) and
operational notes (`nas/<service>/notes.md`, `compute/<thing>/notes.md`,
`network/<thing>/notes.md`). Follow them in original implementation
order; don't try to parallelise across phases.

### Pre-rebuild — recover the source of truth

```bash
# 1. Clone mati-lab from GitHub mirror
git clone git@github.com:<your-mirror>/mati-lab.git ~/Projects/mati-lab

# 2. Verify the secrets inventory exists
cat ~/Projects/mati-lab/nas/secrets-inventory.md   # confirms PM labels

# 3. Confirm password manager access — every secret in the inventory is
#    needed during rebuild. If PM is also gone, **stop and rotate every
#    upstream credential before continuing** (Cloudflare, providers,
#    GitHub, etc).
```

### Phase 1 — TrueNAS foundation

- Provision new NAS hardware (or reinstall TrueNAS Scale on existing).
- Recreate datasets per `docs/superpowers/plans/<phase-1>...md` and
  `nas/snapshots.md`.
- **Apply ZFS-native encryption from creation time** for every row
  marked `encrypt-on-rebuild` in the audit table. This is the moment
  you've been deferring; do it now.
- Restore Pi rsync target dataset (`bulk/backups/network-pi`) — if
  the new NAS is genuinely from-scratch, this starts empty and Pi
  rsyncs fresh.

### Phase 2 — Media + photo stack

- Redeploy via NAS catalog apps + the per-app notes.
- **Jellyfin / qBittorrent: re-acquire content.** No backup of media.
- Immich: deferred per the original plan; nothing to restore.

### Phase 2.r — *arr automation (Sonarr / Radarr / Prowlarr / Bazarr)

- Pre-req: `bulk/data` dataset exists (single dataset replacing the old
  `bulk/downloads` + `bulk/media` split — see `nas/snapshots.md`).
  Subdirs `torrents/{complete,incomplete}` and `media/{movies,tv,anime}`
  all owned `568:568` mode `0775`.
- Re-create the four Custom Apps from the committed payloads:
  ```bash
  for app in prowlarr sonarr radarr bazarr; do
    scp nas/$app/app-config.json truenas_admin@nas:/tmp/$app-app-config.json
    ssh truenas_admin@nas "midclt call -j app.create \"\$(cat /tmp/$app-app-config.json)\""
  done
  ```
- Restore latest config archive (the `arr-config-backup.sh` weekly bundle
  contains app-issued ZIPs — restore via each *arr's UI):
  ```bash
  # 1. Decrypt the bundle locally
  ssh truenas_admin@nas \
    'gpg -d --passphrase-file /mnt/bulk/backups/.secrets/dump-passphrase \
       /mnt/bulk/backups/arr/arr-<latest>.tar.gz.gpg \
     > /tmp/arr-bundle.tar.gz && tar -tzf /tmp/arr-bundle.tar.gz'
  # 2. The bundle contains: prowlarr.zip, sonarr.zip, radarr.zip,
  #    bazarr.zip, jellyseerr-config.tar.gz
  # 3. For each *arr ZIP, extract + place under
  #    /mnt/fast/databases/<app>/config/Backups/manual/, then in the app
  #    UI: System → Backup → Restore from File → upload the ZIP.
  # 4. For Jellyseerr, untar over /mnt/fast/databases/jellyseerr/config.
  ```
  Then restart each app: `midclt call -j app.stop <app>` + `app.start <app>`.
- API keys persist inside the SQLite DBs (Sonarr/Radarr/Prowlarr) and
  `config.yaml` (Bazarr). Prowlarr's `Apps → Sonarr/Radarr` entries
  persist. After restore, smoke-test by hitting each app's
  `/api/.../system/status` with the `X-Api-Key` from PM.
- Re-add Caddy vhosts (`network/caddy/Caddyfile` `@prowlarr` / `@sonarr`
  / `@radarr` / `@bazarr` blocks) and force-recreate Caddy.
- Indexers in Prowlarr come back from the restored DB; private trackers
  may need session-cookie refresh per `nas/prowlarr/notes.md`.
- **Media library data:** under `bulk/data/media/{movies,tv,anime}` —
  same accepted-risk bucket as the old `bulk/media` (no off-box backup,
  followup 8.1).

### Phase 2.r extras Phase 1 — Recyclarr / Jellyseerr

After the *arr stack itself is back:

1. **Recyclarr:**
   - `mkdir -p /mnt/fast/databases/recyclarr` and scp `nas/recyclarr/config.yml` into it (chown 568:568).
   - Re-stage `nas/backup-jobs/recyclarr-sync.sh` under `/mnt/bulk/backups/.scripts/` (sudo install).
   - Re-add `SONARR_API_KEY`, `RADARR_API_KEY`, `KUMA_URL_RECYCLARR_SYNC` to `/root/.backup-env`.
   - Register cron via `midclt cronjob.create` (Sun 04:30 UTC, root).
   - Run once manually; verify `WEB-1080p` / `HD Bluray + WEB` profiles + custom formats appear in Sonarr/Radarr UIs.
2. **Jellyseerr:**
   - `mkdir -p /mnt/fast/databases/jellyseerr/config`, chown 568:568.
   - `app.create jellyseerr` from `nas/jellyseerr/app-config.json`.
   - Restore latest `arr-config-backup.tar.gz.gpg` (it includes the `jellyseerr-config.tar.gz` inside).
   - `app.start jellyseerr`. Wiring (Jellyfin/Sonarr/Radarr) is in the restored DB; spot-check via `/api/v1/status` + a UI smoke test.
   - In Jellyseerr → Settings → Services → Radarr → ensure **"Tag Requests with Username"** is **disabled** (Radarr v6 rejects spaces in tag names — silent failure mode otherwise; see `nas/jellyseerr/notes.md`).
3. **Caddy `@jellyseerr` vhost** comes back via the `network/` deploy. No Authelia in front.
4. **PROWLARR_API_KEY + BAZARR_API_KEY** in `/root/.backup-env` are required by the post-2026-05-01 `arr-config-backup.sh` (it issues per-app API backups instead of tar-of-config).

### Phase 2.r — vpn-stack (Gluetun + qBittorrent + Prowlarr)

This stack supersedes the standalone qBittorrent (catalog) and
Prowlarr (Custom App) deploys.

1. **ProtonVPN credentials**:
   - Recover Proton account from PM (`homelab/protonvpn/account`).
   - Either restore the saved WireGuard config from PM
     (`homelab/protonvpn/wireguard-config-vpn-stack-nas`) OR generate
     a new one in Proton's UI (account.proton.me → VPN → WireGuard
     configuration → Create, name `vpn-stack-nas`, Switzerland P2P,
     NAT-PMP off).
   - Stage the private key on NAS:
     ```bash
     read -rs KEY && ssh -t truenas_admin@nas \
       'sudo install -m 0600 -o root -g root /dev/stdin /mnt/fast/databases/vpn-stack/.env <<<"WIREGUARD_PRIVATE_KEY=$KEY"'
     ```
2. **Restore qBittorrent state**:
   - `mkdir -p /mnt/fast/databases/qbittorrent-config` (568:568, 0775).
   - Restore from ZFS snapshot (`fast/databases` daily snapshot covers
     this dir) OR re-create from `nas/qbittorrent/notes.md` (admin
     password + privacy toggles documented).
3. **Restore Prowlarr state**:
   - `mkdir -p /mnt/fast/databases/prowlarr/config` (568:568, 0755).
   - Restore from latest `arr-config-backup` API ZIP (Prowlarr's
     `prowlarr.zip` inside the bundle).
4. **Deploy the stack**:
   ```bash
   scp nas/vpn-stack/app-config.json truenas_admin@nas:/tmp/vpn-stack-app-config.json
   ssh truenas_admin@nas 'midclt call -j app.create "$(cat /tmp/vpn-stack-app-config.json)"'
   ```
5. **Verify**:
   ```bash
   curl -fsS http://192.168.1.65:8000/v1/publicip/ip   # Swiss IP, NOT home IP
   curl -fsS -o /dev/null -w '%{http_code}\n' http://192.168.1.65:30024/   # qBit 200
   curl -fsS -o /dev/null -w '%{http_code}\n' http://192.168.1.65:30025/login   # Prowlarr 200
   ```
6. **Re-test indexer connections** in Prowlarr UI (gear icon on each
   indexer). Should return green; the UniFi DNS-MITM that broke this
   pre-VPN no longer applies because Gluetun resolves DNS inside the
   tunnel.
7. Caddy vhosts (`@qbittorrent`, `@prowlarr`) come back via the
   `network/` deploy — port mappings unchanged.

### Phase 3 — LLM stack (LiteLLM + OpenClaw + Hermes)

- Deploy LiteLLM Custom App per `nas/litellm/notes.md` install trace.
- Bring up the Postgres sidecar before LiteLLM (depends_on healthcheck
  enforces this).
- **Restore from `bulk/backups/litellm-pgdump/litellm-*.sql.gz.gpg`**
  IF the bulk pool is recoverable (this whole document is about the
  case where it isn't). If not, **re-issue all virtual keys** via
  `bash nas/litellm/issue-keys.sh` and update each consumer:
  - `rag-watcher` `.env` — `bash nas/litellm/swap-consumer-key.sh rag-watcher`
  - `openclaw` — in-app config wizard
  - `dev-pc-tools` — `claude mcp add vault-rag …` on dev box
- LiteLLM SSO env vars: `GENERIC_*` from the install — see
  `nas/litellm/notes.md` "Admin UI SSO".
- Authelia OIDC client `litellm` — config in `network/authelia/configuration.yml`.
- Provider API keys (DeepSeek, Anthropic) — from PM.

### Phase 4 — Gitea + CI/CD

- Deploy Gitea catalog app per `nas/gitea/notes.md`.
- **Restore from `bulk/backups/gitea-pgdump/gitea-*.sql.gz.gpg`** IF
  the bulk pool survived. If not, **re-clone every personal repo from
  GitHub mirrors** + push to the new Gitea. Issues, PRs, releases not
  in the mirror are gone.
- Re-create Gitea PATs per `nas/secrets-inventory.md` Gitea row.
- Authelia OIDC client `gitea` — same shape as LiteLLM's.

### Phase 5 — Obsidian self-hosted sync

- Deploy `obsidian-couchdb` Custom App.
- **The vault content lives on the Mac client.** If the Mac is healthy,
  the LiveSync plugin will push back to the rebuilt CouchDB once you
  re-issue the `livesync` user creds. If the Mac is also gone, the
  vault is lost.
- Syncthing on Mac → NAS for the plain-file mirror.

### Phase 6 — RAG pipeline

- Deploy Qdrant Custom App + create the `obsidian-vault` collection
  at 768d Cosine.
- Deploy `rag-watcher` Custom App.
- `make bulk-index` from `compute/rag/` to refill Qdrant from the
  restored vault.
- Re-register the MCP server on dev box: `claude mcp add vault-rag …`.

### Phase 7 — Hardening (re-apply)

- Promtail on NAS (Custom App).
- Authelia OIDC clients for Proxmox + Gitea + LiteLLM.
- Proxmox `username-claim preferred_username` in `/etc/pve/domains.cfg`
  (if Proxmox is also being rebuilt — see `compute/proxmox_host/notes.md`).
- vzdump destination = NAS NFS again (Phase 7 setup applies).
- LiteLLM virtual keys re-issued per Phase 3 above.

### Frigate NVR (camera)

- Datasets `fast/databases/frigate` (snapshot task: daily, 90 d) and `bulk/frigate`
  (recordsize 1M, quota 1 TiB, not snapshotted: lost recordings are accepted).
- Secrets: recreate `/home/truenas_admin/.deploy/frigate-secrets/values.conf` (600) from the
  `homelab/frigate/*` PM items. If the UDR/Protect was rebuilt too, create new RTSPS
  stream aliases (Protect integration API) and store them as the `protect-alias-*` items.
- Model: rebuild `yolov9-s-320.onnx` with `nas/frigate/model-export/Dockerfile` on the dev PC.
- `MODEL=<path> nas/frigate/deploy.sh create`, then `deploy.sh config`. Frigate's DB comes back
  from the snapshot (events, users); otherwise reset the admin password with
  `auth.reset_admin_password: true` (it lands in the log/Loki: rotate it at once).
- HA side: Mosquitto login `frigate`, Frigate integration, the `frigate_*` automations in
  `ha/config/automations.yaml`, the MQTT fps sensor and the `rest_command` in `configuration.yaml`.
  See `nas/frigate/notes.md`.

### Pi 4 — Home Assistant OS (replaced Homebridge 2026-12-01)

- Flash HAOS to a USB SSD (or SD card) for the Pi 4 and boot it. On the onboarding screen choose **Restore from
  backup**, upload the latest backup from NAS `bulk/backups/homeassistant/` and enter the encryption key from PM
  `homelab/home-assistant/backup-encryption-key`.
- The backup includes the Zigbee2MQTT data (`share`, incl. the network key), so the Zigbee devices come back without
  re-pairing as long as the same coordinator dongle is used.
- Afterwards: re-check the NFS mount `nas_backups`, the HomeKit bridge pairing in Apple Home, and Caddy
  `ha.mati-lab.online`. Runbook: `ha/notes.md`. Drill: followup HA.19.
- The Homebridge restore path is retired (decommissioned 2026-12-02).

### Dev PC — restic restore

- Install Ubuntu, then `apt install restic`.
- Restore the repo password from PM
  (`homelab/dev-pc/restic-repo-password`) into
  `~/.config/restic/repo-password`.
- `restic restore latest --target ~/_restore` against
  `sftp:truenas_admin@192.168.1.65:/mnt/bulk/backups/dev-pc-restic`
  (NAS must already be back per the steps above).
- See `nas/restore-drills/dev-pc-restore.md` for the rsync-into-place
  flow + verification checklist.

### Phase 8 — Backups (re-apply this document's own setup)

- Re-stage backup encryption passphrase via `bash nas/backup-jobs/stage-passphrase.sh`.
- Re-deploy the three backup crons via `midclt cronjob.create`.
- Recreate the snapshot tasks per `nas/snapshots.md`.
- Recreate the Kuma push monitors via UI.
- Run the Q1 drill again to prove the new install works end-to-end.

## Exit criteria

You are rebuilt when all of the below pass:

```bash
# Network plane
curl -sS https://authelia.mati-lab.online/api/health | grep OK
curl -sS http://192.168.1.65:4000/health/liveliness | grep alive
curl -sS http://192.168.1.65:30017/healthz | grep passed
curl -sS http://192.168.1.65:30009/api/v1/version | grep version

# RAG end-to-end (in a Claude Code session)
# "search my obsidian vault for X" → returns hits

# Backup baseline restored
ls /mnt/bulk/backups/litellm-pgdump/ /mnt/bulk/backups/gitea-pgdump/

# Alerting works
# (Trigger a deliberate condition — e.g. add a fake-down scrape target —
# and confirm an ntfy lands on phone within 5min.)
```

## When this runbook gets stale

The rebuild order assumes the phase plans + service notes are still
accurate. Sweep this doc whenever:
- A new phase ships (add a Phase N section)
- A service moves between phases or gets deleted
- The "what survives" list changes (e.g. adding off-box backup later
  flips the "what's gone forever" rows to "recoverable from X")

Last sweep: 2026-05-04 (Pi 4 Homebridge + dev PC restic added — followups 8.9 + 8.10).
