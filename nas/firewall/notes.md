# NAS published-port allow-list

TrueNAS has no host firewall, so `docker-port-allowlist.sh` restricts selected
Docker-published ports itself. Live since 2026-12-15.

| Port | Service | Allowed sources | Why |
|---|---|---|---|
| 30264 | Hermes API server (`/v1`, `/health`) | Pi `192.168.1.252` (Uptime Kuma), dev PC `192.168.20.173` | Runs agent work with an **unsandboxed** terminal (`terminal.backend: local`); Hermes v1.0 warns about exactly this. It's also authenticated (gateway key), so this is defence in depth. |
| 30265 | `hermes-alert-relay` | Pi (Alertmanager, Grafana), dev PC | Only the Pi's alerting needs it. |

The dashboard (`:30262`) is **not** restricted: Caddy and the mobile app need it, and
it sits behind Hermes's own OIDC login.

## How it works

- IPv4: rules in Docker's `DOCKER-USER` chain matched on the **original**
  destination port (`-m conntrack --ctorigdstport`), because published ports are
  DNATed before FORWARD. Allow (`RETURN`) the listed sources, `DROP` the rest of the
  NEW connections.
- IPv6: `[::]:PORT` is served by `docker-proxy` (INPUT), so the port is dropped in
  `ip6tables INPUT`. Nothing legitimate uses these ports over IPv6.
- Every rule carries the comment `mati-lab-port-allowlist`. A run deletes the
  tagged rules and re-adds them, so it's idempotent.
- Same-host traffic (NAS → its own IP) goes through `docker-proxy` and isn't
  filtered.

## Install / persistence

- Script: repo `nas/firewall/docker-port-allowlist.sh` → NAS
  `/mnt/bulk/backups/.scripts/docker-port-allowlist.sh` (root, 0750; install via
  the root channel).
- Reboots: TrueNAS init script id **1** (`initshutdownscript`, `POSTINIT`, type
  `SCRIPT`). Docker never flushes `DOCKER-USER`.
- Change the allow-list: edit `ALLOW` in the script, reinstall, run it.

## Verify

```bash
# root channel on the NAS
iptables -S DOCKER-USER | grep mati-lab-port-allowlist; ip6tables -S INPUT | grep mati-lab-port-allowlist
# from an allowed host → 200; from anything else (e.g. ollama VM .48) → timeout
curl -s -m 5 -o /dev/null -w '%{http_code}\n' http://192.168.1.65:30264/health
```

Verified 2026-12-15: dev PC 200, Pi 200, ollama VM `.48` timeout (curl exit 28),
dashboard `:30262` unaffected, re-run leaves exactly 6 + 2 rules.
