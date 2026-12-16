# hermes-alert-relay (NAS custom app)

Gives every firing homelab alert an LLM triage note in Telegram, on top of (not
instead of) the ntfy push. Live since 2026-12-15.

```
Alertmanager (Pi) ─┐  Bearer relay_token                    HMAC V2 (webhook_secret)
Grafana (Pi) ──────┴─> :30265/alert  hermes-alert-relay ──> hermes-agent:8644/webhooks/homelab-alerts
                                     (NAS, python:3.13-alpine)      │ (ix-hermes-agent_default network)
                                                                    └─> agent run → Telegram
```

**Why a relay:** Hermes v1.0 webhooks accept only signed requests
(`X-Webhook-Signature-V2` = hex HMAC-SHA256 of `"<timestamp>.<body>"` +
`X-Webhook-Timestamp`; the body-only V1 header is rejected). Alertmanager and
Grafana can send a bearer token but cannot sign. The relay checks the bearer,
signs, and forwards. It joins the Hermes app's network
(`ix-hermes-agent_default`, alias `hermes-agent`), so Hermes's webhook port 8644
is never published.

## What it forwards

- Firing alerts only; resolved-only notifications and `Watchdog` are dropped
  (each forward is a paid Sonnet run). Labels are trimmed to severity, host,
  instance, job, container, pool, service.
- At most `MAX_FORWARDS_PER_HOUR` (6) per rolling hour; extra alerts are logged
  and dropped. ntfy still gets them all directly.
- **Log context.** Hermes webhook runs have no shell (by design: alert text is
  untrusted). Before forwarding, the relay queries Loki (`LOKI_URL`, last 30 min,
  20 newest lines matching error|fail|timeout|…) for each distinct host/container
  in the alert labels (`host`, or `instance` IP → host, plus `container`/`service`).
  It drops Loki's own query logs (`org_id=fake`), strips ANSI codes, masks
  token/password-looking values, caps the block at 6 KB, and adds it as `{logs}`.
  If Loki is down, the alert is still forwarded without logs.
- The Alertmanager route has `repeat_interval: 24h` (ntfy keeps 12 h);
  Grafana's receiver has `disableResolveMessage: true`.

## Files

| What | Where |
|---|---|
| Code (stdlib only, mounted ro) | repo `relay.py` → NAS `/mnt/fast/databases/hermes-alert-relay/relay.py` (568) |
| Unit tests | `python3 nas/hermes-alert-relay/test_relay.py` |
| Secrets | NAS `/mnt/fast/databases/hermes-alert-relay/secrets/{relay_token,webhook_secret}` (568, 0400). Rows in `nas/secrets-inventory.md` (Hermes Agent) |
| App | `app-config.json` (`midclt call -j app.create "$(cat …)"`) |
| Hermes route | `hermes webhook subscribe homelab-alerts` (see below); stored in Hermes `webhook_subscriptions.json` |
| Triage prompt | `triage-prompt.txt` (the `--prompt` template; `{source}`, `{count}`, `{text}` come from the relay's JSON) |
| Alertmanager | `network/alertmanager/alertmanager.yml` receiver `hermes-relay` + token file `network/alertmanager/hermes-relay-token` (Pi only, gitignored) |
| Grafana | `network/grafana/provisioning/alerting/contact-points.yml` receiver `hermes-relay`, `HERMES_RELAY_TOKEN` in `grafana/.env` (dev PC **and** Pi: deploys copy the dev PC file) |
| Firewall | `:30265` allow-listed to the Pi + dev PC (`nas/firewall/`) |

## (Re)create the Hermes route

Root channel on the NAS (the CLI must run as 568; the secret is read in-process):

```bash
docker exec -u 568:568 -e HOME=/opt/data ix-hermes-agent-hermes-agent-1 hermes webhook subscribe homelab-alerts \
  --description "Alertmanager/Grafana alerts via hermes-alert-relay: LLM triage to Telegram" \
  --prompt "$(cat triage-prompt.txt)" --deliver telegram --deliver-chat-id "<TELEGRAM_HOME_CHANNEL>" \
  --signature generic --secret "$(cat /mnt/fast/databases/hermes-alert-relay/secrets/webhook_secret)"
```

**Trap:** re-running `webhook subscribe` rewrites the route and **drops
`deliver_extra.thread_id`**, so replies fall back to the main chat. Put it back afterwards
(root channel, then `chown 568:568`):
`python3 -c` → `d["homelab-alerts"]["deliver_extra"]["thread_id"] = "2284"` (Homelab topic).
Hermes reloads the file on the next request.

The webhook platform itself is `platforms.webhook.enabled: true` / `extra.port: 8644`
in Hermes `config.yaml` (hot-applied, no restart).

## Moving the token without displaying it

The relay token is minted on the NAS and streamed to its consumers. Nothing is echoed:

```bash
# root channel on the NAS: stage a copy readable by truenas_admin
install -m 0600 -o truenas_admin -g truenas_admin <secrets>/relay_token /tmp/hrt
# dev PC:
ssh truenas_admin@192.168.1.65 'cat /tmp/hrt; rm -f /tmp/hrt' | { T="$(cat)"; …append HERMES_RELAY_TOKEN=$T to network/grafana/.env…;
  printf '%s' "$T" | ssh gooral@192.168.1.252 'sudo -n install -m 0600 -o nobody -g nogroup /dev/stdin /opt/mati-lab/network/alertmanager/hermes-relay-token; …append to grafana/.env…'; }
```

## Verify

```bash
# NAS root channel: 401 without a token, "nothing firing; dropped" for a resolved payload
curl -s -o /dev/null -w '%{http_code}\n' -X POST -d '{}' http://192.168.1.65:30265/alert
# A real path test: on the Pi
docker exec alertmanager amtool --alertmanager.url=http://localhost:9093 alert add RelayTest severity=info \
  --annotation=summary="TEST ONLY" --end=$(date -u -d '+5 min' +%Y-%m-%dT%H:%M:%SZ)
# relay log: "forwarded 1 alert(s) from alertmanager -> hermes 202"; Hermes gateway.log: route=homelab-alerts
```

Verified 2026-12-15: direct synthetic POST and the Alertmanager path both forwarded
(Hermes 202) and the agent answered (`response ready: platform=webhook`).
