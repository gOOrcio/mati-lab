# onepct (NAS)

TrueNAS Scale Custom App. Single-user accountability and learning app for the Q1 2027 plan (FastAPI + HTMX +
SQLite, one container). Source, spec and deploy files: Gitea `gooral/onepct` (private, no GitHub mirror).
Image `gitea.mati-lab.online/gooral/onepct:<sha>`, built by that repo's CI on every green push to `main`.

**Installed 2026-12-20** via `midclt` (no sudo: `filesystem.mkdir`/`setperm`, `filesystem.file_receive` for the
env file, `app.create`; see onepct `deploy/truenas/README.md`). First image
`34ddb4df9788442bd581173d18f9d6a03ccb972f`. `/readyz` green on first start.

## Endpoints

- **Through Caddy:** `https://onepct.mati-lab.online`. Pages behind Authelia 2FA (default `two_factor` policy, no
  extra rule). `/api/*`, `/mcp`, `/q/*` and `/cal/*` skip forward_auth: the app checks bearer tokens (API, MCP)
  and single-use capability tokens (ntfy quick actions, ICS feed) itself. `/healthz`, `/readyz` and `/metrics`
  answer only private ranges.
- **Direct (LAN):** `http://192.168.1.65:30180`. Hermes uses this for MCP; Kuma probes `/readyz` here.
- **No external exposure:** LAN and WireGuard only, no Cloudflared route.

`ONEPCT_TRUSTED_PROXIES=192.168.1.252`: the app trusts `Remote-User` only when the TCP peer is the Pi. A request
straight to `:30180` from anywhere else is treated as anonymous (pages answer 401), so LAN-direct does not bypass
the 2FA gate. Caddy strips client-sent `Remote-*` headers on the paths that skip Authelia.

## App details

- Install payload: `onepct/deploy/truenas/onepct.yaml` (Install via YAML, app name `onepct`), with the image tag set
  to a full git sha. Container `ix-onepct-onepct-1`.
- UID/GID `568:568`, read-only root filesystem, `/tmp` tmpfs 64 MiB, `cap_drop: ALL`, `no-new-privileges`.
- Limits 1 CPU / 256 MB. One uvicorn worker; the notification scheduler runs inside the process (DB lease).
- Container command `onepct serve`: pre-migration backup (only when the schema changes), Alembic migrate, seed
  (idempotent), uvicorn. A DB newer than the code, or a seed that would delete tasks with state, keeps the app in
  maintenance mode with `/readyz` red.
- Healthcheck: `/readyz` (DB, schema at head, seed hash, scheduler heartbeat < 3 min, last backup < 36 h, < 3 failed
  notifications in 24 h).

## Storage

| Role | Type | Path (host → container) |
|---|---|---|
| SQLite (WAL) + evidence + import drop | Bind | `/mnt/fast/databases/onepct/data` → `/data` |
| Private overlay (`overlay.yaml`, not in git) | Bind, ro | `/mnt/fast/databases/onepct/private` → `/app/seed/private` |
| Nightly app backups | Bind | `/mnt/bulk/backups/onepct` → `/backups` |
| Env file (secrets, root 0600) | compose `env_file`, not mounted | `/mnt/fast/databases/onepct/config/onepct.env` |

All are **plain folders**, not child datasets: the `fast/databases` (tasks 12/13) and `bulk/backups` (task 19)
snapshot tasks are non-recursive, so a child dataset would silently drop out of them. Create them up front:

```bash
sudo install -d -o 568 -g 568 -m 0755 /mnt/fast/databases/onepct /mnt/fast/databases/onepct/data /mnt/fast/databases/onepct/data/import /mnt/fast/databases/onepct/private
sudo install -d -o root -g root -m 0700 /mnt/fast/databases/onepct/config
sudo install -d -o 568 -g 568 -m 0755 /mnt/bulk/backups/onepct
```

## Reverse proxy

`network/caddy/Caddyfile` `@onepct` block inside the wildcard site (DNS-01 cert). `flush_interval -1` for SSE
(`/api/v1/events`) and MCP streaming.

## Notifications

ntfy user `onepct`, write-only on its own random topic `onepct-<hex>` (the topic name is in the env file and in
Vaultwarden, not here). The phone subscribes with the admin user `goorcio`. The app publishes JSON to the ntfy
root URL with its own token, never the shared admin token. Quick-action buttons POST to
`https://onepct.mati-lab.online/q/<token>`, which the phone must reach (LAN or WireGuard).

## Backups

- ZFS snapshots of `fast/databases` cover the live DB (DB + WAL in one dataset, so crash-consistent).
- In-app nightly job at 03:17: `VACUUM INTO` + gzip into `/mnt/bulk/backups/onepct` (daily 14, weekly 8), evidence
  files copied by hash. Restore drill: `onepct restore --verify <file>` (monthly; see onepct `docs/09`).

## Monitoring

- Uptime Kuma HTTP monitor `onepct` → `http://192.168.1.65:30180/readyz` (200), 60 s.
- Uptime Kuma Push monitor `onepct-scheduler`, heartbeat interval 600 s. The scheduler pushes every 5 minutes
  (immediately on a failed tick or backup), so a hung scheduler alerts even while HTTP is up. The push URL goes into
  `ONEPCT_KUMA_PUSH_URL`.
- Logs: Alloy ships container stdout to Loki, `{host="nas", container=~"ix-onepct-onepct-.*"}`. JSON lines; tokens
  and notification bodies are never logged.

## Admin tips

- **Always `docker exec -u 568`.** A root exec leaves root-owned files the app can't write later.
  `sudo docker exec -it -u 568 ix-onepct-onepct-1 onepct <command>` (`token create|list|revoke`, `tick --now …`,
  `import-artifact`, `backup`, `restore --verify|--apply`).
- **Upgrade:** Apps → onepct → Edit → set the image tag to the new sha → Save (`app.redeploy` does not pull).
  **Rollback:** the old tag; if the schema changed, `onepct restore --apply` with the `pre-migrate-*` backup.
- **Env change:** edit `/mnt/fast/databases/onepct/config/onepct.env` (sudo), then `midclt call app.redeploy onepct`.
