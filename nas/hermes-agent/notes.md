# Hermes Agent (NAS) — catalogue app

TrueNAS Scale **catalogue app** `hermes-agent` (train `community`, chart
version `1.0.52`, image `nousresearch/hermes-agent:v1.0.4`, Python 3.14.9;
upgraded from v0.23.6 / chart 1.0.48 on 2026-12-15 — see "v1.0 upgrade" below). Replaces the
bespoke Custom App formerly at `nas/hermes/`, which was **deleted via the UI
on 2026-07-31** (no longer a rollback target — see `nas/hermes/notes.md`).
Single `gateway run` container; no separate dashboard
sidecar service — the catalogue chart serves the dashboard from the same
container on its own published port.

The `hermes-investor` plugin is **not baked into the image**. It's built as a
standalone bundle (`uv pip install --target`, matching the image's Python ABI)
on a read-only bind mount, and discovered through a 2-file **directory-plugin
shim** in `/opt/data/plugins/hermes-investor/` (not `PYTHONPATH` — Hermes
v0.22.5+ discards it) — see "Plugin bundle" below. Deploy artifacts and rationale: see "Plan + spec"
at the bottom.

## Endpoints

- **Direct (LAN):** `http://192.168.1.65:30262` — dashboard, published from
  `network.dashboard_port` in `app-config.json`. Redirects to the Authelia OIDC
  login; there is no unauthenticated path any more (see the auth section below).
- **Gateway API:** `http://192.168.1.65:30264` — `/health` returns 200. This is
  the port to health-check; `:30262` answers 302, not 200.
- **Through Caddy + Authelia 2FA:** `https://hermes.mati-lab.online` →
  `192.168.1.65:30262` (unchanged from the bespoke app — same Caddy vhost).
- **Telegram:** `@HermesMatiBot` — same bot, token migrates from the old
  app's `.env` to this app's `TELEGRAM_BOT_TOKEN` env var (PM
  `homelab/openclaw/telegram-bot`, same entry the bespoke app used).

## Dashboard auth — Authelia OIDC (SSO)

**Upstream removed the insecure-dashboard escape hatch.** From v2026.9.7 the
dashboard refuses to bind a non-loopback address unless an auth provider is
registered:

> Refusing to bind dashboard to 0.0.0.0 — the auth gate engages on non-loopback
> binds (0.0.0.0), but no auth providers are registered.
> There is no unauthenticated public-dashboard option.

Fronting it with Authelia does not satisfy this — Hermes explicitly rejects the
"a local reverse proxy reaches a loopback backend" argument. The old
`enable_insecure_dashboard_access: true` option is gone from the chart, replaced
by `enable_basic_auth`.

**Failure mode when this is unconfigured:** the dashboard process starts, refuses
to bind, and loops. Docker still *publishes* host port 30262, so the port looks
open in `ss -tlnp` while nothing is behind it — connections are refused and Caddy
returns **502**. Confirmed from the NAS itself: `127.0.0.1:30262` also refuses.
This bit us between the chart upgrade and 2026-09-10.

We use the bundled generic OIDC provider (`plugins/dashboard_auth/self_hosted`)
against Authelia rather than `enable_basic_auth`, so the dashboard is real SSO
instead of a second password behind the one Authelia already asks for.

Configured through `additional_envs` (the chart exposes no OIDC options):

| Env | Value |
|---|---|
| `HERMES_DASHBOARD_PUBLIC_URL` | `https://hermes.mati-lab.online` |
| `HERMES_DASHBOARD_OIDC_ISSUER` | `https://authelia.mati-lab.online` |
| `HERMES_DASHBOARD_OIDC_CLIENT_ID` | `hermes-dashboard` |

`HERMES_DASHBOARD_PUBLIC_URL` is **required**: the redirect URI is derived as
`<public_url>/auth/callback`, and without it Hermes builds the callback from the
request host, which Authelia then rejects as a mismatch.

The Authelia side is a **public PKCE client** in
`network/authelia/configuration.yml` (`public: true`, `require_pkce: true`,
`pkce_challenge_method: S256`, `token_endpoint_auth_method: none`). Public means
**no client secret exists** — nothing to store in the password manager, nothing
to rotate, no row in `nas/secrets-inventory.md`. The plugin authenticates the
token endpoint with the PKCE verifier alone.

Verify the wiring without a browser:

```bash
curl -s http://192.168.1.65:30262/api/auth/providers
# {"providers":[{"name":"self-hosted","display_name":"Self-Hosted OIDC",...}]}
curl -s -o /dev/null -w '%{redirect_url}\n' \
  'http://192.168.1.65:30262/auth/login?provider=self-hosted&next=%2F'
# https://authelia.mati-lab.online/api/oidc/authorization?...&code_challenge_method=S256
```

`enable_basic_auth` stays `false`. Turning it on would add a second credential
in front of the same dashboard; it's the fallback if the OIDC plugin is ever
dropped upstream.


## App layout

One catalogue-managed container (`gateway run`) — the chart's own compose
handles the gateway + dashboard process split internally; we don't author
`custom_compose_config` for this app. Configuration is entirely through the
`values` dict in `app-config.json`, matching the app's `questions.yaml`
schema (verified shape documented inline in `app-config.json`'s sibling task
brief / the migration spec below).

## Runtime UID: `run_as` = 568 (since chart 1.0.19)

Chart **1.0.19** (auto-upgraded 2026-08-25 18:17 UTC) added a `run_as` field
defaulting to **568:568**. On start the container logs `[stage2] Changing
hermes UID to 568` and re-owns `/opt/data` to UID 568 (group left at 10000,
dirs `750`, files `644`). The earlier "native UID 10000" model no longer
applies; the tables below that say `10000:10000` describe the original
pre-create state, the live tree is now `568`-owned.

Consequence: anything else writing into the Hermes data tree must run as 568.
`investor-dashboard` was switched to `user: "568:568"` on 2026-09-24 after a
month of silent failures (see `nas/investor-dashboard/notes.md`). Still do
**not** set `HERMES_UID`/`HERMES_GID` env vars; control the UID via `run_as`
only, and if you ever change it, change the dashboard's `user` to match.

## ⚠️ Upgrade trap: `gateway_key` must be ≥16 chars before `app.upgrade`

Chart **1.0.9** added a validation rule: `hermes_agent.gateway_key` must be at
least 16 characters. `midclt call -j app.upgrade hermes-agent` **stops the
container first, then runs validation** — so if `gateway_key` is shorter, the
upgrade aborts with `[EINVAL] hermes_agent.gateway_key: String should have at
least 16 characters` and leaves the app **STOPPED** (catalogue apps do not
auto-restart from stopped). This is exactly what caused the **2026-07-21 →
2026-07-31 outage** (10 days down, which also failed every nightly
`hermes-backup` cron → the repeating cron alerts).

**Before any `app.upgrade`, ensure `gateway_key` is ≥16 chars.** Rotating it
is a `midclt call -j app.update hermes-agent` on the full `hermes_agent` values
group (remember: `app.update` **replaces** the nested group — include every
sibling field or they zero out). `gateway_key` is a secret; changing it affects
anything authenticating to the Hermes gateway. Resolved 2026-07-31 by rotating
14 → 32 chars, then upgrading cleanly to 1.0.9.

## ⚠️ Upgrade trap: root-owned files in `/opt/data` crash-loop the gateway

Image **v0.22.4** (chart 1.0.33, 2026-10-22) added per-install state under
`/opt/data/installs/<id>/`, and **v0.22.5** (chart 1.0.34, auto-upgraded
2026-10-27 08:00) made the gateway take `installs/<id>/.install.lock`
(`O_RDWR`) at startup. Our nightly `hermes-backup.sh` ran `docker exec`
**as root** (no `-u`), so on 2026-10-23 its `hermes backup` created that
lock `root:568 0600`. After the upgrade the runtime UID 568 got EACCES,
logged `hermes: install state is not writable by this user (...install.lock)`
×3, and s6 tore the container down every ~60 s. The app sat in `DEPLOYING`
until **2026-10-29**, and the 10-28/10-29 backups failed (`container is
restarting`).

Fix: chown every non-568 path under `/mnt/fast/databases/hermes/data` to
`568:568` (root via the temp-cron channel — `find ... ! -uid 568 -exec chown
568:568 {} +`; `.backup.lock` from 2026-08-26 was root-owned too). The
container came up on the next restart cycle without a redeploy. Recurrence is
prevented by `docker exec -u 568:568` in `nas/backup-jobs/hermes-backup.sh`.

**Rule:** anything that runs the `hermes` CLI inside the container must use
`docker exec -u 568:568`. Quick check before or after an upgrade:
`find /mnt/fast/databases/hermes/data ! -uid 568` (as root) should print nothing.

The same image bump also broke the `hermes-investor` plugin: the bundle was
built against the pre-v0.22.4 Python, and it failed with `No module named
'pydantic_core._pydantic_core'`, which also skips the
`hermes-investor-daily-watch` cron. Rebuild it after every image bump (see
"Plugin bundle" below). Since v0.22.5, `uv` is no longer on `PATH` in the
image (`/opt/hermes/tools/uv-<ver>/uv`); the build script handles that as of
hermes-investor `fix/bundle-uv-path`.

## ⚠️ Upgrade trap: v0.22.5 discards `PYTHONPATH` — plugin silently dead 10-22 → 11-03

The 10-29 bundle rebuild above fixed the ABI error but the plugin **still**
did not load: v0.22.5's launcher rebuilds the interpreter path itself
(`/opt/hermes/.venv/bin/hermes` → `unset PYTHONPATH PYTHONHOME; export
PYTHONPATH="$REPO:$SITE"`; `hermes_cli/_launchers.py` pops it and runs
`python -I`). The gateway process ran with
`PYTHONPATH=/opt/hermes/.:/opt/hermes/.venv/lib/python3.14/site-packages`
(read from `/proc/<pid>/environ` as UID 568), so `/opt/investor-sp` and its
`hermes_agent.plugins` entry point were invisible (`entrypoints: 0
manifest(s)` under `HERMES_PLUGINS_DEBUG=1`). Every investor cron from
2026-10-22 to 2026-11-03 logged `cron.scheduler: … skill not found, skipping
— Skill 'hermes-investor:…' not found` and the LLM improvised a reply
without tools. The 10-29 verification (`PYTHONPATH=/opt/investor-sp python
-c "import …"`) passed because it bypassed the launcher.

Fix (live 2026-11-03 23:34 UTC): the directory-plugin shim + `plugins.load_timeout_seconds: 60`
described under "Plugin bundle", then `app.redeploy`. **Verify only with
`docker exec -u 568 ix-hermes-agent-hermes-agent-1 hermes plugins list`**
(root channel) — it must print `hermes-investor │ enabled │ … │ user`. A
Grafana alert (`hermes-investor-plugin-missing`) now pages ntfy on the
`skill not found, skipping` line or a plugin load error.

## v1.0 upgrade (2026-12-15) — what changed for us

v0.23.6 → **v1.0.4** (chart 1.0.48 → 1.0.52) went through `app.upgrade`
cleanly: ~80 s in `DEPLOYING`, then healthy with 0 restarts, Telegram
reconnected, OIDC dashboard and `/health` unchanged, and the
`hermes-investor` shim loaded (30 tools, 14 skills). Python stayed 3.14.9, so
the plugin bundle did not need a rebuild. A rollback snapshot was taken first:
`fast/databases@pre-hermes-v1.0.4-20261215` (the Hermes data dir is a plain
directory, not its own dataset). Delete it once v1.0 has soaked.

Things v1.0 does that are worth knowing:

- **Default catalogue plugins auto-install on upgrade / `hermes update`.**
  This upgrade pulled in `google`, `qqbot` and `weixin` (the messaging
  platforms moved out of core). `qqbot` and `weixin` are unused and were
  **disabled** (`hermes plugins disable <name>`). Check
  `hermes plugins list --plain --no-bundled` after every upgrade for new
  arrivals. Catalogue plugins also auto-update by default now.
- **`hermes plugins validate <path>`** is new and stricter than the loader. It
  checks the manifest against what `register()` really does, and runs a
  security scan. The investor plugin loaded but failed it (manifest drift +
  a `plugin.yaml` symlink flagged `symlink_escape`), fixed in
  hermes-investor#100. Run it after every bundle deploy:
  `docker exec -u 568:568 ix-hermes-agent-hermes-agent-1 hermes plugins validate /opt/data/plugins/hermes-investor`.
- **`session_reset` (idle/daily conversation resets) is inert.** The gateway now
  warns `session_reset.mode: both is no longer applied`. Upstream actually
  removed the timers in v2026.9.11, so this was already true on v0.23.6; v1.0
  only started saying so. Restoring them needs the **community** plugin
  `hermes-session-reset-policy` (fastfinge, MIT; reviewed 2026-12-15, looks
  careful: lazy reset on the next inbound message, goes through the `/new`
  funnel). It was installed, reviewed and **removed again**: enabling it would
  change long-standing behaviour, so it's the owner's call. Install +
  `hermes plugins enable hermes-session-reset-policy` if wanted.
- Webhook senders must use `X-Webhook-Signature-V2` + `X-Webhook-Timestamp`
  (old header → 401). We have no Hermes webhook senders.
- Dashboard chats now run in the gateway by default (`dashboard.sessions:
  legacy` restores the old in-process mode). Plugin API dropped `SessionDB` /
  `hermes_state`; the investor plugin uses neither.
- Unchanged and still relied on: `/opt/hermes/.venv/bin/hermes` (backup
  script's absolute path), `hermes backup -o`, `hermes plugins list`, the
  OIDC env vars, `plugins.load_timeout_seconds`, the cron output layout
  `cron/output/<job_id>/<ts>.md`.

## v1.0 features in use (2026-12-15)

Set with `hermes config set` / `hermes cron edit` as UID 568, which takes v1.0's
config-write lock (don't hand-edit `config.yaml` while the gateway runs). Backup
from before these changes: `config.yaml.bak-20261215-pre-v1-features`.

| Setting | Value | Why |
|---|---|---|
| `delegation.max_iterations` | `60` | v1.0 removed the 250-step cap on subagents (default is now unlimited). 60 matches `agent.max_turns`, so a looping child can't burn the LiteLLM budget. |
| `providers.mati-litellm.models.{agent-default,agent-smart}.prompt_caching` | `true` | **The big one.** With `provider: custom` and a model alias that isn't named "claude", Hermes sent no cache markers, so only LiteLLM's system-prompt injection cached anything. Declaring the capability on the route (matched by `base_url`) makes Hermes mark the conversation too. Measured: cached input went from flat ~19k (26% of a 73k daily-watch call) to 94–96% of every call. Tool messages through LiteLLM: no 400s (tested). |
| `prompt_caching.cache_ttl` | `auto` | 1h tier for human chats (Telegram replies minutes apart), 5m for cron/webhook/one-shots. Was pinned to `5m`. |
| `compression.idle_compact_after_seconds` | `1800` | A chat resumed after 30 min idle is compacted before the first reply instead of re-reading stale history. |
| `plugins.auto_apply` | `false` | v1.0 auto-applies catalogue plugin updates by default. Upgrades stay deliberate. |
| cron `reasoning_effort` | low: daily-watch, outcomes, release-watcher · medium: weekly-digest, discovery, discovery-audit, speculative · high: monthly standard/retirement | Both aliases are Claude Sonnet 5 via LiteLLM; thinking tokens are output tokens. Script-only jobs (tracker, BIP, budget-guard) don't use an LLM. |
| `platforms.webhook` | enabled, port 8644 (not published) | Route `homelab-alerts` for `nas/hermes-alert-relay`. |
| API server `:30264` | allow-listed to Pi + dev PC | `nas/firewall/`. |
| `platforms.telegram.extra.dm_topics` | Investor 2278, Budget 2280, Watchers 2282, Homelab 2284 | One DM topic per job family (Threaded Mode on in the BotFather **Mini App**). Cron `deliver: telegram:<home chat>:<thread_id>`. The webhook route has `deliver_extra.thread_id` (no CLI flag; edit `webhook_subscriptions.json`). Topics are created only when the Telegram adapter starts, so after changing the list run `app.redeploy hermes-agent`; a no-op `config set` won't recreate them. |

Already present before v1.0 and still working: MCP servers `vault-rag`
(`:30019`) and `qbittorrent` (`:30020`).

### Read-only Home Assistant MCP (live 2026-12-17)

Token: HA long-lived token `hermes-nas` (inventory row "Long-lived token for Hermes
MCP"). The user wrote it once on the NAS (`read -rs T; printf '%s' "$T" >
/tmp/ha_mcp_token`); a root-channel script put `HA_MCP_TOKEN=` in
`/mnt/fast/databases/hermes/data/.env` (568, 0600) and removed the temp file.
Hermes expands `${HA_MCP_TOKEN}` from that `.env` at startup, so a token change
needs `app.redeploy hermes-agent`.

`config.yaml` entry (written with `hermes_cli.config.load_config/save_config` inside
the container: `hermes config set` can't write the include list):

```yaml
mcp_servers:
  home-assistant:
    url: http://192.168.1.155/api/mcp
    timeout: 30
    trust: untrusted          # anything but "full" is untrusted (fail-closed)
    headers:
      Authorization: Bearer ${HA_MCP_TOKEN}
    tools:
      include:                # exact names or fnmatch globs; include wins over exclude
        - homeassistant__GetLiveContext
        - llm__GetDateTime
        - history__*          # get_history, search_statistics
        - search__search
        - spook__get_states
        - spook__timeline
        - spook__why
        - spook__why_not
        - system_log__get_entries
        - repairs__get_issues
```

The server offers ~271 tools; the gateway registers 15: the 11 above plus Hermes's
generic `list_resources`, `read_resource`, `list_prompts` and `get_prompt`. Check with
`grep "home-assistant' (HTTP): registered" $HERMES_HOME/logs/agent.log`.
`hermes mcp test home-assistant` lists every server tool (no filter applied), so don't
read it as the registered set.

No `call_action`, intents, `config__*` or `spook__*` writes: Hermes reads Telegram and
web content, so prompt injection must never reach the house. Adding a tool to the
include list is a security decision; keep it read-only.

The hermes-investor plugin also uses v1.0 features (hermes-investor#101): the
track-record hook injects on the first turn only (`is_first_turn`; Hermes replays
injected context on every later turn), tool errors pass through
`ctx.redact_text`, and CI runs `hermes plugins validate`.

## Storage

| Role | Type | Path (host → container) | Owner | Read-only? |
|---|---|---|---|---|
| App data (`storage.data`) | host_path | `/mnt/fast/databases/hermes/data` → chart-managed data mount | `10000:10000` | no |
| Plugin bundle (`additional_storage[0]`) | host_path | `/mnt/fast/databases/hermes-investor-bundle/investor-sp` → `/opt/investor-sp` | `10000:10000` | **yes** |

The data path is a **new** dataset (`fast/databases/hermes`), separate from
the bespoke app's `/mnt/.ix-apps/app_mounts/hermes/data`. The plugin bundle
lives on its own dataset (`fast/databases/hermes-investor-bundle`) so it
survives independently of app data and can be mounted read-only — the
catalogue app never writes into it. Both must be pre-created and
`filesystem.setperm`'d to `10000:10000` before `app.create` (see
`nas/investor-dashboard/notes.md` for the `zfs.dataset.create` +
`filesystem.setperm` pattern; same steps apply here).

`investor-dashboard`'s shared bind mount (`/opt/data/hermes-investor`) needs
to be repointed at the new `fast/databases/hermes/data/hermes-investor`
subtree as part of this migration — see `nas/investor-dashboard/app-config.json`
and its notes.md (Task A3 of the migration plan).

## Plugin bundle

Built by `hermes-investor/scripts/build_investor_bundle.sh` **inside the
target stock image** (for Python-ABI match — never copy an existing bundle
across image versions) and installed at
`/mnt/fast/databases/hermes-investor-bundle/investor-sp` on the NAS, owned
`10000:10000`. The app mounts it read-only at `/opt/investor-sp`
(`additional_storage` in `app-config.json`). It is a **dependency store
only**: Hermes discovers the plugin through the directory-plugin shim at
`/mnt/fast/databases/hermes/data/plugins/hermes-investor/` → `/opt/data/plugins/hermes-investor/`
(owned `568:568`, i.e. inside the app-data dataset):

| File | Content |
|---|---|
| `__init__.py` | copy of `hermes-investor/deploy/hermes-plugin-shim/hermes-investor/__init__.py` — `sys.path.append("/opt/investor-sp")` then `from hermes_investor_plugin import register` |
| `plugin.yaml` | symlink → `/opt/investor-sp/hermes_investor_plugin/plugin.yaml` (manifest never drifts from the bundle) |

`append`, not `insert`: Hermes's own pydantic/httpx/requests/aiosqlite win;
the bundle only supplies what the image lacks (pandas, yfinance, …). The
`PYTHONPATH=/opt/investor-sp` env that used to drive entry-point discovery is
**dead since v0.22.5** (see the upgrade trap above); it was dropped from
`app-config.json` on 2026-11-03 and the copy still in the live app values is
inert (drops at the next `app.update`). `config.yaml` carries
`plugins.load_timeout_seconds: 60` because the plugin takes ~6 s to import
and register on this NAS (default deadline 10 s, and the box logs memory
pressure).

The build script installs/refreshes the shim as root (temp-cronjob channel)
on every deploy and fails unless `hermes plugins list` lists the plugin.

**The build runs LOCALLY on the dev PC**, not on the NAS: `truenas_admin` has
no docker and no passwordless sudo, so the script pulls + builds inside the
target image on the dev box, rsyncs the result to the bundle dataset
(temporarily `950`-owned for the transfer), hands ownership back to `10000`
via `midclt filesystem.setperm`, and `midclt app.redeploy`s. This is why the
NAS-side `docker`-based recipe in older docs does not apply here.

## Backups

The nightly logical backup (`/mnt/bulk/backups/.scripts/hermes-backup.sh`,
TrueNAS cronjob, 04:15 UTC → `hermes backup` inside the container, gpg on the
host) was updated for this migration: `DATA_DIR` →
`/mnt/fast/databases/hermes/data` and the container-name grep →
`^ix-hermes-agent-hermes-agent-` (the catalogue container). The old script
targeted the bespoke `.ix-apps` path + `ix-hermes-hermes-` container and would
have silently backed up the stale/retired data. A `.bak-<ts>` of the original
sits alongside it. Verified by a manual `midclt call cronjob.run <id>` after
the change (produced a fresh `hermes-*.zip.gpg`).

## Env vars (`hermes_agent.additional_envs`)

**The catalogue app has NO `env_file`** — everything the bespoke app's `.env`
provided must be replicated here in `additional_envs`. The plugin's path
config is the easy thing to miss: each path reads its own `HERMES_INVESTOR_*`
var and otherwise falls back to relative `./data/*`, so omitting them makes
the plugin **load but fail to find its data** (health check reports
portfolio/sources/candidates "missing" — this bit us on the 2026-07-17
cutover). The full set:

| Var | Value / source | Purpose |
|---|---|---|
| `HERMES_HOME` | `/opt/data` | Hermes data root |
| `HERMES_DASHBOARD_CHAT_TRUST_ALL_HOSTS` | `1` | dashboard `/chat` tab behind Caddy |
| `HERMES_INVESTOR_DATA_DIR` | `/opt/data/hermes-investor` | plugin data dir |
| `HERMES_INVESTOR_DB_PATH` | `/opt/data/hermes-investor/db.sqlite` | plugin SQLite (~60 MB) |
| `HERMES_INVESTOR_PORTFOLIO_PATH` | `/opt/data/hermes-investor/portfolio.json` | portfolio (also written by investor-dashboard) |
| `HERMES_INVESTOR_SOURCES_PATH` | `/opt/data/hermes-investor/sources.json` | collector sources |
| `HERMES_INVESTOR_CANDIDATES_PATH` | `/opt/data/hermes-investor/candidates.json` | legacy candidate seed |
| `HERMES_INVESTOR_SKILLS_OVERLAY` | `/opt/data/hermes-investor/skills-overlay` | agent-writable skill overlays |
| `HERMES_INVESTOR_DISCOVERY_SNAPSHOT_PATH` | `/opt/data/hermes-investor/candidates.snapshot.json` | discovery pipeline output path |
| `HERMES_INVESTOR_SEC_USER_AGENT` | `hermes-investor mateusz.goral92@gmail.com` | SEC EDGAR fetch identification (required by SEC fair-use policy) |
| `OPENAI_API_KEY` | PM `homelab/litellm/hermes` | LiteLLM virtual key — Hermes reads OpenAI-compatible env vars for `provider: custom` |
| `OPENAI_BASE_URL` | `http://192.168.1.65:4000/v1` | LiteLLM gateway |
| `TELEGRAM_BOT_TOKEN` | PM `homelab/openclaw/telegram-bot` | `@HermesMatiBot` BotFather token (PM label inherited from OpenClaw, same as the bespoke app) |
| `TELEGRAM_ALLOWED_USERS` | PM `homelab/hermes/telegram-allowed-users` | comma-separated numeric Telegram user IDs |

**Do NOT set `TZ`** — it's reserved by the chart (defined by the app
developer); passing it makes `app.create` render-fail with `Environment
variable [TZ] is already defined`. The container runs UTC and the investor
cron schedules are already stored as UTC expressions, so this is functionally
a non-issue.

Plus `hermes_agent.gateway_key` (PM `homelab/hermes/gateway-key`) — the
catalogue chart's own gateway auth key, a schema field distinct from
`additional_envs`. None of the values above are committed anywhere; every
occurrence in `app-config.json` is a `__FROM_PM__<pm-entry>` placeholder
resolved by the operator at `app.create`/`app.update` time.

## Upgrading Hermes

Catalogue apps upgrade by chart `version` bump, not image rebuild:

1. Check the catalogue for a newer `hermes-agent` chart version (`midclt
   call catalog.get_app_details hermes-agent '{"train":"community"}'` or the
   TrueNAS UI Apps page).
2. Bump `version` (and the pinned image tag if the chart lets you override
   it) in `app-config.json`, then `midclt call app.update hermes
   "$(cat app-config.json)"` (payload shape — confirm current `app.update`
   semantics; it may replace the full `values` block, same caveat as the old
   Custom App's `custom_compose_config`) followed by `app.redeploy hermes`.
   Or upgrade via the TrueNAS UI (Apps → hermes → Update).
3. **Only if the new image bumps the Python minor version** (check with
   `docker run --rm --entrypoint /opt/hermes/.venv/bin/python
   nousresearch/hermes-agent:<new-tag> --version`), rebuild the plugin
   bundle: `hermes-investor/scripts/build_investor_bundle.sh` (targets the
   new image so the compiled wheels — pydantic-core, pandas/numpy —
   ABI-match). No image build for us either way; the bundle is a plain
   `uv pip install --target` tree loaded through the directory-plugin shim.
4. Bump `container.image` in hermes-investor `.gitea/workflows/plugin-validate.yml`
   to the new tag (CI validates the plugin against the image prod runs).
5. Verify (after a ZFS snapshot of `fast/databases` taken before step 2): container `Up` with 0 restarts, `docker exec -u 568
   ix-hermes-agent-hermes-agent-1 hermes plugins list` shows
   `hermes-investor │ enabled │ … │ user` (root channel; the build script
   does this for you), `hermes plugins validate /opt/data/plugins/hermes-investor`
   passes, no unwanted new entries in `hermes plugins list --plain --no-bundled`, dashboard returns 200 on `:30262`, a one-shot
   `hermes -z "PONG"` authenticates against Telegram, and the next investor
   cron run has no `skill not found` line in Loki.

## Deploy / update / remove

| Action | Command |
|---|---|
| Deploy from app-config.json | `scp nas/hermes-agent/app-config.json truenas_admin@192.168.1.65:/tmp/ha.json && ssh truenas_admin@192.168.1.65 'midclt call -j app.create "$(cat /tmp/ha.json)" && rm /tmp/ha.json'` |
| Update values | `ssh ... midclt call -j app.update hermes "$(cat app-config.json)"` — verify current `app.update` payload semantics before relying on partial vs full replace |
| Restart | `ssh truenas_admin@192.168.1.65 'midclt call -j app.redeploy hermes'` |
| Stop / Start | `midclt call app.stop hermes` / `midclt call app.start hermes` |
| View logs | Loki: `{container=~"ix-hermes-.*"}` filtered by `host="nas"` |
| Remove (preserve data) | UI → Apps → hermes → Delete → uncheck "remove ixVolumes" |
| Remove fully | UI checkbox / `app.delete hermes '{"remove_ix_volumes":true}'`. **DESTROYS** sessions, memory, paired-device tokens, skills |

## Plan + spec

This app-config is Task A2 of the catalogue migration. Full plan and design
rationale live in the `hermes-investor` repo (not this one):

- Plan: `hermes-investor/docs/superpowers/plans/2026-07-16-decouple-hermes-catalogue-migration.md`
- Design spec: `hermes-investor/docs/superpowers/specs/2026-07-16-decouple-plugin-catalogue-migration-design.md`

Phase A (this task + siblings A1/A3/A4) is repo-prep only, zero production
impact. Phase B (not yet run as of this file's authoring) is the live NAS
cutover — an operator runbook that briefly stops the shared
`@HermesMatiBot` while migrating, with the bespoke `hermes` Custom App kept
as a stop-not-delete rollback until soak passes. See the plan doc for the
full task list and verification gates.

## Budget guard delivery job

Cron job `budget-guard` (script-only, every 15 min) delivers budget alerts to
Telegram from `/opt/data/budget/pending`. Script source:
`nas/budget/hermes/budget_outbox.py`; details in `nas/budget/notes.md`
(Guardrails and Telegram notifications). A Hermes data restore must keep
`scripts/budget_outbox.py` and the `budget/` folder.
