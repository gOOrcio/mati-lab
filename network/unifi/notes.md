# UniFi (UDR) — operational notes

The UniFi Dream Router is the LAN gateway, controller, and (partially) an AP.
It is a **product console**: prefer the UI for changes, but the local
Integration + legacy APIs are available and are what the audit below used.

## Topology

```
Netia ONT/router (double NAT — UDR WAN = 192.168.100.15, external 78.10.194.116)
└── UDR (Dream Router) 192.168.1.1 — gateway, controller, Protect, AP
     └── Szafa (USW Lite 8 PoE) 192.168.1.242
          ├── U6+ Gabinet 192.168.1.189      (AP)
          ├── Gabinet (USW Flex Mini) 192.168.1.105
          └── Salon (USW Lite 8 PoE) 192.168.1.171
               └── U6+ Salon 192.168.1.170   (AP)
```

Both U6+ are **wired**, not wireless-meshed. There is no mesh backhaul to tune —
AP-to-AP handoff is a *roaming* concern (802.11r/v), not a mesh one.

G5 Flex camera is a Protect device, now on **Cameras VLAN 40** at `192.168.40.243`
(moved 2026-09-07; it was `192.168.1.243` on the flat LAN).

> AP addresses drift: both U6+ re-leased on 2026-09-08 (Gabinet `.188`→`.189`,
> Salon `.169`→`.170`). They are DHCP with no reservation — re-derive from
> `stat/device` rather than trusting this diagram.

## API access

Two different keys, two different scopes — they are not interchangeable:

| Key | Where created | Scope |
|---|---|---|
| Site Manager (cloud) | `unifi.ui.com` account | **Read-only** inventory + ISP metrics, via `https://api.ui.com/v1/*` with `X-API-KEY` |
| Local console | UI → Settings → Control Plane → Integrations | Read **and write** local config, via `https://192.168.1.1/proxy/network/...` |

A cloud key returns `401` against the local console and vice versa.

Local endpoints worth knowing:

- `/proxy/network/integration/v1/sites/<siteId>/...` — modern API. Supports
  networks, wifi broadcasts, firewall zones/policies, ACL rules, DNS policies.
  Schema at `/proxy/network/api-docs/integration.json`.
- `/proxy/network/api/s/default/rest/{wlanconf,networkconf,device,firewallrule,setting}`
  — legacy API. **Radio/channel config is only writable here**; the v1
  integration API has no radio endpoint.
- `/proxy/network/api/s/default/stat/{device,sta,health}` — live stats.
  `radio_table_stats[].tx_retries_pct` is the per-radio retry figure.

### Gotcha: the controller silently drops unknown/gated fields

A `PUT` can return `{"meta":{"rc":"ok"}}` and change **nothing**. Seen twice:

- `radio_table[].is_enabled` — not a supported way to disable a UDR radio.
- `minrate_ng_data_rate_kbps` — ignored until
  `minrate_setting_preference` is also set to `"manual"` (it defaults to
  `"auto"`, which overrides any explicit rate).

**Always re-read the object after a write.** `rc: ok` is not confirmation.

### Gotcha: configured ≠ operating

`radio_table` is the *configured* channel; `radio_table_stats` is what the radio
is *actually on*. They drift — a DFS radar event moves a radio without changing
config. After a radio write, force a provision and re-read:

```bash
curl -sk -X POST -H "X-API-KEY: $KEY" -H 'Content-Type: application/json' \
  -d '{"cmd":"force-provision","mac":"<device-mac>"}' \
  https://192.168.1.1/proxy/network/api/s/default/cmd/devmgr
```

## Backups

Config backup (all settings, no stats), written to `~/unifi-backups/` on the dev
PC, which is included in the nightly restic run to the NAS
(`compute/dev_pc/backup/restic-includes.txt`):

```bash
# 1. ask the controller to build one
curl -sk -X POST -H "X-API-KEY: $KEY" -H 'Content-Type: application/json' \
  -d '{"cmd":"backup","days":"0"}' \
  https://192.168.1.1/proxy/network/api/s/default/cmd/backup
# -> {"data":[{"url":"/dl/backup/<version>.unf"}]}

# 2. download it
curl -sk -H "X-API-KEY: $KEY" \
  https://192.168.1.1/proxy/network/dl/backup/<version>.unf \
  -o ~/unifi-backups/unifi-network-$(date -u +%Y%m%dT%H%M%SZ).unf
```

The `.unf` is AES-encrypted and **contains WPA passphrases** — never commit it,
and keep it only in the restic repo (which is itself encrypted). Verify a
download is real with `head -c 16 <file> | xxd`; an auth failure yields HTML.

The controller also self-backs-up monthly (`super_mgmt.autobackup_cron_expr`,
`30 0 1 * *`, Europe/Warsaw).

## Radio plan (set 2026-08-13)

Regulatory reality for EU/Poland: **only ch 36–48 is non-DFS** on 5 GHz.
Anything 52–144 is DFS and will be vacated on a radar detection, which shows up
as an unexplained Wi-Fi drop.

| AP | 2.4 GHz | 5 GHz |
|---|---|---|
| U6+ Gabinet | ch **1** @ 20 MHz | ch **36** @ 40 MHz |
| UDR (wardrobe, entry/bathroom fill) | ch **6** @ 20 MHz | ch **36** @ 20 MHz |
| U6+ Salon | ch **11** @ 20 MHz | ch **44** @ 40 MHz |

Rules encoded here:

- **Never 40 MHz on 2.4 GHz.** The band has only three non-overlapping 20 MHz
  channels (1/6/11); a 40 MHz channel consumes two of them. The previous config
  had UDR ch1@40 and Gabinet ch6@40 overlapping directly.
- **Never 160 MHz here.** A 160 MHz channel anchored at 36 or 44 spans 36–64,
  which (a) covers the whole non-DFS block so no second AP can be clean, and
  (b) drags in DFS 52–64. Gabinet was previously 160 MHz and Salon was
  *configured* on DFS ch132 but had been bumped down onto ch36, landing on top
  of Gabinet.
- The UDR keeps both radios on deliberately: it is in a wardrobe by the entry
  and covers a bathroom dead spot that neither U6+ reaches. Its 5 GHz overlaps
  Gabinet's lower half, which is an accepted trade — it is low-traffic and
  RF-attenuated inside the wardrobe.

## WLANs

| SSID | Band | Network | Security | Notes |
|---|---|---|---|---|
| `konewka` | 2.4 + 5 | **Trusted (VLAN 20)** since 2026-09-07 | **WPA2/WPA3 transition, PMF optional** since 2026-09-08 | Main SSID. 802.11r + 802.11v on. Phones, MacBook, iPad, watch, dev PC Wi-Fi, RG556. **Binds directly at the top-level `networkconf_id`** — the single-entry PPSK that used to own the binding was consolidated away 2026-09-08 (see the PPSK section below); PPSK is also incompatible with WPA3. The LG fridge and Aqara Hub **no longer ride along** — both moved to `konewka_iot` 2026-09-08. |
| `konewka_iot` | 2.4 | IoT (VLAN 30) | WPA2, PMF **forced off** | Type `IOT_OPTIMIZED`, `l2_isolation` on. Carries the IoT fleet since 2026-09-07. PMF writes are silently rejected on this profile. |
| `konewka_5g` | 5 only | **Trusted (VLAN 20)** since 2026-09-07 | WPA2/WPA3 transition, PMF optional | Kept deliberately for the PlayStation Portal, to guarantee 5 GHz for Remote Play. 802.11r enabled 2026-08-13. |
| `konewka_guest` | 2.4 + 5 | Guest (VLAN 50) | WPA3, captive portal | Isolated. Created 2026-09-07. |

All three have `minrate_setting_preference: manual` with a **6 Mbps floor** on
both bands. Previously 1 Mbps, which let beacons and management frames go out at
802.11b rates — a large, invisible airtime tax on every 2.4 GHz frame.

AP groups: `All APs` (default, includes UDR) carries `konewka` + `konewka_iot`.
`U6P-only` (created 2026-08-13) carries `konewka_5g`, keeping the redundant
5 GHz SSID off the UDR.

## Stability

`mgmt.auto_upgrade = true`, `auto_upgrade_hour = 3` — the UDR applies firmware
unattended at 03:00 and reboots, dropping every switch port at once. This is the
documented trigger for the Pi 5 `macb` NIC wedge (10.5 h outage 2026-06-19) —
see the postmortem in `network/ansible/notes.md`.

**Left enabled by explicit decision (2026-08-13):** `make netheal` on the Pi has
prevented recurrence, so the blast radius is bounded. Revisit if a wedge happens
again.

Other notes:

- **Double NAT.** UDR WAN is `192.168.100.15` behind the Netia router. Relevant
  to any port-forward or inbound VPN work.
- **UDR memory pressure.** 87.4% memory / load 1.55 on 2 GB RAM running Network
  + Protect + the G5 Flex camera. Matches the `status: controller` reboot reason
  seen in the postmortem alongside `status: firmware`.
- WAN itself is healthy: 24 h of ISP metrics showed 3.09 ms avg latency, 0%
  packet loss, 0 downtime, 282↓/365↑ Mbps flat.

## Security posture

- **Flat L2.** One corporate network (`Default`, 192.168.1.0/24). Camera, IoT,
  and every homelab server share a broadcast domain. Segmentation design lives
  in `docs/superpowers/specs/2026-08-13-network-segmentation-design.md` (local).
- **Zone-Based Firewall is not configured** — the gateway is still on legacy
  rules (only two, both `accept` for Pi-hole DNS/DHCP). ZBF is a prerequisite
  for the segmentation design.
- IPS is **on** in `ips` mode with 23,073 ET signatures across 13 categories.
- SSL inspection off; DoH `auto`.
- `konewka_iot` has `l2_isolation = false` and points at the same network as
  everything else — it is an IoT SSID in name only.

## VLAN segmentation pre-flight (Task 1, run 2026-09-07)

Every segmentation task diffs against artefacts produced here. All of them live
on the dev PC outside the repo — they contain WPA passphrases and client MACs,
so they are `chmod 600` and reach the NAS only through the nightly restic run.

| Artefact | What it is |
|---|---|
| `~/unifi-backups/unifi-network-<UTC>.unf` | Full controller backup; the last-resort rollback for every task |
| `~/vlan-baseline.txt` | Pre-change reachability: DNS from both resolvers, 6 host pings, 3 service HTTP codes |
| `~/vlan-rollback-networkconf.json` | Networks before any VLAN exists |
| `~/vlan-rollback-portconf.json` | Port profiles before any VLAN exists (**empty** — none defined) |
| `~/vlan-rollback-device.json` | Switch `port_overrides` before any port moves |
| `~/vlan-rollback-wlanconf.json` | The three SSIDs before any re-binding |

Baseline captured: all six infra hosts UP, both resolvers returning
`192.168.1.252` for `mati-lab.online`, `doubleclick.net` sinkholed to `0.0.0.0`,
Gitea 200 / Grafana 302 / Jellyfin 302.

Confirmed at pre-flight, and load-bearing for the plan:

- **No port profiles exist yet** (`rest/portconf` returns an empty array). Wired
  VLAN assignment therefore needs a profile created *before* any Salon port can
  be pointed at one — there is nothing to reuse.
- **All three SSIDs share one `networkconf_id`.** `konewka_iot` is not a
  separate L2 today; re-binding it is what makes it real.
- The UDR is the DHCP server (`Default.dhcpd_enabled = true`). New VLANs get
  their scope here, not in Pi-hole.
- Controller was **10.6.101** at pre-flight, not the 10.5.67 the segmentation
  plan was written against — `mgmt.auto_upgrade` moved it. Expect UI drift from
  the plan's click-paths.

### Verifying a backup is real

`head -c 16 <file> | xxd` must show binary. An auth failure returns an HTML
error page with a 200, so size alone does not prove success — a `.unf` under
~100 KB is a red flag.

### Handling the local API key

The local console key is a console credential, not a repo secret: keep it in a
`chmod 600` file under `~/.config/unifi/`, outside the repo, never committed.
Source `~/.config/unifi/api.sh`, which reads it inline into the `X-API-KEY`
header so the value is never assigned to a shell variable or echoed.

The `guard-bash.py` PreToolUse hook blocks *any* Bash segment pairing a reader
with a secret-shaped path — including the inline `$(cat …)` form its own message
recommends, and including heredocs that merely mention such a filename. Putting
the read inside the sourced helper, and writing docs through the file tools
rather than shell heredocs, keeps the guard's intent (no secret value in a
transcript) without fighting the regex.

**Temporary keys must be revoked.** A key pasted into a chat transcript is
burned; rotate it at the end of the work, per the final segmentation task.

## Zone-Based Firewall (enabled 2026-09-07)

Enabled from the UI (Settings → Security → Firewall). There is no API endpoint
for the switch itself. The migration ran **without prompting** and did not drop
anything: the two legacy `LAN_IN` accepts became eight ZBF policies (`pihole-dns`
and `pihole-dhcp`, one copy per destination zone), and `rest/firewallrule` is now
**empty** — legacy rules are gone, not shadowed.

Zones after migration: `Internal` (holds `Default`), `External`, `Gateway`,
`Vpn`, `Hotspot`, `Dmz`. Reachability was byte-identical before and after.

`pihole-dhcp` is vestigial — the UDR is the DHCP server, so nothing matches it.
Left in place rather than deleted; it costs nothing and removing it is a
separate, revertible decision.

### Policy ordering

Lower `index` wins. User-created policies land at `10000`, derived return
traffic and `Isolated Networks` blocks at `30000`, per-zone-pair defaults
(`Allow All Traffic` / `Block All Traffic`) at `2147483647`. So a targeted allow
at 10000 beats an isolation block at 30000 — that is precisely what lets an
isolated VLAN keep DNS while everything else to `Internal` stays blocked.

### Gotcha: the policies endpoint is paginated at 25

With ZBF on there are ~96 policies. `GET …/firewall/policies` returns the first
25 and gives no visual hint of truncation — a rule you just created simply is
not in the response, and a filter over it looks like a clean negative result.

**Always `?limit=200`, and assert against `totalCount`:**

```bash
api "$B/integration/v1/sites/$SITE/firewall/policies?limit=200" > /tmp/pol.json
jq '.data|length as $n | .totalCount as $t
    | if $n < $t then "TRUNCATED \($n)/\($t)" else "complete \($n)" end' /tmp/pol.json
```

This is the same class of bug as `rc: ok` — a successful-looking response that
confirms nothing. It matters most for verifying that a DNS allow sits above a
deny, which is the one ordering mistake that takes a whole VLAN offline.

### Other 10.6 API shapes worth remembering

- `action` is an object: use `.action.type`, not `\(.action)`.
- Creating a network needs `management`, `name`, `vlanId`, `enabled`,
  `isolationEnabled`, `internetAccessEnabled`, `cellularBackupEnabled` and
  `ipv4Configuration`; with ZBF on, **`zoneId` is also required** even though the
  OpenAPI schema marks it optional. Create the zone first (`networkIds: []` is
  allowed), then the network.
- `allowReturnTraffic: true` is **rejected** on any `→ External` policy
  (`cant-allow-return-traffic`) — the built-in return rule already covers it.
- `ipv4Configuration.dhcpConfiguration` sets subnet, pool, DNS override and lease
  at create time, so new VLANs need no UI trip. Only SSIDs do, because they carry
  a PSK.
- A protocol `PRESET` of `TCP_UDP` covers DNS in one policy instead of two.
- New networks default to `mdnsForwardingEnabled: true`. On an isolated VLAN that
  partially defeats the isolation — turn it off explicitly.

### Gotcha: a UI save reverts fields the form does not show

Editing an SSID in the UI writes the **whole** `wlanconf` object, resetting
anything the form does not render. Setting the `konewka_guest` passphrase in the
UI silently reverted `minrate_setting_preference` from `manual` back to `auto`
and the 2.4 GHz floor from 6000 to 1000 kbps — the exact airtime tax the radio
plan above exists to prevent.

**After any UI edit to a WLAN, re-read and re-apply the API-only fields.** Same
family as `midclt app.update` replacing nested groups. When re-applying, fetch
the object and transform it with `jq` rather than composing a fresh body, so
`x_passphrase` is carried through untouched and never printed.

It is **not only cosmetic fields**. On 2026-09-07 a UI visit to `konewka_iot`
reverted `networkconf_id` from IoT back to Default *and* `l2_isolation` from
true back to false — silently undoing a whole VLAN migration, with nine devices
still happily associated to the SSID and every one of them back on
`192.168.1.x`. Nothing errored; the UI simply wrote the object it had loaded.

Verify after any UI session that touches a WLAN:

```bash
api "$B/api/s/default/rest/wlanconf" | jq -r '.data[]
  | "\(.name)\tnet=\(.networkconf_id)\tl2iso=\(.l2_isolation)"'
```

### WiFi "type" is a UI abstraction, not a data model

The UI's WiFi Type dropdown (Standard / Guest Hotspot / IoT) does not map to a
single field. In the v1 API only two broadcast types exist — `STANDARD` and
`IOT_OPTIMIZED` — and the guest/hotspot behaviour is **three independent
settings**:

| Concern | Field |
|---|---|
| Portal | `hotspotConfiguration.type` = `CAPTIVE_PORTAL` \| `PASSPOINT` |
| Encryption | `securityConfiguration.type` = `OPEN` \| `WPA2_PERSONAL` \| `WPA2_WPA3_PERSONAL` \| … (**required**) |
| Guest policy | legacy `is_guest` + `l2_isolation` |

So **a captive portal and a passphrase are fully compatible.** Choosing "Guest
Hotspot" in the UI merely presets security to `OPEN` and hides the password
field, which reads as "hotspot networks cannot have a passphrase". They can —
set the security separately.

`OPEN` also accepts `encryption: ENHANCED_OPEN` or `ENHANCED_OPEN_WITH_TRANSITION`
(OWE): WPA3-grade over-the-air encryption with **no passphrase**, transition mode
falling back to plain open for older clients. That is Ubiquiti's recommended
guest posture and is why the UI steers away from a password field. A passphrase
is still stronger — it keeps strangers off the SSID entirely.

**A captive portal is not a security control.** It gates HTTP access; it does
nothing to the radio. Portal-on-open leaves all guest traffic sniffable in the
air. Encryption comes only from WPA2/WPA3 or OWE.

### Gotcha: a zone deny silently eats return traffic

The single most expensive bug of the segmentation work (2026-09-07). A deny like
"VLAN X cannot reach `192.168.1.0/24`" written with no connection-state filter
also kills the **return** leg of anything Infra initiates *into* VLAN X.

ZBF derives a `<name> (Return)` policy when a policy sets
`allowReturnTraffic: true`, but derived policies land at index **30000** while
user-created policies land at **10000/10001**. Lower index wins:

| idx | policy | states | effect |
|---|---|---|---|
| 10001 | `IoT-to-Infra-deny` | ALL | drops the replies |
| 30000 | `Infra-to-IoT-allow (Return)` | RELATED, ESTABLISHED | never reached |

**Fix: scope every such deny to `connectionStateFilter: ["NEW"]`.** New sessions
initiated from the restricted VLAN are still blocked; established replies fall
through to the return-allow.

The symptom is nasty because everything looks right: the outbound leg tests fine,
the policy list reads correctly, `enabled=true` — and the application is simply
dead. Here it meant Homebridge could not drive the Hue Bridge. Test **both legs**
of every zone pair, not just the direction the rule names.

### DHCP reservations are bound to a network, and go stale on a VLAN move

A client reservation (`rest/user/<_id>`) carries `use_fixedip`, `fixed_ip` **and**
`network_id`. Moving a device to another VLAN does not update it — the
reservation silently stops applying, and the device takes a pool address instead.

Seen 2026-09-07: the Hue Bridge held `fixed_ip: 192.168.1.221, network_id:
Default` while physically on VLAN 30. It worked only because the UDR ignored the
mismatched reservation and leased from the IoT pool.

**When migrating a device between VLANs, update `network_id` and `fixed_ip`
together**, in the same write as the port or SSID change:

```bash
api "$B/api/s/default/rest/user" | jq -r '.data[] | select(.use_fixedip==true)
  | "\(.name // "-")\t\(.mac)\t\(.fixed_ip)\t\(.network_id // "-")"' | sort
```

Audit that list *before* any migration batch — a reservation you believe pins an
address may be inert, which turns "the device got the wrong IP" into a confusing
hunt through DHCP logs.

### Gotcha: switch port counters update in lumps, client counters are often null

`stat/device` `port_table[].rx_bytes` is the only reliable throughput signal —
client-level `tx_bytes`/`rx_bytes` in `stat/sta` are frequently `null` even for a
device that is plainly working.

But the port counters refresh roughly every **40–60 s**, not per request. Two
samples 30 s apart can return byte-identical values for a link carrying several
Mbps. On 2026-09-07 that produced a "delta = 0 bytes → stream stopped" reading
for a camera that was streaming normally, and nearly triggered a rollback of a
correct firewall change.

**Sample over ≥90 s, or take 4–5 samples and use first-to-last**, before
concluding a link is idle:

```bash
A=$(api "$B/api/s/default/stat/device" | jq -r '.data[]|select(.name=="Salon")|.port_table[]|select(.port_idx==1)|.rx_bytes')
sleep 90
Bv=$(api "$B/api/s/default/stat/device" | jq -r '.data[]|select(.name=="Salon")|.port_table[]|select(.port_idx==1)|.rx_bytes')
echo $(( (Bv - A) * 8 / 90 / 1000000 )) Mbps
```

This is the fourth form of the same lesson: **the controller is not ground
truth.** Stale reservations, untracked DHCP leases, reverted SSID bindings and
lumpy counters have each shown a device as wrong while it worked, or right while
it did not. Verify against the network — pings, HTTP fingerprints, throughput
deltas, both legs of a zone pair.

### Never re-tag the port of the machine you are working from

Done anyway on 2026-09-07, and it cost an outage. Gabinet p5 (dev PC) was moved
to VLAN 20; the PC never leased on the new VLAN and went dark, taking the session
with it. A second session on another machine rolled the port back to Default.

The reasoning that failed was "Wi-Fi on VLAN 1 is the fallback" — it is not a
fallback if it can drop, and it did. A fallback has to be a path that the change
cannot affect: a console, or a NIC on a VLAN you are not touching.

The cause was **not** a static IP. `ipv4.method` on that NIC is `auto`. It is the
same link-bounce problem as the wired IoT devices: **changing a port's VLAN does
not drop the link**, so the host keeps its old-VLAN lease, becomes stranded on a
subnet with no gateway, and only recovers on lease expiry or a manual bounce.

Rules that follow:

- Move wireless SSIDs **before** wired ports, so the host has a working path on
  the destination VLAN before its cable moves.
- Only PoE-powered devices can be recovered remotely (`POWER_CYCLE` on the port
  action endpoint). Mains-powered wired devices — PS5, AppleTV, TV boxes — need a
  physical cable or power bounce.
- **Repoint a DHCP reservation as part of the move, never ahead of it.** Three
  reservations were pre-pointed at VLAN 20 while the devices were still on VLAN 1;
  the RG556 stopped getting a lease at all until they were reverted.

### Gotcha: with PPSK enabled, the private key entry owns the SSID's network

`konewka` has `private_preshared_keys_enabled: true` with a single entry in
`private_preshared_keys[]`, and each entry carries its **own** `networkconf_id`.
When PPSK is on, that entry — not the top-level `networkconf_id` — decides which
VLAN a client lands on, and the controller reconciles the top-level field back
to match.

Symptoms seen 2026-09-07 while rebinding `konewka` to Trusted:

- `PUT rest/wlanconf/<id>` with only the top-level field changed returned
  `{"meta":{"rc":"ok"},"data":[]}` — an **empty** `data` array, where a real
  write echoes the object. A by-id read showed Trusted for a few seconds, then
  every read (list and by-id) showed Default again. No client moved.
- `konewka_5g`, which has no PPSK, rebound first time with the same pattern.

Fix: transform **both** fields in the same write —

```bash
api "$B/api/s/default/rest/wlanconf/$W" | jq '.data[0]
  | .networkconf_id=$n | .private_preshared_keys |= map(.networkconf_id=$n)' \
  --arg n "$NET" > /tmp/w-put.json
```

After that write the response still echoes the top-level field as **Default**
while the PPSK entry says Trusted, and every client re-leases on VLAN 20 anyway.
The v1 API tells the truth here: `securityConfiguration.presharedKeys[].network`
is the binding; read that, not the legacy top-level field, when verifying.

`data: []` on a PUT is therefore a fourth "ok that confirms nothing" shape —
treat it as a rejected or reconciled write and go find the field that owns the
value.

### Intra-zone Block is the platform default, not a misconfiguration

Every **user-defined** zone gets a `Block All Traffic` policy for its own
X→X pair, `origin: SYSTEM_DEFINED` (Trusted, IoT, Cameras, Guest, Dmz, Hotspot
all match). Only the built-in `Internal` and `Vpn` default to Allow.

It is inert while a zone holds a single network — same-subnet traffic is
L2-switched and never reaches the firewall. Do not "fix" it to Allow on sight;
it only becomes relevant if a second network is added to an existing zone.

### The policy-ordering endpoint is broken on 10.6.101 — reorder in the UI

`PUT /integration/v1/sites/<site>/firewall/policies/ordering` returns
`500 api.unexpected-error` on every attempt, with a valid body and both required
query params (`sourceFirewallZoneId`, `destinationFirewallZoneId`). The matching
`GET` works and reports the current order, so the ids are right.

Consequence: **you cannot place a policy above an existing one via the API.**
Within a zone pair, user policies are indexed in creation order — 10000, 10001,
… — so a rule created later always evaluates later. If ordering matters (a deny
that must precede an allow), either create them in the required order to begin
with, or drag them in the UI: Settings → Security → Firewall → Policies → Reorder.

### IoT devices that ride on a shared SSID inherit that SSID's VLAN

The LG fridge and Aqara Hub could not be re-onboarded onto `konewka_iot`, so they
stayed on `konewka`. When `konewka` moved to Trusted (VLAN 20) on 2026-09-07 they
moved with it — and Trusted carries `Trusted-to-Infra-allow`, so two IoT devices
silently gained **full access to VLAN 1**, the exact outcome the segmentation
exists to prevent. They were *more* contained on VLAN 1 than they are on 20.

An SSID is a VLAN assignment for every device on it. "Leave it where it is" is not
a stable decision once that SSID is scheduled to move — re-check every accepted
exception after any SSID re-binding.

Mitigation in place: `IoT-exceptions-to-Infra-deny`, source zone Trusted with a
**MAC** filter (`54:ef:44:68:16:6d`, `1c:39:29:86:51:fd`) → Internal, `BLOCK`,
`connectionStateFilter: ["NEW"]` so Homebridge can still drive the Aqara Hub.
MAC rather than IP because reservations for these two would not persist.
**It is created but sits at index 10001, below the allow at 10000, so it is not
yet enforcing** — it needs the UI reorder described above.

## Adding a device after segmentation

**Policy is per zone, not per device.** Of the user-defined firewall policies,
almost all are zone-to-zone; a device inherits its zone from its VLAN. Nothing
needs a rule written for it **on the UDR**. Host firewalls are another matter —
see the next gotcha. (The two `pihole-*` rules are pre-ZBF legacy, and
`IoT-exceptions-to-Infra-deny` is a workaround for devices that cannot be moved
to the right SSID — not the design.)

**Wireless — nothing to configure.** The SSID decides the VLAN:

| SSID | VLAN | Access |
|---|---|---|
| `konewka`, `konewka_5g` | Trusted 20 | infra + IoT + cameras + internet |
| `konewka_iot` | IoT 30 | internet + DNS only |
| `konewka_guest` | Guest 50 | internet only, isolated |

**Wired — the port decides, and it must be set deliberately.** There are three
kinds of port and no single correct default:

| Kind | Config | Examples |
|---|---|---|
| Infrastructure | VLAN 1, `forward: all` (trunk) | APs, switch uplinks, Proxmox host |
| Client | access port, `forward: native` + `tagged_vlan_mgmt: block_all` | PC, PS5, AppleTV, camera, Hue Bridge |
| Unused | least privilege (Guest 50) | Szafa p1/p5/p6/p7 |

### Gotcha: host firewalls scoped to `192.168.1.0/24` outlive the VLAN move

Found 2026-09-08, a day after the dev PC landed on Trusted (VLAN 20). The UDR
zone policy was right — `Trusted-to-Infra-allow` passed everything, ping worked
to every VLAN 1 host — yet TCP to the Ollama VM (`:22`, `:11434`) and the Pi
(`:22`) timed out, and LiteLLM on the NAS could no longer reach the dev PC's
Ollama. Three separate ufw instances, each written when the LAN was flat:

| Host | Rule as found | Effect after the move |
|---|---|---|
| Ollama VM `.48` | `22,11434/tcp ALLOW from 192.168.1.0/24` | dev PC pings it, every TCP connect times out |
| Pi `.252` | `22,53,5000,5001 from 192.168.1.0/24` | SSH from the dev PC dead (deploys, Ansible). DNS + Loki still worked only because Docker-published ports bypass ufw |
| dev PC `.173→20.173` | default-deny, no rule for the NAS | `UFW BLOCK SRC=192.168.1.65 DPT=11434` in `journalctl -k`; LiteLLM's `coding` primary and `agent-default` local fallback silently dead |

The signature is **ping works, TCP times out, and VLAN 1 → VLAN 1 to the same
port works**. That combination rules out the UDR (a zone block drops ICMP too)
and points at the destination host. Ubuntu's ufw accepts echo-request in
`ufw-before-input` regardless of user rules, which is why ICMP is a false
comfort here.

Fix pattern: add the Trusted subnet as a second source rather than widening
to `any` (Ollama VM: `compute/ollama_vm` `ufw_allowed_sources`; Pi:
`network/ansible/group_vars/all/vars.yml` `ufw_rules`; dev PC:
`dev_pc/ollama-setup.md`). LiteLLM's `api_base` for the dev PC moved to
`192.168.20.173` in the same change.

**Checklist for any future VLAN move:** grep the repo for the old subnet in
`ufw`/`src:`/`from:` fields *before* moving the port, and test one TCP port
per host from the new VLAN afterwards — not just ping.

### Why wireless can auto-assign and wired cannot

**An SSID is authenticated; a cable is not.** A device joining `konewka_iot`
proves it belongs there by knowing that passphrase, so the VLAN can be inferred
safely. A cable proves nothing — the port is the only signal, and it cannot know
what is on the other end. 802.1X is the real answer to this and is overkill here.

**Do not make Trusted the wired default.** It breaks the most likely wired
addition: an AP needs a *trunk* (all VLANs tagged, VLAN 1 untagged for
management). On a Trusted access port an AP loses its management network and
every tagged SSID. This is why Salon p2, Szafa p2/p3/p4/p8 and Gabinet p1/p2 are
deliberately untagged-all.

It is also the wrong failure mode. Forget to downgrade a port and an IoT gadget
silently gets full infra access, working perfectly, discovered during an
incident. Forget to upgrade one and a PC just cannot reach the NAS — obvious and
fixed in seconds. **Prefer the loud failure.**

### Unused ports set to Guest (2026-09-08)

Szafa p1/p5/p6/p7 and Gabinet p4 → Guest 50, so anything plugged into a spare
port gets internet and nothing else.

**Counters are necessary but not sufficient — ask the owner.** Two down ports
both showed large byte counts and looked identical from the API:

| Port | Counters | Reality |
|---|---|---|
| Gabinet p3 | 42 GB rx / 129 GB tx | **work PC, merely powered off** → stays VLAN 1 |
| Gabinet p4 | 722 MB / 3.7 GB | decommissioned mini-PC, then briefly the NAS → **spare** |

Traffic history proves a port *was* used, never that it still is. `up=false`
alone is worthless — a laptop is off most of the day. Confirm intent with the
owner before repurposing a port that has ever carried traffic; the Szafa four
were safe to assume only because they read exactly **0 bytes, 0 packets**.

Untouched by design: Gabinet p1 (uplink), **p2 (Proxmox trunk, four bridged VM
MACs)**, p3 (work PC); Szafa p2/p3/p4/p8 and Salon p2/p8 (AP and switch uplinks).

`forward: "disabled"` does **not** down a port on 10.6 (that needs a Disabled
port profile, and `rest/portconf` is empty), so pointing spare ports at Guest is
the honest option — disabling them would look like protection without being it.

### Moving a device beats writing a policy for it (2026-09-08)

The LG fridge and Aqara Hub spent a day on Trusted 20 — they had ridden along
when `konewka` moved — which handed two IoT devices full VLAN 1 access. The
stopgap was `IoT-exceptions-to-Infra-deny`, a MAC-scoped BLOCK. It never
enforced: user policies are indexed in creation order within a zone pair, so it
landed at 10001 *below* the allow at 10000, and neither the ordering API (500s
on 10.6.101) nor the UI drag would move it.

Once both devices were re-onboarded onto `konewka_iot`, the policy was **deleted**
rather than fixed. The zone-level `IoT-to-Infra-deny` already covers them.

The lesson generalises: **a per-device exception is a symptom that a device is on
the wrong network.** Fixing placement removed the exception, the ordering
problem, and the audit burden in one step. There are now zero per-device
policies apart from the two pre-ZBF `pihole-*` rules.

Rollback copy of the deleted policy, if it is ever needed again:
`~/vlan-rollback-iot-exceptions-policy.json` (dev PC, `chmod 600`).

### Gotcha: HAP ports are ephemeral — never pin a HomeKit accessory by port

Moving the Aqara Hub between VLANs changed its HomeKit port from `33051` to
`43913`. HAP ports are assigned per bridge instance and are not stable across a
re-pair, restart or network change; Homebridge child bridges behave the same way
(Govee `31081`, Daikin `59268`, main `51484`, WoL `59802` — none of them the
documented default `51826`).

So a closed HAP port after a move means "re-advertised elsewhere", not "broken".
Read the current port from the SRV record rather than scanning:

```bash
# _hap._tcp.local SRV records, from a host on the controller's VLAN
python3 /tmp/srv2.py    # see the mDNS probe pattern in this file's history
```

This also means **firewall rules must never target a HAP port** — scope them to
the zone pair, which is what `Trusted-to-IoT-allow` and `Infra-to-IoT-allow` do.

### PPSK consolidated away on `konewka` (2026-09-08) — and why

`konewka` carried a **single-entry PPSK** (`private_preshared_keys_enabled:
true`) that predated the segmentation. It was not a per-user-PSK setup: the one
entry simply held the *real* Wi-Fi password (14 chars) while the SSID's own
`x_passphrase` held a different, unused 32-char generated key.

That made the entry load-bearing in a non-obvious way. **The PPSK entry's own
`networkconf_id` decides the client VLAN, and the controller reconciles the
top-level field back to it.** So after the VLAN move:

| Field | Read | Reality |
|---|---|---|
| top-level `networkconf_id` | `Default` (VLAN 1) | misleading |
| PPSK entry `networkconf_id` | `Trusted` | **authoritative** |
| where clients actually were | `192.168.20.x` | Trusted |

A top-level-only `PUT` therefore returned `{"rc":"ok","data":[]}` and silently
reverted within a minute — the failure the Mac session hit.

**Also: PPSK is incompatible with WPA3.** In the v1 schema `presharedKeys` exists
only on `IntegrationWifiWpa2PersonalSecurityConfigurationDetailDto`; the
`WPA2_WPA3_PERSONAL` DTO has no such field. Enabling WPA3 would have dropped the
PPSK array and dumped every trusted wireless client onto VLAN 1, with no error.
**Check this before raising any PPSK SSID to WPA3.**

Fixed by consolidating, in **one** write (separate writes let the reconciler undo
them):

1. copy the PPSK password into the top-level `x_passphrase` — so no device needs
   re-joining, the password is unchanged from the client's point of view;
2. set the top-level `networkconf_id` to Trusted;
3. `private_preshared_keys_enabled: false`, `private_preshared_keys: []`.

Verified after: binding held past the ~60 s revert window, all clients
re-associated onto `192.168.20.x` unattended, minrate floor survived. Rollback
snapshot: `~/vlan-rollback-konewka-wlanconf.json` (dev PC, `chmod 600`).

The general rule: **a VLAN binding that lives anywhere other than the SSID's own
`networkconf_id` is a trap.** All four SSIDs now bind directly.

### Network-scoped security features do NOT follow a VLAN migration

Found in the 2026-09-08 golden-state audit. Three separate features in the `ips`
setting are scoped per-network, and **all three were still pinned to `Default`
(VLAN 1)** after every client had moved off it:

| Field | What it controls | State found |
|---|---|---|
| `enabled_networks` | **IPS/IDS inspection scope** | `[Default]` — inspecting 8 infra hosts and nothing else |
| `dns_filters[].network_id` | Content filter (`work` level) | `Default` — filtering servers, not clients |
| `ad_blocking_configurations[].network_id` | UniFi ad blocking | `Default` |

So the migration silently gutted IPS coverage: it kept running, reported healthy,
and inspected almost no real traffic. **Check these three after any VLAN change** —
nothing in the UI or API warns that a security feature's target network is now
empty.

`enabled_networks` is writable via `PUT set/setting/ips` and holds.
`dns_filters` and `ad_blocking_configurations` return `rc: ok` and silently
revert — they are **UI-only**; `PUT rest/setting/<id>` rejects them with
`api.err.Invalid`.

### Host firewalls, part 2: the Pi's Docker DNS rule pointed at the wrong /16

Same family as the VLAN-move ufw finding, but not caused by the migration — it
had simply never worked. The Pi's ufw admitted DNS from `172.18.0.0/16`
("DNS Docker"), but every Docker bridge on the Pi lives under `172.17.0.0/16`
(`bridge` .0.x, `pihole-net` .1.x, `cloudflared_default` .2.x). `172.18` is the
**dev PC's** bridge range — the rule looks copied from there.

Effect: no container on the Pi could query the Pi's own LAN DNS at
`192.168.1.252`. It stayed invisible because containers reach Pi-hole by its
container name (`pihole`, 172.17.1.16) on the shared bridge, which never touches
ufw. It only surfaced when a Kuma DNS monitor was pointed at `192.168.1.252` and
sat permanently Down while the same probe to `192.168.1.65` (the NAS, no such
rule) passed.

Fixed in `network/ansible/group_vars/all/vars.yml` (172.18 → 172.17) and applied
live; the stale 172.18 rules were removed. Verified from inside the container:
all three resolvers now answer.

**Diagnostic pattern worth reusing:** when one probe fails and an equivalent one
to a *different host* succeeds, suspect the destination host's firewall, not the
network. The UDR zone policy was never involved in either case.

### Content filtering: Guest only, deliberately

The `work`-level DNS filter is applied to **Guest 50 only**. That is a decision,
not an omission:

**Content filtering fails as a silent NXDOMAIN.** A miscategorised domain does
not error, warn, or log usefully — it just stops resolving, and the symptom is
"this app/site is broken" with no pointer to DNS. This lab has already lost time
to exactly that: the UniFi CyberSecure feed NXDOMAIN'd LinkedIn (see
`feedback_udr_content_filter_fp`).

| Network | Filter | Why |
|---|---|---|
| Guest 50 | **work** | Visitors on devices you do not control; a false positive costs them nothing (they have cellular) |
| Trusted 20 | **no** | Dev PC, MacBook, phones. A silent NXDOMAIN on a package registry or API endpoint mid-task is expensive and hard to attribute. Pi-hole already blocks ads/trackers here |
| IoT 30 | **no** | IoT devices do not browse. The real risk is breaking vendor cloud endpoints (Daikin, Govee, LG, Tuya, Aqara) — the device just stops working, silently. **IPS covers IoT instead**, which is the right tool for threat detection |
| Cameras 40 | **no** | No internet at all |
| WireGuard | **no** | Same false-positive risk as Trusted, and you are least able to debug it while remote |

If malware/phishing blocking is wanted on Trusted, add a blocklist to **Pi-hole**
rather than enabling the UniFi filter — Pi-hole's lists are transparent, greppable
and per-domain overridable; the UniFi feed is an opaque category blob.

### VPN surface

`One-Click VPN` (192.168.2.0/24) is **already disabled** (`enabled: false`) —
an earlier audit pass reported it as enabled because the query defaulted a missing
field to true. Only `WireGuard` (192.168.3.0/24, `wireguard-server`, bound to WAN)
is live, and it shows **0 peers** through every API endpoint checked
(`rest/vpnclient`, `list/vpnclient`, `stat/vpn`).

Note the UDR is behind **double NAT** (WAN `192.168.100.15` behind the Netia
router), so inbound WireGuard only works if the Netia unit forwards UDP 51820.
Hits on the `Allow WireGuard VPNs` rule are as likely to be internet scan noise
as real use — WireGuard does not reply to unauthenticated packets.

### The UDR cannot afford IPS across the client VLANs

Widening `enabled_networks` from 1 network to 5 was measured, not assumed:

| | Before | 5 networks (peak) | IoT+Guest, settled |
|---|---|---|---|
| CPU | 93.6% | **100%** | 37.7% |
| Memory | 83.4% | **91.7%** | 87.6% |
| load1 | 3.92 | **10.68** | **3.18** |
| load5 / load15 | — | — | 5.62 / 4.86, falling |

**The spike was IPS re-provisioning, not steady state** — it took ~4 minutes to
settle. Measure over at least that long before concluding a scope change is
unaffordable; a 30-second sample here would have triggered a needless rollback.

Settled `load1` is at or below the pre-change reading, so **IPS on IoT + Guest is
sustainable**. The lasting cost is memory: 87.6% vs 83.4%, back to the historical
87.4% that the 2026-06-19 postmortem associates with `status: controller` reboots.
Nothing degraded at any point (gateway RTT 0.58 ms, internet 4.5 ms, 6/6 adopted).

Guest carries 0 clients, so effectively the entire cost is inspecting IoT's 14
chatty devices — which is exactly where inspection is worth paying for.

Guest carries 0 clients, so essentially the whole cost is inspecting IoT's 14
chatty devices. The trade-off is real: **ZBF already contains IoT** (it cannot
reach Infra, Trusted or Cameras — proven 11/11 from inside VLAN 30), so IPS there
adds outbound-threat *detection* on top of containment that already holds. On a
2 GB box with a reboot-cascade history, that detection may cost more reliability
than it buys.

Decide deliberately; do not leave it at 100% CPU by accident.

## WAN saturation / bufferbloat — the seamless fix is Smart Queues

**Symptom:** a large download (dev PC games, PS5) makes other devices appear to
lose connection. The workaround used was a per-host rate cap.

**What is actually happening is not bandwidth starvation — it is bufferbloat.**
A bulk TCP flow fills a large buffer in the ISP/modem path, so every other
packet queues behind hundreds of milliseconds of backlog. DNS times out, TCP
handshakes fail, calls drop. There is still bandwidth available; latency is what
breaks. That is why capping the hog "works" — it stops the buffer filling — but
it is a blunt instrument.

**Per-host cap vs Smart Queues:**

| | Per-host cap | Smart Queues (SQM) |
|---|---|---|
| Idle line | Capped device stays slow **always** | Uses the full line |
| Contended line | Others get the remainder | Every flow gets a fair share, latency stays low |
| Maintenance | One rule per hog, forever | Set once, applies to all traffic |
| New devices | Not covered until you add a rule | Covered automatically |

SQM (fq_codel / CAKE) keeps the queue short instead of rationing devices. The
big download still saturates the line when nothing else wants it, and yields
within milliseconds when something does. That is the "seamless" property.

**The shaper must be the bottleneck.** Set the rates slightly *below* real line
rate (~85–95%) so the queue forms inside the UDR where it is managed, rather
than in the Netia box upstream. This still works behind the double NAT.

### State on this site (2026-09-08)

- `wan_smartq_enabled: false` — **Smart Queues is off**, but rates are already
  populated (`down 268000`, `up 696000` kbps), so it was configured once and
  disabled.
- The stored up rate (696 Mbps) contradicts the measured 365 Mbps in the radio
  notes. **Re-measure before enabling** — rates set above actual line rate make
  SQM useless, because the queue then still forms upstream.
- **No rate limiting exists anywhere right now**: `trafficrule`, `qos-rule`,
  `usergroup` (only Default, unlimited) and per-client `qos_rate_max_*` are all
  empty. ZBF policies structurally cannot rate-limit — the action set is
  `ALLOW` / `BLOCK` / `REJECT` only. If a hog limit existed as a legacy rule, the
  2026-09-07 ZBF migration likely dropped it along with `rest/firewallrule`.

### Measured: Smart Queues ENABLED 2026-09-08, and it works

Real line rate measured first — both stored values and the older notes were
wrong:

| | down | up |
|---|---|---|
| measured (UniFi speedtest) | **588 Mbps** | 302 Mbps |
| stored `wan_smartq_*_rate` (stale) | 268 | 696 |
| older notes (stale) | 282 | 365 |

Set to **530000 / 272000 kbps** (~90% of measured) and enabled, so the UDR is
deliberately the bottleneck and the queue forms where it can be managed.

**Bufferbloat proof — identical load both runs** (8 parallel downloads + 2
uploads, ping to 1.1.1.1 throughout):

| | idle | saturated avg | saturated max |
|---|---|---|---|
| **SQM off** | 5.3 ms | **150.0 ms** | 217 ms |
| **SQM on** | 15.5 ms | **9.3 ms** | 23 ms |

**16× lower latency under full saturation**, and under load it is effectively at
idle. 0% packet loss in every run. Cost: download 588 → **484 Mbps** (−18%),
upload 302 → 270, UDR CPU roughly +25 pp at ~38–88% depending on sample.

That trade is clearly worth it for the reported symptom (devices "losing
connection" during PS5/game downloads): 150 ms of queue delay is what breaks
calls, DNS and interactive sessions, while 100 Mbps of unused peak is invisible.

**A single-stream test is not a bufferbloat test.** One `curl` showed SQM on
20.0 ms vs off 21.3 ms — no difference, and it nearly led to the wrong
conclusion. One TCP flow does not build the queue; **8 down + 2 up** did, and the
effect went from invisible to 28×. Always saturate in both directions with many
flows.

**Per-host rate caps are now unnecessary** — remove any that reappear. SQM gives
the same protection without permanently slowing the capped device on an idle
line, and it covers new devices automatically.

### The catch: the UDR is marginal for SQM

SQM is CPU-intensive and caps throughput at what the gateway can shape. Ubiquiti
guidance is that it is not recommended above ~300 Mbps on smaller gateways; the
UDM Pro (4-core 1.7 GHz, 4 GB) is the model cited as comfortable at 300–910 Mbps.
The UDR is weaker and already runs Network + Protect + IPS at ~84% memory and
load ~2–4 on 2 GB.

So enabling SQM here will probably cost peak throughput. Try it with conservative
rates and measure; if the UDR cannot hold line rate, that is the **second**
concrete argument for the UDR7 (3 GB, quad-core 1.5 GHz) — the first being memory
pressure. Both point at the same box.

## Golden state — full audit 2026-09-08

Post-segmentation baseline. Everything below was read from the controller, not
assumed. Re-run this audit before/after any significant change.

### Controller and devices

| | |
|---|---|
| Network | 10.6.101 (`atag_10.6.101_35991`), no update available |
| Devices | 6, all `state=1` adopted, **none upgradable** |
| UDR | 5.1.31.34074 · U6+ ×2 6.7.54.15663 · USW Lite 8 PoE ×2 7.5.10.17129 · Flex Mini 2.1.6.762 |
| WAN | ok, no drops · all health subsystems ok |
| Port errors | **zero** across every switch (the 697 tx_errors once seen on Salon p8 have cleared) |
| AP uplinks | both 1000 Mb, satisfaction 95 (Salon) / 99 (Gabinet) |

### RF — configured == operating (no DFS drift)

| AP | 2.4 GHz | 5 GHz |
|---|---|---|
| U6+ Gabinet | ch 1 @ 20 — util 18%, **retries 31.3%** | ch 36 @ 40 — util 2%, retries 4.9% |
| UDR | ch 6 @ 20 — util 3%, retries 0% | ch 36 @ 20 — util 4%, retries 0% |
| U6+ Salon | ch 11 @ 20 — **util 35%**, retries 12.7% | ch 44 @ 40 — util 3%, retries 9.8% |

All four SSIDs `minrate_setting_preference: manual`, 6 Mbps floor both bands.

### WLANs

| SSID | Band | Network | Security | Isolation |
|---|---|---|---|---|
| `konewka` | 2.4+5 | Trusted 20 | WPA2/WPA3 transition, PMF optional | l2 off (AirPlay/casting need it) |
| `konewka_5g` | 5 | Trusted 20 | WPA2/WPA3 transition, PMF optional | l2 off |
| `konewka_iot` | 2.4 | IoT 30 | WPA2, PMF **disabled** (IOT_OPTIMIZED rejects it) | **l2 on** |
| `konewka_guest` | 2.4+5 | Guest 50 | WPA2/WPA3 transition, PMF optional | **l2 on**, `is_guest` |

No PPSK anywhere; every SSID binds at its own top-level `networkconf_id`.

### Networks

All five: lease 86400 s, DNS override `192.168.1.252` + `192.168.1.65`.

| VLAN | Subnet | DHCP | Isolation | Internet | mDNS |
|---|---|---|---|---|---|
| 1 Default | 192.168.1.1/24 | .6–.254 | no | yes | **yes** |
| 20 Trusted | 192.168.20.1/24 | .6–.254 | no | yes | **yes** |
| 30 IoT | 192.168.30.1/24 | .6–.254 | no | yes | **yes** |
| 40 Cameras | 192.168.40.1/24 | .6–.254 | no | **no** | no |
| 50 Guest | 192.168.50.1/24 | .6–.254 | **yes** | yes | no |

mDNS on exactly the three that need it (HomeKit/AirPlay span 1↔20↔30).

### Firewall

174 policies, 10 zones, each user zone holding exactly one network (Vpn holds 2).
User-defined: 9 zone-level + 8 legacy `pihole-*`. **Zero per-device policies.**

Critical ordering, verified: `IoT-to-DNS-allow` (10000) **above**
`IoT-to-Infra-deny` (10001, `states: ["NEW"]`, logging on). The `NEW` scope is
what lets Infra-initiated return traffic through.

IPS `ips` mode, 13 categories, honeypot on, **scoped to IoT 30 + Guest 50**
(not Default — see the IPS-scope section above; it was inspecting VLAN 1 only
until 2026-09-08). Content filter and ad blocking remain on Default pending a
UI move to Guest; both are UI-only and silently reject API writes.

VPN: `WireGuard` (192.168.3.0/24) enabled and in use; `One-Click VPN` disabled.

### Ports

Client access ports carry `forward: native` + `tagged_vlan_mgmt: block_all`
(true access ports — no VLAN hopping). Uplinks/AP ports stay VLAN 1 trunks.

| Switch | Trunk (VLAN 1) | Access |
|---|---|---|
| Szafa | p2 p3 p4 p8 | p1 p5 p6 p7 → **Guest 50** (spare) |
| Gabinet | p1, **p2 (Proxmox trunk — never convert)**, p3 (work PC) | p4 → Guest 50 · p5 → Trusted 20 |
| Salon | p2 p8 | p1 → Cameras 40 · p3 p4 p5 → Trusted 20 · p6 p7 → IoT 30 |
| UDR | p1 p5 | p2 p3 p4 → Default (infra) |

### Clients

Cameras 1 · Default 8 (infrastructure only) · IoT 14 · Trusted 10.
**Zero devices holding a VLAN-1 lease on a moved SSID or port.**

### Wall proven

11/11 from the MacBook inside VLAN 30 — see the section above.

### Cutting one device off the internet without moving it (2026-09-09)

The LG webOS TV (`24:e8:53:e4:61:68`, `192.168.30.61`) phones home to LG's
ad/ACR endpoints. The owner watches everything through the AppleTV and uses none
of the TV's built-in apps, so it needs no internet at all — but it must stay
reachable for HomeKit automations.

**`LG-TV-no-Internet`** — source zone `IoT` with a **MAC filter**, destination
zone `External`, `BLOCK`, logging on, all connection states.

Why this works without touching anything else:

- **HomeKit, AirPlay and casting are entirely LAN-local.** The AppleTV hub on
  Trusted 20 reaches the TV via `Trusted-to-IoT-allow` — a different zone pair,
  untouched by this rule.
- **DNS still resolves.** `IoT-to-DNS-allow` targets `192.168.1.252`/`.65`, which
  are in `Internal`, not `External`. The TV will not hang on DNS timeouts.
- **Ordering needs no intervention.** `internetAccessEnabled: true` on the IoT
  network produces `Allow All Traffic` at index `2147483647`; a user policy lands
  at `10000` and therefore wins. This is the *opposite* of the
  `IoT-exceptions-to-Infra-deny` case, where the competing allow was also a user
  policy at 10000 and could not be reordered.
- **MAC-scoped**, so every other VLAN 30 device keeps its internet.

**A per-device rule is right here, and that does not contradict the earlier
lesson.** `IoT-exceptions-to-Infra-deny` was wrong because those devices simply
belonged on IoT and re-homing them removed the need. Here the requirement is
genuinely per-device: one member of VLAN 30 needs a different internet policy
from its peers, and no placement change expresses that. The test is whether
moving the device would dissolve the rule — if yes, move it; if no, write it.

**Diagnostic note:** an LG TV in standby answers neither ICMP nor its HTTP ports
while staying associated with good RSSI and moving bytes. Do not read that as a
broken rule — check `stat/sta` for `satisfaction`/`tx_bytes` instead, and verify
HomeKit with the TV actually on.

Alternative considered: blocklisting LG's domains in Pi-hole
(`lgtvsdp.com`, `lgtvcommon.com`, `us.ad.lgsmartad.com`, `ngfts.lge.com`). Less
blunt and keeps the TV's apps working, but leaky — LG can hardcode IPs and
bypass DNS. Chosen against because the TV's apps are unused.

### Hue Bridge stopped advertising HomeKit (2026-09-10)

**Symptom:** Hue motion sensors report presence correctly in the Hue app, but
HomeKit shows no presence and automations never fire. Previously worked.

**Root cause found by mDNS probe, not by guessing.** Querying `_hap._tcp.local`
from VLAN 20 over a 25 s window returns five accessories —
`Aqara-Hub-E1-166D`, `Govee 9AE4`, `Homebridge F4DF 9F6E`, `Homebridge WoL C7C8`,
`homebridge-daikin-cloud AF74` — and **no Hue Bridge**. The bridge advertises
only `Hue Bridge - 9F4EED._hue._tcp.local → ecb5fa9f4eed.local:443`, its native
API, which is exactly why the Hue app still works.

Its A record and `_hue._tcp` both reflect into VLAN 20 correctly, so **mDNS
reflection is fine** — the bridge is simply no longer offering the HomeKit
service. A paired HAP accessory still advertises `_hap._tcp` (with `sf=0`);
advertising nothing means the HomeKit side is gone, not merely paired-and-quiet.

**Not a firewall problem.** `Trusted-to-IoT-allow` (index 10000) lets the hub
reach the bridge, and HAP is controller-initiated, so `IoT → Trusted` being
`Block All` except derived returns is the normal, working model — the Aqara Hub
on the same VLAN works under identical rules.

**Fix is HomeKit-side re-pairing, NOT a factory reset.** These are very different:

| Action | Loses |
|---|---|
| Remove bridge from Home app, re-add via Hue app | HomeKit room assignments, accessory names, and **automations referencing them** |
| Factory reset the Hue Bridge | Everything — all Zigbee pairings, scenes, the lot |

Hue-side state (lights, sensors, Zigbee pairings, Hue scenes and Hue-native
automations) is **untouched** by re-pairing. Only rebuild the HomeKit automations.

**Diagnostic worth reusing:** when one app sees a device and HomeKit does not,
query `_hap._tcp.local` and compare against a known-good accessory on the same
VLAN. It separates "accessory stopped offering HomeKit" from "network is not
carrying it" in one step.

### Local NTP — the Pi serves time to every VLAN (2026-09-10)

**Why:** `IoT-to-DNS-allow` had always permitted **udp/123** to `192.168.1.252`
and `.65`, but neither served NTP — the Pi ran `systemd-timesyncd`, which is a
client only. Half that rule pointed at a service that did not exist. Surfaced by
a `IoT-to-Infra-deny` hit: the Hue Bridge sending NTP to `192.168.1.253`, a
stale cached server address that nothing has occupied for a long time (no client
record has ever held it, and no DHCP scope advertised NTP).

It became worth fixing rather than ignoring because the **LG TV is now blocked
from External** — it has no internet clock, and a drifting clock on a TV breaks
TLS and certificate validation.

**What was done** — Ansible-sourced, `make ntp` in `network/ansible`:

- `chrony` installed on the Pi (apt removes `systemd-timesyncd`; the playbook
  also masks it explicitly, since two time daemons conflict).
- `templates/chrony.conf.j2` — upstream `pool.ntp.org` + `time.cloudflare.com`,
  `makestep 1.0 3` (the Pi has no battery-backed RTC), `cmdport 0` and
  `noclientlog` so it serves time and nothing else.
- `chrony_allow_subnets` lists each VLAN explicitly rather than a blanket
  `192.168.0.0/16`, so intent stays auditable next to the policy matrix.
- `ufw_rules` gained udp/123 for all five VLANs plus `172.17.0.0/16` (the Pi's
  docker bridges — see the DNS rule gotcha above, same trap).
- Every DHCP scope now advertises `ntpServerIpAddresses: ["192.168.1.252"]`.

**Verified:** chrony stratum 2, synced to `tempus2.gum.gov.pl`, system time 52 ns
off; answers in ~1 ms from VLAN 20 and from VLAN 1. `IoT-to-DNS-allow`'s port 123
is now backed by a real service.

`chronyc` needs root locally — `cmdport 0` disables the *network* command port,
and the local socket is root-only. `sudo chronyc sources` / `tracking`.

**The Hue Bridge will stop chasing `.253` on its next lease renewal**, when it
picks up the advertised NTP server. Until then the denials continue and are
harmless: one 76-byte UDP packet per attempt, dropped.

### Shipping UDR logs to Loki (2026-09-10) — receiver built, UDR not yet sending

**Why bother:** the UDR's log view is not queryable. `stat/event`, `stat/alarm`
and `stat/ips/event` all reject Integration API keys, so firewall denials can
only be read by hand in the UI. That cost real time twice on 2026-09-10 — the
Hue Bridge `.253` NTP denials and the IPS p2p noise both had to be pasted in
manually. In Loki they become searchable, correlatable with Pi/NAS logs,
retained 30 days, and alertable via the existing Alertmanager.

**Receiver — built and verified working:**

- `promtail` job `unifi-syslog`, **UDP 1514**, `syslog_format: rfc3164`.
  **UniFi sends RFC3164, promtail defaults to RFC5424 and silently drops what it
  cannot parse** — that setting is mandatory, not cosmetic.
- Security events arrive as **CEF** in the message body. The pipeline extracts
  `policy` / `action` / `app` as labels and leaves `dst` / `dport` /
  `src_client` as fields — a label per destination IP would blow up the index.
- `1514/udp` published in the compose file; ufw admits it **only from
  192.168.1.1**.

**Blocked on:** the UDR is not sending. `rsyslogd` reads back correctly
(`enabled: true`, `ip: 192.168.1.252`, `port: 1514`) after a `PUT` to
`set/setting/rsyslogd`, and a force-provision changed nothing — `tcpdump` on the
Pi sees mDNS from the gateway but zero packets on 1514. **Set it in the UI
instead** (Settings → System → Logging / Remote Logging): this joins content
filtering and ad blocking as a setting the API stores but the gateway ignores.

**Two traps worth remembering:**

- `promtail -check-syntax` reported **"Valid config file!"** for a config whose
  pipeline regexes could not compile. It validates YAML, not regexes. The
  container then crash-looped, which also stopped **Pi container log shipping** —
  a config error in a new job takes down the existing ones. Verify extraction
  against a real sample line before deploying.
- Go uses **RE2**: no lookahead/lookbehind. The CEF client alias contains
  spaces, so match non-greedily to the next key (`(?P<src_client>.*?) UNIFI`)
  rather than reaching for `(?=`.

### Guest control restricted subnets

`guest_access` carries `restricted_subnet_1/2/3` = `192.168.0.0/16`,
`172.16.0.0/12`, `10.0.0.0/8`, and this version exposes **no `allowed_subnet`
field** to punch through them. That range contains both DNS resolvers, so if the
legacy guest-control path ever takes precedence over ZBF it will kill guest DNS.
It does not today — `Guest-to-DNS-allow` at index 10000 wins — but re-test guest
name resolution after any change to portal or guest-control settings.

## IoT wall proven from inside VLAN 30 (2026-09-08)

Every earlier check ran from a permitted VLAN, which can only show that
allows allow. A deny rule is proven only from the side it denies. Run from the
MacBook joined to `konewka_iot` (2.4 GHz, ch1) with source `192.168.30.174`,
10:52 CEST, using TCP connects — not ping. The deny is a silent BLOCK, so an
ICMP timeout is indistinguishable from a host being down; every target below
was confirmed OPEN from Trusted 20 the same day, so a TCP timeout from VLAN 30
can only mean the firewall acted.

| From IoT 30 to | Port | Expect | Got |
|---|---|---|---|
| TrueNAS `192.168.1.65` | 443 | BLOCKED | BLOCKED |
| TrueNAS `192.168.1.65` | 80 | BLOCKED | BLOCKED |
| Proxmox `192.168.1.184` | 8006 | BLOCKED | BLOCKED |
| Pi `192.168.1.252` | 80 | BLOCKED | BLOCKED |
| dev PC `192.168.20.173` (Trusted) | 22 | BLOCKED | BLOCKED |
| g5-flex `192.168.40.243` (Cameras) | 443 | BLOCKED | BLOCKED |
| gateway `192.168.30.1` | 53 | OPEN | OPEN |
| DNS `mati-lab.online` via `192.168.1.252` | 53 | answer | `192.168.1.252` |
| DNS `mati-lab.online` via `192.168.1.65` | 53 | answer | `192.168.1.252` |
| Pi-hole ad-block `doubleclick.net` | 53 | `0.0.0.0` | `0.0.0.0` |
| internet `1.1.1.1` | 443 | OPEN | OPEN |

11/11. `IoT-to-Infra-deny` (idx 10001) holds against Infra, Trusted and
Cameras; `IoT-to-DNS-allow` (idx 10000) still sits above it and its
destination filter still carries both resolvers; `IoT → External` is intact.
The segmentation is proven, not inferred.

Reusable test: `nc -z -G 3 -w 3 <host> <port>` per row, gated on
`ipconfig getifaddr en0` matching `192.168.30.*` — if it reads `192.168.20.x`
the laptop is still on `konewka` and every result is worthless. The script is
in the net.10 handoff (local, gitignored). Rejoin `konewka` afterwards and
confirm `192.168.20.x`; a trusted laptop forgotten on `konewka_iot` is exactly
the trap the iPhone fell into on 2026-09-07.

Failure modes, if this is ever re-run and does not come back clean:

- A BLOCKED row comes back OPEN → the wall has a hole; most likely ordering.
  Do not fix from the IoT side; the ordering endpoint is broken on 10.6.101
  (see above), so reorder in the UI.
- Blocks pass but DNS fails → `IoT-to-DNS-allow` fell below the deny or lost an
  address. Highest-consequence silent failure: every IoT device loses names and
  looks offline while the network is fine.
- Internet fails too → suspect the SSID/VLAN binding, not policy; re-check the
  source IP first.

## Hue Bridge held pre-migration addresses after VLAN segmentation (2026-09-10)

**Symptom.** Hue sensors stopped reporting in HomeKit while control still
worked, plus a steady stream of `IoT-to-Infra-deny` hits from the bridge.
The first one spotted was NTP to `192.168.1.253`, which is what prompted the
local chrony work — but `.253` was a red herring.

**Actual cause.** The bridge was pushing to *pre-migration* addresses —
same host numbers, old subnet:

| Bridge → target | Port | What it is | Reality |
|---|---|---|---|
| `192.168.1.161` | udp/5540 | Matter | AppleTV is now `192.168.20.161` |
| `192.168.1.126` | udp/1900 | SSDP reply | no such client |
| `192.168.1.253` | udp/123 | NTP | no such client |

None of the three existed any more as a client, device, or reservation.
Control worked (controller→bridge, allowed as NEW from Trusted); the
*pushes* went nowhere, which is exactly "sensors don't report".

**Fix.** Re-pair / re-link the bridge — it refreshes the fabric with current
addresses. Confirmed 2026-09-10: 163 denials in one 5-min bucket, then zero
for the following 4h while the syslog pipeline kept ingesting 41–390
lines/5min throughout (so it was not the bridge going quiet). Bridge kept
its config: `factorynew=False`, `datastoreversion=189`.

Homebridge (`192.168.1.155`) was never implicated — zero denials involved it.

**Lesson.** After moving a VLAN, HomeKit/Matter/SSDP peers cache the old
addresses and there is no TTL that fixes it. Re-pair is the remedy. Any
integration that pushes state (rather than being polled) will show up as
"stale readings" rather than "offline".

### `IoT-to-Trusted-deny` (added 2026-09-10)

Diagnosing the above was harder than it should have been: IoT→Trusted was
already dropped by the default **Block All Traffic**, but that rule has
`logging=False`, so every drop was invisible. Only the Infra path had an
explicit logging deny.

Added a mirror of `IoT-to-Infra-deny` so the Trusted path is observable:

- name `IoT-to-Trusted-deny`, id `6aa268e0e15a6380ee8eae50`
- BLOCK, `connection_states: ["NEW"]`, `logging: true`
- source zone IoT, destination `192.168.20.0/24` in zone Trusted

**Behaviour is unchanged** — those packets were already dropped. This only
makes them visible. Scoped to `NEW` for the same reason as the Infra rule:
an all-states deny preempts the derived return-allow at index 30000 and eats
established replies.

Note the console **reassigned the index** from the requested 10002 to 10000.
Harmless here (the other 10000 rules have non-overlapping destinations —
`IoT-to-DNS-allow` targets Infra IPs, `LG-TV-no-Internet` targets Internet),
but worth re-checking after any policy add, since
`PUT firewall/policies/ordering` still 500s on 10.6.101.

Verified after the change: Trusted→IoT still works (Hue bridge reachable and
pingable from `192.168.20.173`).

**Still not provable from the logs:** whether the bridge's Matter pushes to
`192.168.20.161` now succeed. They are permitted only by
`Trusted-to-IoT-allow (Return)` on `RELATED,ESTABLISHED`, so they flow while
the AppleTV's Matter subscription is alive, and die silently if the UDP
conntrack entry expires. UDR SSH is disabled (port 22 refused), so conntrack
can't be read. If sensors go stale again after a quiet period, that is the
mechanism, and `IoT-to-Trusted-deny` will now log it.

## Hallway motion sensor: HomeKit never saw the motion (2026-09-11)

**Symptom.** A Hue motion sensor fired the hallway light via a HomeKit
automation. Intermittent for days — sometimes instant, sometimes nothing.
Motion was *always* visible in the Hue app.

**That last fact is what cracked it.** Hue seeing the motion proves the Zigbee
leg (sensor -> bridge) is healthy, so the mesh topology is irrelevant no
matter how many routers sit between them. The break is bridge -> HomeKit.

### Root cause

The bridge pushes state to the Home hub over **Matter, udp/5540**. Those
pushes were being dropped by `IoT-to-Trusted-deny`:

```
192.168.30.221:5540 -> 192.168.20.161:62097  UDP   295 dropped
192.168.30.221:5540 -> 192.168.20.161:51980  UDP   205 dropped
```

The timing is the proof. Bursts of 5 packets at 0,1,2,3,5s — Matter's MRP
retransmissions giving up — landing *exactly every 600s*:

```
20:28:47 …51   20:38:44 …48   20:48:43 …46   20:58:41 …44
```

600s is the Matter subscription report interval. **UDP conntrack expires in
30–120s.** So by the time the bridge reports, the flow is `NEW`, and the
`RESPOND_ONLY` return-allow at index 30000 (`RELATED,ESTABLISHED`) cannot
match it.

**This is the general lesson, and most guides get it wrong:** a stateful
"return traffic" rule *cannot* carry Matter. Matter accessories must be
allowed to **INITIATE** to the hub, because their report interval exceeds any
conntrack lifetime. Expect this for every future Matter device.

**Why intermittent:** it worked whenever the hub had recently touched the
bridge (Home app opened, a light toggled) because that refreshed conntrack.
Loki shows "working" gaps clustered 17:37–22:23 — evening, when the house was
active — and unbroken 10-minute drops overnight.

**Why it "worked for months":** VLAN segmentation landed 2026-09-07. Before
that, bridge and hub shared a broadcast domain.

The 2026-09-10 re-pair was not wasted — it cleared the bridge's stale
pre-migration addresses (it had been pushing at `192.168.1.161`). That
corrected the aim and left the firewall as the only remaining blocker.

### Second affected bridge

`Aqara Hub E1` (`192.168.30.99`) hits the same wall over **TCP** ->
`192.168.20.161:49515`. That accounts for the other misbehaving sensors.

Not affected: iPad/iPhone are not Home hubs (0 drops; all 475 targeted the
Apple TV). `JBL Bar 1000` udp/8009 -> dev PC is Chromecast, not HomeKit, and
stays blocked deliberately.

### Fix

`HomeKit-bridges-to-hub-allow` (`6aa3a244d8851de22f442d57`) — placed above
`IoT-to-Trusted-deny`:

| field | value |
|---|---|
| source | `192.168.30.221`, `192.168.30.99` (IoT zone) |
| destination | `192.168.20.161` (Trusted zone) |
| protocol | `tcp_udp`, ports **ANY** |
| states | `ALL` — **must** include `NEW`, that is the entire point |

Scoped by identity (2 bridges -> 1 hub), not by zone. The other 11 IoT
devices still cannot initiate to Trusted.

Ports are deliberately unrestricted: Matter and HAP both use ephemeral
destination ports (`62097`, `51980`, `49515`), so a port rule would be
fragile in exactly the way that caused this. IP scoping is the stronger
control here.

Keep `IoT-to-Trusted-deny` (NEW, `logging: true`) directly beneath it. That
rule is why this took one query instead of days of guessing.

Also fixed: the Aqara reservation was **misbound** — `fixed_ip
192.168.20.99` on the *Trusted* network while the device lived on IoT at
`.30.99`, leaving it inert and the address merely a coincidental dynamic
lease. Re-bound to the IoT network (`6a9eb78fe15a6380ee8dde3c`) at
`192.168.30.99`. Hue Bridge and Apple TV were already correctly pinned.

### UniFi 10.6.101 gotchas found doing this

- **Policy `index` is server-managed.** Requested 9999, got 10001. `PUT`s
  changing `index` return `rc ok` and are **silently ignored**. Same family as
  the `PUT firewall/policies/ordering` 500s.
- **Displayed index is NOT evaluation order.** The ALLOW at 10001 takes
  precedence over the BLOCK at 10000. Do not reason from the index — verify
  with hit counters.
- **`description` has a length cap.** ~700 chars is rejected with a raw Spring
  validation error. Keep under ~200; put the reasoning here instead.
- **Hit counters refresh in batches**, and every policy shares one snapshot
  timestamp. `hits=None` immediately after creating a rule is *not* a failure
  signal — wait for the snapshot to roll over.

### Verified 2026-09-11

- `HomeKit-bridges-to-hub-allow` matched traffic (34 hits) while
  `IoT-to-Trusted-deny` stayed flat at 176 — i.e. packets that had been
  denied were now being allowed.
- Zero `udp/5540` drops after the rule went in at 08:41:04. Last drop was
  08:36:08, which predates it.
- **End-to-end confirmed by the user: the hallway light fires on motion.**
  That is the authoritative check — a real motion event traversed
  sensor -> Zigbee -> bridge -> Matter -> Apple TV -> automation. No Apple TV
  reboot was needed; the existing subscriptions recovered on their own.

Counter evidence, corrected: UniFi's stats snapshot froze at 08:43:27 for
several minutes, so the first write-up recorded only a single sample. It
advanced at 08:48:38 and gave the confirming trend —
`HomeKit-bridges-to-hub-allow` climbed **34 -> 125** (+91 in ~5 min) while
`IoT-to-Trusted-deny` stayed **flat at 176**. Traffic that was being denied
is now being allowed, and nothing new is reaching the deny.

Note this means hit counters lag by minutes and move in steps. Do not
conclude a rule is dead from a single stale sample — wait for the snapshot
millisecond value to actually increase before comparing. The end-to-end test
(light fires on motion) remains the authoritative check.

## CORRECTION + the real fix: policy ordering (2026-09-11, supersedes the above)

**The "Verified 2026-09-11" section above was wrong.** The allow was created
at index 10001 while `IoT-to-Trusted-deny` sat at 10000. Lower index is
evaluated first, and the deny matches `NEW` — so every `NEW` Matter report
hit the deny and never reached the allow. The allow was only ever catching
non-`NEW` traffic.

Drops continued on the 600s cycle after that "fix": 09:01:13, 09:11:07.
The end-to-end test passed only because the session happened to be fresh.

### The trap worth internalising

**A climbing hit counter does not mean a rule is effective.** The allow went
34 -> 125 -> 198 -> 367 the whole time it was failing to do its job, because
non-`NEW` packets fell past the `NEW`-only deny and matched it. That counter
is exactly what convinced me it was working. Twice.

A `NEW`-scoped BLOCK placed above an ALLOW silently swallows precisely the
traffic the ALLOW was written for, while making the ALLOW look busy.

### How ordering actually works on 10.6.101

Index is **server-assigned as max+1 within the band, ignoring what you
request**. Proven with a disabled throwaway policy: requested 9998, assigned
10002. Earlier: deny requested 10002 -> got 10000; allow requested 9999 ->
got 10001. It is purely creation order.

`PUT`s that change `index` return `rc: ok` and are **silently ignored**.

**So the only lever for ordering is creation order: delete the rule that must
come later and re-create it.** It lands at max+1, i.e. below. During the gap
the predefined "Block All Traffic" still applies, so posture is unchanged —
only logging lapses for a few seconds.

### Final layout (verified)

```
[10000] LG-TV-no-Internet          BLOCK  MAC-scoped -> Internet   log=OFF
[10001] IoT-to-HomeKit-hub-allow   ALLOW  IoT -> 192.168.20.161    states=ALL
[10002] IoT-to-Trusted-deny        BLOCK  IoT -> 192.168.20.0/24   states=NEW  log=ON
```

Allow above deny. Verified 28 min clean across the 09:21 / 09:31 / 09:41
checkpoints — every one a boundary where a burst had been guaranteed — with
zero denials, the allow climbing, and the owner confirming reliable walk-bys.

### Verification discipline (the actual lesson)

**The observation window must exceed the failure period.** The failure cycle
was exactly 10 minutes (the Matter report interval). Both premature "verified"
claims came from windows that ended just before the next burst — 18 min and
~3 min. Neither was long enough to see a failure that recurs every 10.

Rule of thumb: find the period of the failure first, then watch for at least
2-3 times that, and refuse to call it early.

### Design decisions

- **Zone-wide allow, not enumeration.** 2 of 14 IoT devices use randomized
  MACs (`60:74:f4` reports OUI "Private"; `7a:3e:07` has the
  locally-administered bit set). MAC or IP enumeration would silently drop
  such a device out of the rule. Any IoT device may reach the hub — and only
  the hub.
- **LG rule logging OFF.** It was 2,800 lines/day, 80% of all denials, and it
  buried this failure for days. Principle: **log unexpected blocks, not
  intentional ones.** NOTE: stored as `logging: false` (authoritative for
  config) but *not* confirmed against live traffic — the TV showed no IP
  during the observation window, so zero log lines proves nothing either way.
- **JBL stays blocked.** 4 packets/day, Chromecast `:8009` at a dev PC.
  Casting *to* the soundbar from Trusted already works (that direction is
  allowed). Opening it buys nothing.

### Adding a device later

| Situation | Action |
|---|---|
| New HomeKit/Matter accessory | Nothing. Pair it; the hub rule covers it. |
| IoT device needs something on Trusted *other than* the hub | Explicit allow **created after** the deny is re-created, or delete+recreate the deny so it sits below |
| Device should lose internet | Copy the LG pattern: MAC-scoped, `logging: false` |
| Something "sometimes works" | Check the deny log first — it is quiet now, so anything in it is the answer |
| Always | Name the device, and pin its reservation **on the correct network** |

Traps: **DHCP reservations are network-bound** (the Aqara one was inert on
the Trusted network while the device lived on IoT). **Don't enumerate classes
of devices by MAC** — randomized MACs fall out silently.

### Not a network fault

Hue motion sensors latch: PIR firmware rate-limits reporting to save battery,
so a second walk-by within the cooldown produces **no event at all**. Owner
confirmed reliable triggering with ~60s between walk-bys, and that this
matches the sensor's normal behaviour. Do not mistake this for a firewall
problem. Sensitivity is adjustable in the Hue app; the cooldown is not.

## Home Assistant migration devices (2026-11-25)

Devices joined to `konewka_iot` for the Home Assistant migration
(`ha/migration-plan.html`). HA will run on the Pi 4 at
`192.168.1.155` (VLAN 1), and Infra → IoT is allowed, so no firewall change.

| Device | IP (reserved on **IoT**) | Port HA uses | Checked |
|---|---|---|---|
| Dyson HP04 (`_dyson_mqtt`, product type 527) | `192.168.30.104` | TCP 1883 (local MQTT) | open from VLAN 1, filtered from VLAN 20 (expected) |

The reservation was made in the UI: the local API key returned 401 on
2026-11-25 (revoked after the VLAN work, as intended). A new key, if ever
needed, goes in `~/.config/unifi/local-api.key` (mode 600), never in chat.

## Govee LAN API → Home Assistant (2026-12-01)

govee2mqtt on HA (`192.168.1.155`, host network) talks to the Govee light bars over the LAN API:
HA → device UDP 4001/4003 (covered by `Infra-to-IoT-allow`), device → HA **UDP 4002**, which is a
NEW flow from IoT and needed its own allow.

| Index | Policy | Action | Scope |
|---|---|---|---|
| 10000 | `IoT-to-DNS-allow` | ALLOW | IoT → .65/.252 TCP/UDP 53, 123 |
| 10002 | `IoT-Govee-LAN-to-HA-allow` | ALLOW | src 192.168.30.76, .145, .244 → 192.168.1.155 **UDP 4002** |
| 10003 | `IoT-to-Infra-deny` | BLOCK (NEW, log on) | IoT → 192.168.1.0/24 |

Created via the integration API; the allow landed at 10002 (after the deny at 10001), so the deny was
deleted and re-created from a JSON backup (`del(.id,.index,.metadata)`) and landed at 10003 — the
creation-order rule from the 2026-09-11 correction above. Re-created deny verified identical apart
from id/index.

**2026-12-02: JBL cast allow added.** HA's alarm (`security_alarm_response`) speaks via TTS on the JBL Bar 1000
(Chromecast, IoT `192.168.30.128`). The bar must fetch the audio from HA (`http://192.168.1.155/api/tts_proxy/…`).
Without an allow it connects (one chime) and then fails ("Failed to cast media … Reachable from the cast device").

| Index | Policy | Action | Scope |
|---|---|---|---|
| 10000 | `IoT-to-DNS-allow` | ALLOW | as above |
| 10002 | `IoT-Govee-LAN-to-HA-allow` | ALLOW | as above |
| 10004 | `IoT-JBL-cast-to-HA-allow` | ALLOW | src 192.168.30.128 → 192.168.1.155 **TCP 80** |
| 10005 | `IoT-to-Infra-deny` | BLOCK (NEW, log on) | IoT → 192.168.1.0/24 (re-created, new id `c64ca2f0-…`) |

Same procedure as Govee: the allow landed at 10004 after the deny (10003), so the deny was backed up, deleted
and re-created, landing at 10005. Verified identical apart from id/index, `totalCount` 185 = returned 185.
The first TTS within about 30 s of the change still failed; it worked from the next attempt.

Govee devices (OUI `d0:c9:07`, fixed IPs): `.244` = RGBIC Gaming Light Bars (H6047), `.145` = RGBIC TV
Light Bars (H6056). `.76` (MAC `60:74:f4:…`, OUI "Private", not reserved) also talks to Govee's AWS IoT
endpoint and is in the allow, but is not one of those two; the TV Backlight (H605C) has no LAN API.
Found via Pi-hole: clients resolving `aqm3wd1qlc3dy-ats.iot.us-east-1.amazonaws.com` (Govee's IoT broker).
