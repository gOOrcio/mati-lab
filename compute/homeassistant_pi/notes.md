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

## Claude Code access

`home-assistant` MCP server (HTTP, `https://ha.mati-lab.online/api/mcp`, long-lived token header). Only
entities exposed under Settings → Voice assistants → Expose are visible. The claude.ai web connector would
need a public, path-limited Cloudflare Tunnel route; deferred.
