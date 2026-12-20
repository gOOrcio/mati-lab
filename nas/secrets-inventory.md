# Secrets inventory

The single source of truth for "where every long-lived secret lives, what depends on it, and how to rotate it." **Values are NEVER in this file** — they live in the password manager (**Vaultwarden**, `https://vaultwarden.mati-lab.online`, folder `homelab`) as items named by their `homelab/<service>/<role>` label. This doc is the index.

If you rotate a secret, update its row's "Last rotated" date.

## How to use this file

- **Rotation triggered by a leak** → find the row, follow Procedure, then update Last rotated.
- **Rotation triggered by calendar** → annual sweep of every row whose Procedure cost is < 10 minutes.
- **Adding a new service** → add a row before the service ships. If the row would have no dependents, the secret probably doesn't need to exist.
- **Migration to Vaultwarden is incremental** (started 2026-10-30): when you touch a service, move its `homelab/*` items from Apple Passwords into Vaultwarden and add any missing row here. Break-glass items (`homelab/backups/dump-passphrase`, `homelab/nas/root`, `homelab/proxmox/root`, `homelab/dev-pc/restic-repo-password`, Authelia users) go first, since they are the ones needed when something is broken.
- **Forgotten where something lives** → search this file first. Per-service notes add detail; this is the index.

## Conventions

- **PM label** is the Vaultwarden item name (folder `homelab`). The value lives there, never here. Apple Passwords is personal-only and holds no `homelab/*` entries. See [`vaultwarden/notes.md`](vaultwarden/notes.md).
- **Dependents** = what breaks if this secret rotates without coordination.
- **Procedure** = the minimum sequence to change the value end-to-end. Cross-references to per-service notes for nuance.
- **Last rotated** = ISO date. Empty = never rotated since install.

---

## LiteLLM

| Role | File on disk | PM label | Dependents | Procedure | Last rotated |
|---|---|---|---|---|---|
| **Master key** | `/mnt/fast/databases/litellm/.env` (`LITELLM_MASTER_KEY=`) | `homelab/litellm/master` | LiteLLM admin operations only (issuing virtual keys, viewing all spend, editing config). Should be consumed by **no** deployed service after Phase 7 Tasks 6–9. | (1) Generate 64-char random. (2) Edit `.env` on NAS. (3) `midclt call app.redeploy litellm`. (4) Verify via curl. (5) Update PM. | 2026-04-24 (install) |
| **DeepSeek key** | `/mnt/fast/databases/litellm/.env` (`DEEPSEEK_API_KEY=`) | `homelab/litellm/deepseek-provider` | LiteLLM `agent-default` + `coding` aliases (DeepSeek path). Without it: those aliases fall back to Claude / local Ollama. | (1) `platform.deepseek.com` → API Keys → rotate. (2) Edit `.env` on NAS. (3) `app.redeploy litellm`. (4) PM. | 2026-04-24 |
| **Anthropic key** | `/mnt/fast/databases/litellm/.env` (`ANTHROPIC_API_KEY=`) | `homelab/litellm/anthropic-provider` | LiteLLM `agent-smart` + `agent-default` fallback. | (1) `console.anthropic.com` → Keys → rotate. (2) Edit `.env`. (3) `app.redeploy litellm`. (4) PM. | 2026-04-24 |
| **Virtual key — `rag-watcher`** | `/mnt/fast/databases/rag-watcher/.env` (`LITELLM_API_KEY=`) | `homelab/litellm/rag-watcher` | rag-watcher Custom App. | (1) LiteLLM `/key/regenerate/key_alias/rag-watcher`. (2) `bash nas/litellm/swap-consumer-key.sh rag-watcher` (prompts silently). (3) PM. | 2026-04-30 (issued + first use) |
| **Virtual key — `hermes`** | `/mnt/fast/databases/hermes/.env` (`OPENAI_API_KEY=`) on NAS for Hermes; `/mnt/fast/databases/vault-rag-mcp/.env` (`LITELLM_API_KEY=`) for vault-rag-mcp. Hermes uses OPENAI_API_KEY for `provider: custom` (LiteLLM is OpenAI-compatible). | `homelab/litellm/hermes` | Hermes Agent LLM provider auth + vault-rag-mcp embeddings (`embeddings` alias). | (1) LiteLLM `/key/regenerate/key_alias/hermes`. (2) Edit BOTH `.env` files. (3) `midclt call -j app.redeploy hermes && midclt call -j app.redeploy vault-rag-mcp`. (4) PM. | 2026-05-01 (alias renamed openclaw → hermes via `/key/update`; in production for both consumers) |
| **Bearer — `vault-rag-mcp`** | `/mnt/fast/databases/vault-rag-mcp/.env` (`MCP_BEARER_TOKEN=`) on NAS. Hermes-side copy: `/mnt/fast/databases/hermes/data/config.yaml` literal value in `mcp_servers.vault-rag.headers.Authorization` (NOT env-interpolated; `${VAR}` doesn't fire inside `headers`). | `homelab/vault-rag-mcp/bearer-token` | vault-rag-mcp ASGI bearer middleware. Without matching token: every Hermes request gets 401. | (1) `openssl rand -hex 24` — prefix `vrm-`. (2) Edit `/mnt/fast/databases/vault-rag-mcp/.env`. (3) Edit `/mnt/fast/databases/hermes/data/config.yaml`. (4) `midclt app.update vault-rag-mcp && app.redeploy hermes`. (5) PM. | 2026-05-01 (issued at install) |
| **Bearer — `qbittorrent-mcp`** | `/mnt/fast/databases/qbittorrent-mcp/.env` (`MCP_BEARER_TOKEN=`) on NAS. Hermes-side copy: `/mnt/fast/databases/hermes/data/config.yaml` literal value in `mcp_servers.qbittorrent.headers.Authorization`. | `homelab/qbittorrent-mcp/bearer-token` | qbittorrent-mcp ASGI bearer middleware. Same shape as vault-rag-mcp bearer. | Same procedure as vault-rag-mcp bearer above (substitute `qbm-` prefix and `qbittorrent-mcp` paths). | 2026-05-01 (issued at install) |
| **Virtual key — `dev-pc-tools-v2`** | Dev PC `~/.claude.json` (inline in the `vault-rag` MCP server `env`) | `homelab/litellm/dev-pc-tools` | Claude Code MCP `vault-rag` tool, OpenCode, ad-hoc curl. Scope: models `agent-default, agent-smart, coding, embeddings`; budget $30/30d. | **Note: the alias route `/key/regenerate/key_alias/<alias>` 404s on this LiteLLM build.** Working procedure: (1) `GET /key/info?key=<old>` with the master key to capture alias/models/budget. (2) `POST /key/generate` with those params. (3) `POST /key/delete {"keys":["<old>"]}`. (4) `POST /key/update` if the new key needs the scope re-applied (generate does **not** inherit it). (5) Swap the value in `~/.claude.json`. (6) **Restart Claude Code** — the running MCP server holds the old key in its env. (7) PM. | 2026-09-06 (**emergency rotation**: the previous key was printed by a process listing into a session transcript; old key deleted and verified 401) |
| **Postgres password (LiteLLM sidecar)** | `/mnt/fast/databases/litellm/.env` (`POSTGRES_PASSWORD=`) | `homelab/litellm/postgres` | LiteLLM ↔ litellm-postgres connection (the `DATABASE_URL` env var also encodes this). Without it: virtual-key endpoints 500 with `DB not connected`. | (1) Pick new value. (2) Edit BOTH `POSTGRES_PASSWORD=` AND `DATABASE_URL=` lines in `.env` (the URL contains the password inline). (3) **Postgres has the OLD password baked into pg_hba** — to rotate without losing data: `docker exec litellm-postgres psql -U litellm -c "ALTER USER litellm PASSWORD '<new>'"` BEFORE editing `.env`. Then redeploy LiteLLM. (4) PM. | 2026-04-30 (issued at Phase 7 install) |
| **DATABASE_URL** | `/mnt/fast/databases/litellm/.env` (`DATABASE_URL=`) | (encodes the Postgres password — see PM under `homelab/litellm/postgres`) | LiteLLM virtual-key store connection. | Co-rotates with Postgres password row above. | 2026-04-30 |

See [`litellm/notes.md`](litellm/notes.md) for `/key/generate`, `/key/regenerate`, and `/spend/keys` curl patterns. The committed helper scripts `nas/litellm/issue-keys.sh` and `nas/litellm/swap-consumer-key.sh` cover the common rotation flows.

## Authelia (OIDC + 2FA)

| Role | File on disk | PM label | Dependents | Procedure | Last rotated |
|---|---|---|---|---|---|
| **Users database** | `network/authelia/data/users_database.yml` (Argon2id-hashed) | `homelab/authelia/<username>` per user | Every Caddy vhost with `forward_auth` (16+ services). | Per-user: `authelia hash-password '<new>'`, replace hash, `make deploy-authelia`. | 2026-03-XX |
| **Session secret** | `network/authelia/configuration.yml` (`session.secret`) | `homelab/authelia/session-secret` | Active user sessions; rotation invalidates all sessions (forces re-login). | (1) Edit configuration.yml. (2) `make deploy-authelia`. (3) Users re-auth. (4) PM. | (install) |
| **OIDC HMAC** | `network/authelia/data/oidc_hmac_secret.txt` | `homelab/authelia/oidc-hmac` | All OIDC clients (Proxmox, Gitea, future). Rotation invalidates issued tokens. | (1) `openssl rand -hex 64 > oidc_hmac_secret.txt`. (2) `make deploy-authelia`. (3) PM. | (install) |
| **OIDC RSA private key** | `network/authelia/data/oidc.key` | `homelab/authelia/oidc-key` | All OIDC clients (signs JWTs). | (1) `openssl genrsa -out oidc.key 4096`. (2) `make deploy-authelia`. (3) Each OIDC client may need to re-fetch `/jwks.json`. | (install) |
| **Proxmox OIDC client_secret** | `network/authelia/data/oidc_proxmox_client_secret.txt` | `homelab/authelia/oidc-proxmox-clientsecret` | Proxmox web SSO. | (1) Replace secret on NAS. (2) Update Proxmox `/etc/pve/domains.cfg` to match. (3) Both restart. | (install) |
| **Gitea OIDC client_secret** | `network/authelia/data/oidc_gitea_client_secret.txt` | `homelab/authelia/oidc-gitea-clientsecret` | Gitea web SSO. | (1) Replace secret on NAS. (2) Update Gitea OIDC provider config in admin UI to match. (3) Both restart. | (install) |
| **LiteLLM OIDC client_secret** | Hash on Pi at `network/authelia/data/oidc_litellm_client_secret.txt` (Argon2id); plaintext on NAS at `/mnt/fast/databases/litellm/.env` (`GENERIC_CLIENT_SECRET=`) | `homelab/authelia/oidc-litellm-clientsecret` | LiteLLM admin UI SSO ("Login with SSO" button on `litellm.mati-lab.online/ui`). Mismatch between hash and plaintext → SSO callback 401. | (1) `openssl rand -hex 32` for plaintext. (2) `docker exec authelia authelia crypto hash generate argon2 --password '<plain>'` → write `Digest:` value to the .txt on Pi. (3) Replace `GENERIC_CLIENT_SECRET=<plain>` in NAS .env. (4) `make deploy-authelia` + `midclt call app.redeploy litellm`. | 2026-04-30 |
| **Stirling PDF OIDC client_secret** | Hash on Pi at `/opt/mati-lab/network/authelia/data/oidc_stirling_client_secret.txt` (Argon2id, 0600 root) and a dev-PC copy at `network/authelia/data/` (copied by `make deploy-authelia`); plaintext on NAS in `/mnt/bulk/stirling-pdf/configs/custom_settings.yml` (`security.oauth2.clientSecret`; overrides `settings.yml`, so **never** edit the secret in `settings.yml`), **not** in app env | `homelab/authelia/oidc-stirling-clientsecret` | Stirling PDF web SSO (`pdf.mati-lab.online`). Hash/plaintext mismatch → SSO callback error; with `loginMethod: oauth2` that locks everyone out (rollback in `nas/stirling-pdf/notes.md`). | (1) `openssl rand -hex 32` → PM. (2) On the Pi: `read -rs P` then `docker exec authelia authelia crypto hash generate argon2 --password "$P"`, write the `Digest:` value to the .txt (sudo); copy the .txt to the dev PC's `network/authelia/data/` (no `ssh -t`; the dev-PC copy is authoritative, and `make deploy-authelia` overwrites the Pi's with it). (3) Rewrite `custom_settings.yml` with the `read -rs … | sudo tee` one-liner in `nas/stirling-pdf/notes.md` → Auth. (4) `make deploy-authelia` + `midclt call app.redeploy stirling-pdf`. | 2026-10-30 |
| **Paperless OIDC client** | *(none)*: `paperless` is a **public** Authelia client (PKCE S256, `token_endpoint_auth_method: none`) so Swift Paperless (iOS) can use it. | — (the `homelab/authelia/oidc-paperless-clientsecret` PM entry and the Pi/dev-PC hash files are **retired**, safe to delete) | Paperless web + iOS SSO. | Nothing to rotate. | retired 2026-10-30 |
| **Paperless Postgres password** | NAS `/mnt/fast/databases/paperless-apply/values.conf` (root 0600) → catalogue field via `nas/paperless/apply.sh` (`paperless.db_password`) | `homelab/paperless/db-password` (user `paperless`) | Paperless ↔ its Postgres (ixVolume). | Hex only. (1) New value → PM. (2) Inside the postgres container: `ALTER USER paperless PASSWORD '…'` (root channel). (3) Replace the line in values.conf (`sudo nano`). (4) `nas/paperless/deploy.sh update`. Without step 2 the app can't reach its DB. | 2026-10-30 |
| **Paperless Redis password** | NAS `/mnt/fast/databases/paperless-apply/values.conf` (root 0600) → catalogue field via `nas/paperless/apply.sh` (`paperless.redis_password`) | `homelab/paperless/redis-password` | Paperless task queue. Both sides come from the catalogue, so they change together. | Hex only. New value → PM → values.conf → `deploy.sh update`. | 2026-10-30 |
| **Paperless secret key** | NAS `/mnt/fast/databases/paperless-apply/values.conf` (root 0600) → catalogue field via `nas/paperless/apply.sh` (`paperless.secret_key`) | `homelab/paperless/secret-key` | Django signing: sessions, share-link and OAuth state. Rotation logs everyone out and invalidates outstanding share links. | Hex only. New value → PM → values.conf → `deploy.sh update`. | 2026-10-30 |
| **Paperless break-glass `admin` password** | NAS `/mnt/fast/databases/paperless-apply/values.conf` (root 0600) → catalogue field via `nas/paperless/apply.sh` (`paperless.admin_password` → `PAPERLESS_ADMIN_PASSWORD`) | `homelab/paperless/admin-password` (user `admin`) | Break-glass (`nas/paperless/notes.md`), `grant-perms.py`. | **Trap:** `PAPERLESS_ADMIN_PASSWORD` only applies when `admin` is first created, so changing it in values.conf does NOT change the live password. Rotate with `docker exec ix-paperless-ngx-paperless-1 python3 manage.py changepassword admin` (root channel, interactive), then update PM and values.conf to match. | 2026-10-30 |
| **Paperless Gmail OAuth client_secret** | NAS `/mnt/fast/databases/paperless-apply/values.conf` (root 0600, line `homelab/paperless/gmail-oauth-client-secret=…`) → app env `PAPERLESS_GMAIL_OAUTH_CLIENT_SECRET` via `nas/paperless/apply.sh`. Client id (not secret) is in `nas/paperless/app-config.json`. Google Cloud project `mati-lab-paperless` (separate from restorate), consent screen External / In production (unverified), scope `https://mail.google.com/` | `homelab/paperless/gmail-oauth-client-secret` (username = client id) | Gmail ingestion for every Paperless mail account (per-user refresh tokens live in Paperless's DB). | (1) Google Cloud → Credentials → client `paperless` → add a new secret. (2) Replace the line in values.conf (`read -rs`, sudo). (3) `nas/paperless/deploy.sh update`. (4) Delete the old secret in Google. Existing refresh tokens survive. | 2026-10-30 |
| **SMTP API key (Resend)** | Pi `/opt/mati-lab/network/authelia/data/smtp_password.txt` (0600 root; templated into `notifier.smtp.password`). **DR gap:** unlike the OIDC secrets it has no copy in the local repo `network/authelia/data/`, so a rebuilt Pi will not get it back automatically — drop the key there (gitignored) to close this; `manage-authelia.sh` already copies it when present. | `homelab/authelia/smtp-resend` | Authelia outbound mail: password-reset + 2FA re-enrollment verification links. Without it Authelia **fails its startup check and refuses to boot**, which 502s every forward_auth vhost — pre-flight the credential before deploying. Sender `auth@mati-lab.online`; the Resend domain must stay verified (SPF/DKIM in Cloudflare). | (1) resend.com → API Keys → roll (sending scope). (2) Stage without exposing it in argv: `read -rs K && printf '%s' "$K" \| ssh gooral@192.168.1.252 'sudo install -m 600 -o root -g root /dev/stdin /opt/mati-lab/network/authelia/data/smtp_password.txt' && unset K`. (3) Pre-flight with `python3 smtplib` from the Pi against `delivered@resend.dev` **before** redeploying. (4) `cd network && make deploy-authelia`. (5) Confirm `Startup complete` and no errors in `docker logs authelia`. (6) PM. | 2026-09-06 (minted + staged) |

## Caddy (Cloudflare DNS challenges)

| Role | File on disk | PM label | Dependents | Procedure | Last rotated |
|---|---|---|---|---|---|
| **CF_API_TOKEN** | `network/caddy/.env` (`CF_API_TOKEN=`) | `homelab/cloudflare/dns-challenge` | TLS cert renewal for `*.mati-lab.online`. Without it: certs expire (90 days), all HTTPS dies. | (1) `dash.cloudflare.com` → API Tokens → roll. Scope: Zone:DNS:Edit on `mati-lab.online`. (2) Edit `.env` on Pi. (3) `make deploy-caddy`. (4) PM. | (install) |

## Cloudflared (tunnels)

| Role | File on disk | PM label | Dependents | Procedure | Last rotated |
|---|---|---|---|---|---|
| **Tunnel credential JSON** | `network/cloudflared/credentials.json` (Pi); `/mnt/fast/databases/cloudflared/credentials.json` (NAS, Phase 1A) | `homelab/cloudflare/tunnel-credentials-pi`, `homelab/cloudflare/tunnel-credentials-nas` | Public hostname routing: every `*.mati-lab.online` reaches Pi/NAS through these tunnels. | (1) `cloudflared tunnel rotate <name>`. (2) Replace credentials.json on the host. (3) Restart cloudflared container. (4) PM. | (install) |

## onepct

| Role | File on disk | PM label | Dependents | Procedure | Last rotated |
|---|---|---|---|---|---|
| **Secret key** | NAS `/mnt/fast/databases/onepct/config/onepct.env` (`ONEPCT_SECRET_KEY=`) | `homelab/onepct/secret-key` | CSRF tokens of open pages (they reload). Nothing persistent. | (1) Generate 48+ random bytes. (2) Edit env (sudo). (3) `app.redeploy onepct`. (4) PM. | 2026-12-20 (install) |
| **ntfy topic name** | same env (`ONEPCT_NTFY_TOPIC=`) | `homelab/onepct/ntfy-topic` | The phone's ntfy subscription. Not a credential (deny-all ACL), but unguessable on purpose. | (1) New `onepct-<hex>`; `ntfy access onepct <new> write-only`, `ntfy access --reset onepct <old>`. (2) Env + redeploy. (3) Re-subscribe on the phone. | 2026-12-20 (install) |
| **API token `hermes`** | onepct DB (sha256 only) + Hermes `config.yaml` `mcp_servers.onepct` header | `homelab/onepct/token-hermes` | Hermes MCP tools (status, log check-in). Scopes `read,write`. | (1) `docker exec -u 568 ix-onepct-onepct-1 onepct token create --name hermes2 --scopes read,write`. (2) Update Hermes MCP entry (`load_config`/`save_config`), `app.redeploy hermes-agent`. (3) `onepct token revoke hermes`. (4) PM. | |
| **API token `labs`** | onepct DB (sha256 only) + lab VMs' evidence upload script | `homelab/onepct/token-labs` | Lab evidence uploads. Scope `evidence`. | Same as above with `--scopes evidence`. | |
| **Kuma push URL** | same env (`ONEPCT_KUMA_PUSH_URL=`) | `homelab/uptime-kuma/push-onepct-scheduler` | Scheduler dead-man alert. | (1) Kuma → monitor → reset token. (2) Env + redeploy. (3) PM. | |
| **ntfy token** | see [ntfy](#ntfy) → onepct token | | | | |

## Pi-hole

| Role | File on disk | PM label | Dependents | Procedure | Last rotated |
|---|---|---|---|---|---|
| **Admin password** | `network/pihole/.env` (`PIHOLE_ADMIN_PASS=`) | `homelab/pihole/admin` | Pi-hole web UI login. Rotation requires next deploy. | (1) Pick new value. (2) Edit `.env`. (3) `make deploy-pihole`. (4) PM. | (install) |
| **App password (Homepage widget)** | `network/pihole/.env` (`PIHOLE_API_KEY=`) — referenced by `homepage.widget.key` label on the pihole compose | `homelab/pihole/homepage-app-password` | Homepage Pi-hole widget. Without it: widget shows auth error; the rest of the dashboard is unaffected. Pi-hole 6 uses an "app password" (in UI: Settings → API → Generate app password). | (1) Pi-hole UI → Settings → API → Configure app passwords → Add. (2) Edit `network/.env` on Pi (`PIHOLE_API_KEY=`). (3) `make deploy-homepage`. (4) PM. | pending mint (afternoon 2026-05-06) |

## Grafana

| Role | File on disk | PM label | Dependents | Procedure | Last rotated |
|---|---|---|---|---|---|
| **Admin password** | `network/grafana/.env` (`GF_SECURITY_ADMIN_PASSWORD=`) | `homelab/grafana/admin` | Grafana web login + dashboard-export scripts. | (1) Pick new value. (2) Edit `.env`. (3) `make deploy-grafana`. (4) PM. | (install) |
| **Service-account / API token** | NA (Grafana DB) | `homelab/grafana/api-token` | Dashboard sync scripts (Phase 7 Tasks 14–15). | Grafana UI → Admin → Service accounts → create / rotate. | (Phase 7 Task 14 issuance) |
| **Viewer user password (Homepage widget)** | `network/.env` on Pi (`GRAFANA_VIEWER_PASSWORD=`) — referenced by `homepage.widget.password` label on the grafana compose | `homelab/grafana/homepage-viewer` | Homepage Grafana widget. Read-only `Viewer` role, used to display dashboard counts. Without it: widget shows auth error. | (1) Grafana UI → Server admin → Users → New user (role: Viewer, username: `homepage`). (2) Edit `network/.env` on Pi. (3) `make deploy-homepage`. (4) PM. | pending mint (afternoon 2026-05-06) |

## ntfy

| Role | File on disk | PM label | Dependents | Procedure | Last rotated |
|---|---|---|---|---|---|
| **Access token** | `network/ntfy/server.yml` (auth-users; password hash) + caller-side `network/grafana-ntfy-bridge/.env`, `network/uptime-kuma/.env`, etc. | `homelab/ntfy/<topic-or-user>` | Any service publishing to ntfy (uptime-kuma, grafana-ntfy-bridge, scripts). | (1) `ntfy user change-pass`. (2) Update every consumer's `.env`. (3) Redeploy each. (4) PM. | (install — re-created post-Pi-LTS per `reference_ntfy_post_install`) |
| **nas-crons token** | NAS `/root/.backup-env` (`NTFY_CRON_TOKEN=`) | `homelab/ntfy/nas-crons` | NAS cron scripts publishing alerts directly to ntfy (`vault-staleness-check.sh`; future drift-check). ntfy user `nas-crons`, write-only on `homelab-alerts`; login password random-discarded at mint. | (1) On Pi: `docker exec ntfy ntfy token remove nas-crons <old>` then `token add nas-crons`. (2) Update `NTFY_CRON_TOKEN=` line in NAS `/root/.backup-env` (stage via `read -rs` + `sudo tee`, or the midclt cron channel). (3) Verify: run `vault-staleness-check.sh`. (4) PM. | 2026-09-06 (minted; **re-rotate: value transited a Claude session**) |
| **Alertmanager token** | Pi `network/alertmanager/ntfy-token` (0600, gitignored; bind-mounted to `/etc/alertmanager/ntfy-token`) | `homelab/ntfy/alertmanager` | Alertmanager → ntfy `homelab-alerts` webhook (`http_config.authorization.credentials_file`). Without it: every notify 403s silently (bit us 2026-06 → 2026-09). ntfy user `alertmanager`, write-only ACL on `homelab-alerts`; user's login password was random-discarded at mint (token is the only credential). | (1) `ssh gooral@192.168.1.252`. (2) `docker exec ntfy ntfy token list alertmanager` → `docker exec ntfy ntfy token remove alertmanager <old-tk>`. (3) `TOKEN=$(docker exec ntfy ntfy token add alertmanager \| grep -oE 'tk_[A-Za-z0-9]+')`. (4) `umask 077; printf '%s' "$TOKEN" > /opt/mati-lab/network/alertmanager/ntfy-token`. (5) `cd /opt/mati-lab/network && docker compose -f alertmanager/docker-compose.yml up -d --force-recreate alertmanager`. (6) Verify: `curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $TOKEN" -d test http://localhost:8093/homelab-alerts` → 200, and Alertmanager logs show no 403. (7) PM. | 2026-09-06 (minted — fixes 3-month silent 403 outage) |
| **onepct token** | NAS `/mnt/fast/databases/onepct/config/onepct.env` (`ONEPCT_NTFY_TOKEN=`, root 0600) | `homelab/ntfy/onepct` | onepct notifications (weekly plan, check-ins, deadlines). ntfy user `onepct`, write-only on its own `onepct-<hex>` topic; login password random-discarded at mint (token is the only credential). Without it: every push fails 403 and `/readyz` goes red after 3 failures. | (1) On Pi: `docker exec ntfy ntfy token list onepct` → `token remove onepct <old>` → `token add --label onepct-app onepct`. (2) Replace the line in the env file (sudo). (3) `midclt call app.redeploy onepct`. (4) `/integracje` → test push. (5) PM. | 2026-12-20 (minted) |

## Gitea

| Role | File on disk | PM label | Dependents | Procedure | Last rotated |
|---|---|---|---|---|---|
| **Postgres `db_password`** | TrueNAS Custom App env (managed via `app.update gitea`) | `homelab/gitea/db-password` | Gitea ↔ Postgres. **`app.update` REPLACES nested groups** (see `feedback_truenas_app_update_replaces`) — include all required fields. | (1) Pick new. (2) Update both Gitea + Postgres app values atomically via `app.update`. (3) PM. | (install) |
| **`pi-registry-pull` PAT** | Pi `/opt/mati-lab/.env`-style location | `homelab/gitea/pat-pi-registry-pull` | Pi-side `docker login gitea.mati-lab.online`; pulls private images. | (1) Gitea UI → Settings → PATs → revoke + re-issue (scope: `read:package`). (2) Update on Pi. (3) `docker login gitea...`. (4) PM. | (install) |
| **`network-pi-metrics` PAT** | Pi `/opt/mati-lab/network-pi-metrics/.env` | `homelab/gitea/pat-network-pi-metrics` | network-pi-metrics container pushing metrics back to Gitea (Phase 4 follow-up). | Same shape as above. | (install) |
| **CI repo secrets `REGISTRY_USER` / `REGISTRY_TOKEN`** | Gitea repo-level secrets (per repo) | `homelab/gitea/repo-secrets/<repo>` | CI pipelines pushing images. | Gitea UI → repo → Settings → Secrets → rotate per repo. | (Phase 4 install) |
| **Runner registration token** | One-shot; consumed at registration, then deleted | (none — ephemeral) | act_runner registration. | Re-register: Site Admin → Actions → Runners → new token; re-run runner registration playbook. | (install — one-shot, never reused) |

## TrueNAS

| Role | File on disk | PM label | Dependents | Procedure | Last rotated |
|---|---|---|---|---|---|
| **truenas_admin SSH key** | `~/.ssh/id_ed25519` (dev box, public part installed on NAS) | `homelab/nas/ssh-truenas-admin-pubkey` | All `ssh truenas_admin@192.168.1.65` calls in this repo, all `make` targets that touch the NAS. | (1) Generate new keypair. (2) Add public key to `truenas_admin` authorized_keys via UI. (3) Remove old. (4) PM (private only on dev box). | (install) |
| **root password** | NA (rare-use; prefer `truenas_admin` SSH) | `homelab/nas/root` | Console / IPMI break-glass. | UI → Credentials → Local Users → root → Edit. | (install) |

## Proxmox

| Role | File on disk | PM label | Dependents | Procedure | Last rotated |
|---|---|---|---|---|---|
| **API token id + secret** | Vault (`compute/*_vm/group_vars/all/vault.yml`) — encrypted | `homelab/proxmox/api-token` | Ansible playbooks for VM/LXC lifecycle (`compute/{ollama_vm,gitea_runner_vm,...}/`). | (1) Proxmox UI → Datacenter → Permissions → API Tokens → roll. (2) `ansible-vault edit vault.yml`. (3) PM. | (install) |
| **root@pam password** | NA | `homelab/proxmox/root` | Web UI break-glass when API tokens fail. | UI → root → Change password. | (install) |
| **OIDC realm `client-key`** | `/etc/pve/domains.cfg` on Proxmox (line `client-key <hex>` under `openid: authelia`) | `homelab/authelia/oidc-proxmox-clientsecret` (paired w/ Authelia row above — they MUST match) | Proxmox web SSO via Authelia OIDC. Mismatch → 401 on login. | See [`compute/proxmox_host/notes.md`](../compute/proxmox_host/notes.md) "OIDC integration" — rotate Authelia + `domains.cfg` together, then `make deploy-authelia` + `systemctl reload pveproxy`. | (install — Phase 4) |
| **Read-only API token (Homepage)** | `network/.env` on Pi (`PROXMOX_HOMEPAGE_TOKEN_ID=` and `PROXMOX_HOMEPAGE_TOKEN_SECRET=`); referenced by `widgets.yaml` proxmox block via `HOMEPAGE_VAR_PROXMOX_TOKEN_*` | `homelab/proxmox/homepage-readonly` | Homepage Proxmox widget (VM/LXC counts + node CPU/memory). Separate from the Ansible/`pve-exporter` token for cleaner audit + independent revocation. Token user `homepage@pve`, token id `dashboard`, role `PVEAuditor` at path `/`. | (1) Proxmox UI → Datacenter → Permissions → API Tokens → roll. (2) Edit `network/.env` on Pi. (3) `make deploy-homepage`. (4) PM. | pending mint (afternoon 2026-05-06) |

## Hermes Agent

| Role | File on disk | PM label | Dependents | Procedure | Last rotated |
|---|---|---|---|---|---|
| **Telegram bot token** | `/mnt/fast/databases/hermes/.env` (`TELEGRAM_BOT_TOKEN=`) on NAS | `homelab/openclaw/telegram-bot` (PM label kept from OpenClaw install for continuity; could be retitled to `homelab/hermes/telegram-bot` next rotation) | `@HermesMatiBot` (Telegram). | BotFather → `/revoke` + new. Edit `.env` on NAS, `midclt call app.redeploy hermes`. PM. | (BotFather install — preserved across OpenClaw → Hermes pivot 2026-05-01) |
| **Telegram allowed users** | `/mnt/fast/databases/hermes/.env` (`TELEGRAM_ALLOWED_USERS=`) | (no PM entry — list of numeric user IDs, not a secret) | Hermes Telegram allowlist. | Add comma-sep IDs in `.env`, `app.redeploy hermes`. | (install) |
| **Per-session dashboard tokens** | Ephemeral, Hermes-managed (embedded in dashboard HTML) | (none — managed in-band) | Per browser session at `https://hermes.mati-lab.online`. | New token issued each session; nothing to rotate manually. | (continuous) |
| **Alert relay bearer** (`relay_token`) | NAS `/mnt/fast/databases/hermes-alert-relay/secrets/relay_token` (568, 0400) + Pi `network/alertmanager/hermes-relay-token` (nobody, 0600, gitignored) + `HERMES_RELAY_TOKEN=` in `network/grafana/.env` on **both** the dev PC (deploy source) and the Pi | `homelab/hermes/alert-relay-token` | Alertmanager + Grafana → `hermes-alert-relay` (`:30265/alert`). Wrong/missing: relay answers 401, ntfy still gets every alert. | (1) Root on NAS: `openssl rand -hex 32` into the NAS file (0400, 568). (2) Stream it to the Pi token file and both `grafana/.env` copies without printing (see `nas/hermes-alert-relay/notes.md`). (3) `midclt call -j app.redeploy hermes-alert-relay`, `make deploy-alertmanager`, `make deploy-grafana`. (4) PM. | 2026-12-15 (minted on the NAS; never displayed) |
| **Webhook route secret** (`webhook_secret`) | NAS `/mnt/fast/databases/hermes-alert-relay/secrets/webhook_secret` (568, 0400) + Hermes `webhook_subscriptions.json` (route `homelab-alerts`) | `homelab/hermes/webhook-homelab-alerts` | Relay → Hermes HMAC V2 signature. Mismatch: Hermes answers 401 to the relay, nothing reaches Telegram. | (1) New value into the NAS file. (2) `hermes webhook subscribe homelab-alerts … --secret "$(cat <file>)"` as 568 (same flags as notes.md; updates in place). (3) `app.redeploy hermes-alert-relay`. (4) PM. | 2026-12-15 (minted on the NAS; never displayed) |

## qBittorrent

| Role | File on disk | PM label | Dependents | Procedure | Last rotated |
|---|---|---|---|---|---|
| **WebUI admin password** | qBit container config (in-app, persisted at `/mnt/fast/databases/qbittorrent-config/qBittorrent/qBittorrent.conf`) | `homelab/qbittorrent/admin` | qBittorrent UI login (LAN bypass; Authelia 2FA externally). | UI → Tools → Options → Web UI → password; or curl per `nas/qbittorrent/notes.md:87`. | 2026-XX-XX (post Phase 2 install) |

## vpn-stack (Gluetun / ProtonVPN)

| Role | File on disk | PM label | Dependents | Procedure | Last rotated |
|---|---|---|---|---|---|
| **ProtonVPN account** | account.proton.me login | `homelab/protonvpn/account` | Login required to (re)generate WireGuard configs in Proton's UI. | Reset via Proton UI / email recovery. | (subscription purchased 2026-05-01) |
| **WireGuard config (full `.conf`)** | per-device, regenerated in Proton UI | `homelab/protonvpn/wireguard-config-vpn-stack-nas` | Source of truth for the private key staged on NAS. | Proton UI → VPN → WireGuard → delete + re-create with same name. Re-stage on NAS. | 2026-05-01 |
| **WireGuard private key** | NAS `/mnt/fast/databases/vpn-stack/.env` `WIREGUARD_PRIVATE_KEY=` (root:root 0600) | `homelab/protonvpn/wireguard-private-key` | Gluetun's tunnel establishment. Loss = no VPN egress (killswitch holds → qBit/Prowlarr go silent). | (1) New WG config in Proton UI → copy `PrivateKey` value. (2) `read -rs KEY && ssh -t truenas_admin@nas 'sudo install -m 0600 -o root -g root /dev/stdin /mnt/fast/databases/vpn-stack/.env <<<"WIREGUARD_PRIVATE_KEY=$KEY"'`. (3) `app.redeploy vpn-stack`. (4) PM. (5) Verify Gluetun's public IP via `/v1/publicip/ip`. | 2026-05-01 |

## *arr stack (Sonarr / Radarr / Prowlarr / Bazarr)

| Role | File on disk | PM label | Dependents | Procedure | Last rotated |
|---|---|---|---|---|---|
| **Sonarr API key** | `/mnt/fast/databases/sonarr/config/config.xml` `<ApiKey>` | `homelab/sonarr/api-key` | Prowlarr `Apps → Sonarr`, Bazarr `sonarr.apikey`, future Jellyfin-Connect or scrapers. | (1) Sonarr UI → Settings → General → Security → API Key → regenerate. (2) Update Prowlarr `Apps → Sonarr → Edit → API Key`. (3) Update Bazarr settings (UI or config.yaml at `/mnt/fast/databases/bazarr/config/config/config.yaml` `sonarr.apikey`, then `app.stop bazarr && app.start bazarr`). (4) PM. | 2026-05-01 (issued at install) |
| **Radarr API key** | `/mnt/fast/databases/radarr/config/config.xml` `<ApiKey>` | `homelab/radarr/api-key` | Prowlarr `Apps → Radarr`, Bazarr `radarr.apikey`. | Same shape as Sonarr's, mutatis mutandis. | 2026-05-01 (issued at install) |
| **Prowlarr API key** | `/mnt/fast/databases/prowlarr/config/config.xml` `<ApiKey>` | `homelab/prowlarr/api-key` | (None today — no external apps reference Prowlarr's key. Will become load-bearing if a scraper / MCP / dashboard is added.) | Settings → General → Security → API Key → regenerate. PM. | 2026-05-01 (issued at install) |
| **Bazarr API key** | `/mnt/fast/databases/bazarr/config/config/config.yaml` `auth.apikey` | `homelab/bazarr/api-key` | (None today — Bazarr is a leaf consumer.) | Settings → General → Security → API Key (UI). PM. | 2026-05-01 (issued at install) |
| **Subtitle provider creds (per provider)** | Bazarr's settings DB / `config.yaml` block per provider | `homelab/bazarr/provider-<name>` (added when each provider is wired) | Bazarr subtitle pulls. | Bazarr UI → Settings → Providers → click provider → paste/rotate creds. PM. | (set per provider at first use) |
| **Indexer creds in Prowlarr (per private tracker)** | Prowlarr's settings DB | `homelab/prowlarr/indexer-<name>` (added when each tracker is wired) | Prowlarr indexer searches; downstream Sonarr/Radarr searches via Prowlarr. | Prowlarr UI → Indexers → click indexer → rotate creds (cookies / API keys). PM. Some private trackers reject qBit's `anonymous_mode=true`; flip per-tracker if rejected, not globally. | (set per tracker at first use) |
| **Subtitle provider creds (paid: opensubtitles VIP)** | opensubtitles.com account | `homelab/bazarr/provider-opensubtitlescom` | Bazarr subtitle pulls. Free tier: 5/day; VIP: 1000/day. | opensubtitles.com → Account → password reset. Bazarr → Settings → Providers → opensubtitlescom → re-paste. | 2026-05-01 (VIP purchased) |

## *arr stack — backups + automation

| Role | File on disk | PM label | Dependents | Procedure | Last rotated |
|---|---|---|---|---|---|
| **Recyclarr Kuma push URL** | NAS `/root/.backup-env` (`KUMA_URL_RECYCLARR_SYNC=`, root:root 600) | `homelab/uptime-kuma/push-recyclarr-sync` | Weekly recyclarr-sync heartbeat (Sun 04:30 UTC). | Mint new push monitor in Kuma UI; `read -rs URL && ssh ... "sudo sed -i '/^KUMA_URL_RECYCLARR_SYNC=/d' /root/.backup-env && sudo tee -a /root/.backup-env <<<\"KUMA_URL_RECYCLARR_SYNC=$URL\""`. PM. | 2026-05-01 (issued at install) |
| **`SONARR_API_KEY` / `RADARR_API_KEY` / `PROWLARR_API_KEY` / `BAZARR_API_KEY` env vars** | NAS `/root/.backup-env` (root:root 600) | (cleartext copies of the same `homelab/{sonarr,radarr,prowlarr,bazarr}/api-key` PM rows above) | `recyclarr-sync.sh` (Sonarr+Radarr) and `arr-config-backup.sh` (all four — API-issued backup ZIPs). | When rotating the *arr API key in its UI, also update the corresponding line in `/root/.backup-env`. PM stays the same row. | 2026-05-01 (initial stage) |

## Jellyseerr

| Role | File on disk | PM label | Dependents | Procedure | Last rotated |
|---|---|---|---|---|---|
| **Jellyseerr admin login** | n/a (delegates to Jellyfin user DB) | (uses `homelab/jellyfin/admin`) | Jellyseerr UI auth — first Jellyfin user is auto-promoted to Jellyseerr admin. | Rotates with the Jellyfin admin password; no separate Jellyseerr-side action. | n/a |
| **Jellyseerr API key** (only minted if a future automation needs it) | Settings → General → API Key (in `/mnt/fast/databases/jellyseerr/config/db/db.sqlite3`) | `homelab/jellyseerr/api-key` (when needed) | Whatever uses it — not load-bearing today. | UI → Settings → General → API Key → regenerate. PM. | (not minted as of install) |

## Obsidian (CouchDB + Syncthing)

| Role | File on disk | PM label | Dependents | Procedure | Last rotated |
|---|---|---|---|---|---|
| **CouchDB admin password** | App compose env `COUCHDB_PASSWORD` (via `app.update obsidian-couchdb`, full-blob replace) + NAS `/root/.backup-env` (`COUCHDB_ADMIN_USER`/`COUCHDB_ADMIN_PASSWORD`, consumed by the nightly `obsidian-couchdb-dump.sh` cron). **No longer embedded in the cron command** (was visible in `cronjob.query`/ps until 2026-09-06). | `homelab/obsidian/couchdb-admin` | Nightly `_all_docs` dump cron + CouchDB admin operations; **NOT** the LiveSync plugin (separate `livesync` user). | (1) New value. (2) `curl -u admin:<old> -X PUT http://127.0.0.1:30015/_node/_local/_config/admins/admin -d '"<new>"'` on NAS. (3) `app.update obsidian-couchdb` with the full compose blob, `COUCHDB_PASSWORD` swapped (fetch via `app.config`, edit, resubmit — never partial). (4) Update both lines in `/root/.backup-env`. (5) Verify: `curl -u admin:<new> http://127.0.0.1:30015/_up` + run the dump script. (6) PM. | 2026-09-06 (rotated during sweep; **re-rotate: value transited a Claude session**) |
| **CouchDB `livesync` user password** | CouchDB internal users DB (in-app) | `homelab/obsidian/couchdb-livesync` | obsidian-livesync plugin on every Obsidian client device. Embedded in the **setup URI** (per-device QR). | (1) Per `nas/obsidian/notes.md`, PUT new password to `_users`. (2) Re-issue setup URI. (3) Each device re-applies setup URI. (4) PM. | 2026-04-29 |
| **Syncthing GUI password** | Syncthing config (in-app) | `homelab/syncthing/gui` | Syncthing web UI (LAN bypass; Authelia 2FA externally). | UI → Settings → GUI → set password. | 2026-04-29 |
| **Setup URI (per-device)** | Per device — pasted into obsidian-livesync settings | `homelab/obsidian/setup-uri-<device>` | The CouchDB `livesync` password is *embedded* in this URI. | Regenerate when livesync password rotates. | (continuous) |

## Homebridge (decommissioned 2026-12-02)

The Pi 4 runs HAOS since 2026-12-01. Homebridge, its Caddy vhost, the NAS backup cron (21, deleted) and the drift check
are gone. **Leftover secrets to clean up, by the owner:** `HOMEBRIDGE_USERNAME`/`HOMEBRIDGE_PASSWORD` and
`KUMA_URL_HOMEBRIDGE` lines in NAS `/root/.backup-env`; `HOMEBRIDGE_*` in `network/.env` (Pi) and
`network/homepage/.env` (dev PC); PM rows `homelab/homebridge/*` and `homelab/uptime-kuma/push-homebridge-backup`
(archive or delete). The Govee and Daikin credentials reused in HA are tracked under Home Assistant (rotation:
followup HA.5).

## Home Assistant

HAOS on the Pi 4 (`192.168.1.155`), live since 2026-12-01 (Phase 4 of `ha/migration-plan.html`).

| Role | File on disk | PM label | Dependents | Procedure | Last rotated |
|---|---|---|---|---|---|
| **Owner account (password + TOTP)** | HA `.storage/auth*` on the Pi SSD (inside every HA backup) | `homelab/home-assistant/owner` | HA UI at `ha.mati-lab.online` (no Authelia in front, so this login + TOTP is the only gate) | Profile → Security → Change password. TOTP: disable + re-enable MFA module, re-scan. PM. | 2026-12-01 (issued at install) |
| **Backup encryption key** | HA backup config (`.storage/backup`); shown in Settings → System → Backups → emergency kit | `homelab/home-assistant/backup-encryption-key` | **Only way to restore any HA backup** on the NAS (`bulk/backups/homeassistant`). Loss = unrecoverable backups. Keep a printed copy offline. | Backups → Configure → Change encryption key → download the new emergency kit → PM. Old backups stay readable only with the old key, so keep the old PM entry until they age out (14 days). | pending (set with automatic backups) |
| **Mosquitto users `z2m`, `govee2mqtt`, `homeassistant`** | Mosquitto app config on the Pi (in HA backups) | `homelab/home-assistant/mqtt-<user>` | Zigbee2MQTT (`z2m`), govee2mqtt (`govee2mqtt`), HA MQTT integration (`homeassistant`) | Change the password in the Mosquitto app config → restart it → update the matching client app/integration → PM. | 2026-12-01 (issued at install) |
| **Long-lived token for Homepage** | Dev PC `network/homepage/.env` (`HA_TOKEN=`), copied to the Pi by `make deploy-homepage` | `homelab/home-assistant/homepage-token` | Homepage "Home Assistant" tile | Create a new token in HA → replace `HA_TOKEN=` in the **dev PC** `.env` (the Pi copy is overwritten on every deploy) → `make deploy-homepage` + restart Homepage → delete the old token. | 2026-12-01 |
| **Long-lived token for Prometheus** | Network Pi `/opt/prometheus-secrets/ha_token` (outside the repo; owner 65534, mode 0400), bind-mounted read-only into the `prometheus` container | `homelab/home-assistant/prometheus-token` | Prometheus job `home-assistant` (`/api/prometheus`) → Grafana "Home Assistant" dashboard. Without it: target down, `ScrapeTargetDown` fires after 5 min. | Create a new token in HA (profile → Security, name `prometheus-pi`) → on the Pi: `read -rs T` then write it to the file (see `network/prometheus/notes.md`) → `docker restart prometheus` not needed (file is read per scrape) → check the target is up → delete the old token. | 2026-12-05 |
| **Govee API key** (reused from Homebridge) | govee2mqtt app options on the Pi (in HA backups) | (same as the Homebridge Govee entry) | govee2mqtt | Govee app → profile → Apply for API key → paste into the app options → restart the app. Rotate at Phase 9 per the plan. | reused 2026-12-01 |
| **Daikin developer app client ID/secret** (reused from Homebridge) | HA application credentials (`.storage/application_credentials`, in backups) | (same as the Homebridge Daikin entry) | Daikin Onecta integration | Daikin developer portal → app → regenerate secret → HA Settings → Devices & services → ⋮ Application credentials → replace → reauthenticate Onecta. | reused 2026-12-01 |
| **Long-lived token for Claude Code MCP** | Dev PC `~/.claude.json` (`home-assistant` MCP server header) | `homelab/home-assistant/claude-code-mcp-token` (optional) | `home-assistant` MCP server in Claude Code (`/api/mcp`) | Profile → Security → Long-lived access tokens: create new, `claude mcp remove home-assistant` + `claude mcp add --transport http home-assistant https://ha.mati-lab.online/api/mcp --header "Authorization: Bearer <token>"`, delete the old token. | 2026-12-01 |
| **Long-lived token for Hermes MCP** | NAS Hermes `$HERMES_HOME/.env` (`HA_MCP_TOKEN=`, 568, 0600), referenced as `Bearer ${HA_MCP_TOKEN}` in `config.yaml` `mcp_servers.home-assistant` | `homelab/home-assistant/hermes-mcp-token` | Hermes read-only HA tools (`/api/mcp`, tool allow-list + `trust: untrusted`) | Profile → Security → create `hermes-nas` token → user writes it to NAS `/tmp/ha_mcp_token` via `read -rs` (see `nas/hermes-agent/notes.md`) → root channel replaces the `HA_MCP_TOKEN=` line → `app.redeploy hermes-agent` → delete the old token. | live 2026-12-17 |

## Dev PC

| Role | File on disk | PM label | Dependents | Procedure | Last rotated |
|---|---|---|---|---|---|
| **Restic repo password** | Dev PC `~/.config/restic/repo-password` (0600) | `homelab/dev-pc/restic-repo-password` | Decrypts the entire dev-PC restic repo (`~/Projects`, `~/.claude`, `~/.ssh`, dotfiles). **Loss = unrecoverable backups** — same property as the NAS dump passphrase (intentional: the repo password is meaningful precisely because PM is the only holder). | Restic supports adding a second password to the repo before retiring the old one: (1) `restic key add` (paste new). (2) Replace contents of `~/.config/restic/repo-password`. (3) `restic key remove <old-id>`. (4) PM. | 2026-05-04 (issued at install) |

## Sentinel Trader (compute) — DECOMMISSIONED 2026-09-06

The VM (192.168.1.202) no longer exists on Proxmox (gone since ~2026-05).
The `.env` died with it, but the credentials themselves may still be live at
their providers — **revoke, don't just delete the PM rows**:
`homelab/sentinel-trader/anthropic` (console.anthropic.com → disable key),
`homelab/sentinel-trader/telegram` (BotFather `/revoke`),
`homelab/sentinel-trader/xtb` (XTB portal password change if it was a real
account). Provisioning code remains at `compute/sentinel_trader_vm/` for a
future rebuild.

## Gitea Runner VM

| Role | File on disk | PM label | Dependents | Procedure | Last rotated |
|---|---|---|---|---|---|
| **VM root password** | `compute/gitea_runner_vm/group_vars/all/vault.yml` (Ansible-vault encrypted) | `homelab/gitea-runner-vm/root` | Console + Ansible bootstrap. | `ansible-vault edit vault.yml`. | (install) |
| **Runner registration token** | One-shot (consumed at register, then deleted) | (none) | act_runner identity. | Re-register on Gitea Site Admin → Actions → Runners. | (install) |

## Gitea Runner — MacBook (conditional)

| Role | File on disk | PM label | Dependents | Procedure | Last rotated |
|---|---|---|---|---|---|
| **Runner credential (`.runner`)** | Mac `~/.config/act_runner/.runner` (written at registration; runner token/UUID) | (none — regenerate, don't back up) | `macbook-arm64` runner identity. Loss/leak = delete the runner in Site Admin → Actions → Runners, re-register with a fresh one-shot token (command in `compute/gitea_runner_mac/notes.md`). | Delete stale runner in UI → mint one-shot token → `act_runner register --no-interactive …`. Never commit `.runner`. | (pending first registration) |

---

## Vaultwarden (the password manager itself)

| Role | File on disk | PM label | Dependents | Procedure | Last rotated |
|---|---|---|---|---|---|
| **Master password** | Nowhere on disk. Memory + paper recovery kit. | (none: it unlocks the PM) | Every `homelab/*` item. **Loss = loss of the vault** (zero-knowledge; backups can't decrypt without it). | Web vault → Settings → Security → Master password. Re-login every client. Update the paper copy. Don't rotate casually. | (pending install) |
| **2FA (TOTP) seed + recovery code** | Authenticator app; recovery code on the paper kit | (none) | Vaultwarden login. | Web vault → Settings → Security → Two-step login → re-enrol; save the new recovery code. | (pending install) |
| **Postgres password** | NAS `/mnt/fast/databases/vaultwarden-apply/values.conf` (root 600) → app value `db_password` (inside `DATABASE_URL`) | `homelab/vaultwarden/db-password` | Vaultwarden ↔ bundled Postgres. | (1) `openssl rand -hex 32`. (2) `docker exec ix-vaultwarden-postgres-1 psql -U vaultwarden -c "ALTER USER vaultwarden PASSWORD '<new>'"`. (3) Update `values.conf`. (4) `nas/vaultwarden/deploy.sh update`. (5) PM. | (pending install) |
| **Admin token** | None: `/admin` disabled (`admin_token: ""`) | `homelab/vaultwarden/admin-token` (only while break-glass is active) | Nothing. | Break-glass procedure in `vaultwarden/notes.md`; remove afterwards. | n/a |
| **Kuma push URL — `vaultwarden-dump`** | NAS `/root/.backup-env` (`KUMA_URL_VAULTWARDEN_DUMP=`, root:root 600) | `homelab/uptime-kuma/push-vaultwarden-dump` | `vaultwarden-backup.sh` nightly heartbeat. | Same shape as `arr-config-backup`. | (pending install) |

---

## Frigate (NVR, nas/frigate)

All generated on the NAS with `openssl rand -hex 20` (never printed) into `/home/truenas_admin/.deploy/frigate-secrets/values.conf`. `nas/frigate/apply.sh` substitutes the `__FROM_PM__` placeholders in `app-config.json` into `FRIGATE_*` env vars at deploy time. Copy each into Vaultwarden once, from **your own** terminal: `ssh truenas_admin@192.168.1.65 'cat /home/truenas_admin/.deploy/frigate-secrets/values.conf'`. The initial Frigate admin password printed to the container log (so also in Loki) was rotated within minutes of the first start on 2026-12-01 and no longer works.

| Role | File on disk | PM label | Dependents | Procedure | Last rotated |
|---|---|---|---|---|---|
| **Frigate `admin` UI user** | NAS `/home/truenas_admin/.deploy/frigate-secrets/values.conf` (truenas_admin 600) | `homelab/frigate/admin-password` | Browser logins at `frigate.mati-lab.online` (behind Authelia). | Frigate UI → Settings → Users → admin → change password; update `values.conf` + PM. | 2026-12-01 |
| **Frigate `homeassistant` user** | NAS `/home/truenas_admin/.deploy/frigate-secrets/values.conf` (truenas_admin 600) | `homelab/frigate/ha-password` | HA Frigate integration (`http://192.168.1.65:30193`). | Frigate UI → Users → change; HA → Frigate integration → Reconfigure; `values.conf` + PM. | 2026-12-01 |
| **MQTT `frigate` login** | NAS `/home/truenas_admin/.deploy/frigate-secrets/values.conf` (truenas_admin 600) → env `FRIGATE_MQTT_PASSWORD`; HA Mosquitto app option `logins[]` | `homelab/frigate/mqtt-password` | Frigate → HA Mosquitto (events, `frigate/reviews` → notification automation). | Generate; set in Mosquitto app options (`logins`), restart Mosquitto; update `values.conf`; `nas/frigate/deploy.sh update`; update the HA Frigate RTSP URL template. | 2026-12-01 |
| **Protect RTSPS stream aliases (high, medium)** | NAS `/home/truenas_admin/.deploy/frigate-secrets/values.conf` (truenas_admin 600) → env `FRIGATE_PROTECT_ALIAS_HIGH` / `_MEDIUM` | `homelab/frigate/protect-alias-high`, `homelab/frigate/protect-alias-medium` | Frigate go2rtc → `rtspx://192.168.1.1:7441/<alias>`; **medium alias also in HA → Frigate integration → RTSP URL template** (`rtsps://…?enableSrtp`, HA live view). Bearer tokens: anyone with the alias can watch the stream from the LAN. | Protect integration API: `DELETE` then `POST /proxy/protect/integration/v1/cameras/<id>/rtsps-stream` `{"qualities":["high","medium"]}`; update `values.conf`; `nas/frigate/deploy.sh update`. | 2026-12-01 |

---

## Budget (Actual Budget, nas/budget)

All of these are generated on the NAS by `nas/budget/init-secrets.sh` (hex values, never printed) into `/mnt/fast/databases/budget/secrets/` (owner truenas_admin, dir 0700, files 0600). Compose `env_file` entries wire them into the containers. Copy each one into Vaultwarden once: in **your own** terminal (not through Claude), run `ssh truenas_admin@192.168.1.65 'cat /mnt/fast/databases/budget/secrets/actual.env'`, and the same for `db.env` and `llm.env`. The dir is included in the `fast/databases/budget` snapshots (tasks 27/28).

| Role | File on disk | PM label | Dependents | Procedure | Last rotated |
|---|---|---|---|---|---|
| **Actual server password** | `secrets/actual.env` (`ACTUAL_PASSWORD=`) | `homelab/budget/actual-password` | Your login at `budget.mati-lab.online` (behind Authelia), budget-worker, actual-ai. | Change it in the Actual UI (Settings → Server → Change password). Since 26.11 this requires the current password and signs **every** session out. Then put the same value in `actual.env` and run `nas/budget/deploy.sh update` so the worker and actual-ai log in again. | 2026-11-10 |
| **Budget Postgres password** | `secrets/db.env` (`POSTGRES_PASSWORD=`, also inside `DATABASE_URL=`) | `homelab/budget/postgres` | budget-worker ↔ budget-db. | Postgres only reads it when it initialises an empty pgdata. To rotate: `ALTER USER budget PASSWORD '…'` in `ix-budget-budget-db-1` (root channel), edit both lines, `deploy.sh update`. Or stop the app, empty `pgdata/`, set the new value and start it again; the mirror rebuilds itself within 30 min. | 2026-11-10 |
| **Grafana read-only role `grafana_ro`** | `secrets/db.env` (`GRAFANA_RO_PASSWORD=`); dev-PC copy in `network/grafana/.env` (`BUDGET_PG_RO_PASSWORD=`), copied to the Pi by `make deploy-grafana` | `homelab/budget/grafana-ro` | Grafana datasource `budget-postgres` (dashboard + 3 alert rules). | Edit `db.env` → `deploy.sh update` (the worker's `migrate` re-applies the password at start) → `bash nas/budget/sync-grafana-secret.sh` → `cd network && make deploy-grafana`. | 2026-11-10 |
| **LiteLLM virtual key `budget`** | `secrets/llm.env` (`OPENAI_API_KEY=`) | `homelab/litellm/budget` | actual-ai → LiteLLM alias `budget-classifier`. The key is scoped to that alias only, with a $1/30d budget (the local models cost 0). | LiteLLM `/key/regenerate/key_alias/budget` (master key), write the new value into `llm.env`, `deploy.sh update`. | 2026-11-10 |
| **Enable Banking application private key (.pem)** | Uploaded into Actual (stored in `actual-data/server-files/account.sqlite`), plus the downloaded .pem file itself | `homelab/budget/enable-banking-app` (attach the .pem; username = Application ID) | Bank sync for every linked mBank account. | Enable Banking Control Panel → app → new key → re-upload in Actual (More → Bank Sync → Enable Banking). **One app per Actual server**: registering a second app replaces the first and breaks existing links. | — (pending setup) |
| **Kuma push URL `budget-export`** | `secrets/kuma.env` (`KUMA_PUSH_URL=`, optional file) | `homelab/uptime-kuma/push-budget-export` | Worker heartbeat after each successful export. | Kuma UI → regenerate → update the file → `deploy.sh update`. | — (pending) |

## Backups

| Role | File on disk | PM label | Dependents | Procedure | Last rotated |
|---|---|---|---|---|---|
| **Backup encryption passphrase** | NAS `/mnt/bulk/backups/.secrets/dump-passphrase` (root:root 600) | `homelab/backups/dump-passphrase` | Every cron under `nas/backup-jobs/*.sh` (`gpg --symmetric --passphrase-file ...`), now including `arr-config-backup.sh`. **Loss = unrecoverable backups (intentional security property — encryption is meaningful precisely because the only key holder is the password manager).** | (1) `openssl rand -base64 48` for new value. (2) **Decrypt + re-encrypt every existing dump under `bulk/backups/{gitea,litellm,hermes,arr,vaultwarden}*` with the new passphrase** — they were written under the old one. (3) Re-stage via `bash nas/backup-jobs/stage-passphrase.sh` (silent prompt + stdin pipe). (4) Update PM. | 2026-04-30 (issued at Phase 8 install) |
| **Kuma push URL — `arr-config-backup`** | NAS `/root/.backup-env` (`KUMA_URL_ARR_CONFIG=`, root:root 600) | `homelab/uptime-kuma/push-arr-config-backup` | `arr-config-backup.sh` weekly heartbeat. | Mint a new push monitor in Kuma UI; copy the bare URL (strip query string per `feedback_kuma_push_url_query_string`). Stage via `read -rs URL && ssh truenas_admin@nas "sudo tee -a /root/.backup-env <<<\"KUMA_URL_ARR_CONFIG=$URL\""`. PM. | 2026-05-01 (issued at install) |
| **Kuma push URL — `dev-pc-restic`** | Dev PC `~/.config/restic/kuma-push-url` (mode 0600) | `homelab/uptime-kuma/push-dev-pc-restic` | `restic-backup.sh` (dev PC, daily heartbeat). | Mint push monitor in Kuma UI (interval 86400s); paste bare URL into the file via `compute/dev_pc/backup/install.sh`. PM. | 2026-05-04 (issued at install) |

## Cross-references

- LiteLLM `/key/generate` curl pattern: [`litellm/notes.md`](litellm/notes.md) "Virtual keys" section (added in Phase 7 Task 9).
- TrueNAS Custom App `app.update` replacement footgun: [feedback memory `feedback_truenas_app_update_replaces`].
- ntfy post-install setup: [reference memory `reference_ntfy_post_install`].
- Caddyfile bind-mount + reload nuance: [feedback memory `feedback_caddy_bind_mount_recreate`].

## What this file is NOT

- A backup. Password manager is the backup; this file is the index.
- A list of *every* secret. Ephemeral / per-session tokens (OpenClaw dashboard URL, OAuth state cookies, JWT access tokens) are not here.
- Secret values. Ever.

## Adding a row

When you ship a new service, before its first `make deploy` runs:
1. Decide the secret's name + scope.
2. Generate the value.
3. Save in PM under `homelab/<service>/<role>`.
4. Add a row here with empty Last rotated.
5. Reference this row from the service's `notes.md`.

If step 5 is hard to phrase, the secret probably doesn't need to exist.

