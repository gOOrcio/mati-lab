#!/bin/bash
# Restrict who can reach selected published Docker ports on the NAS.
#
# TrueNAS has no host firewall, and Docker-published ports bypass INPUT for IPv4
# (DNAT -> FORWARD), so the allow-list lives in Docker's DOCKER-USER chain, matched
# on the ORIGINAL destination port (conntrack), which survives the DNAT.
# IPv6 published ports ([::]:PORT) are served by docker-proxy, i.e. INPUT, so they
# are dropped there (nothing legitimate uses them over IPv6).
#
# Idempotent: every rule carries the comment tag below; a run deletes the tagged
# rules first, then re-adds them. Installed as a TrueNAS POSTINIT init script
# (see notes.md) so it survives reboots; Docker never flushes DOCKER-USER.
set -euo pipefail
TAG="mati-lab-port-allowlist"

# port -> allowed IPv4 sources (space-separated)
declare -A ALLOW=(
  # Hermes API server (/v1 + /health): runs agent work with an unsandboxed terminal.
  # Uptime Kuma on the Pi probes /health; dev PC for diagnostics.
  [30264]="192.168.1.252 192.168.20.173"
  # hermes-alert-relay: Alertmanager + Grafana on the Pi; dev PC for tests.
  [30265]="192.168.1.252 192.168.20.173"
)

purge() {  # $1 = iptables|ip6tables, $2 = chain
  local rules
  rules="$("$1" -S "$2" 2>/dev/null | grep -- "--comment $TAG" || true)"  # none on first run
  while read -r rule; do
    if [ -n "$rule" ]; then eval "$1 ${rule/#-A /-D }"; fi
  done <<< "$rules"
}

iptables -N DOCKER-USER 2>/dev/null || true
purge iptables DOCKER-USER
purge ip6tables INPUT

for port in "${!ALLOW[@]}"; do
  # Insert DROP first, then the allows above it (-I prepends).
  iptables -I DOCKER-USER -p tcp -m conntrack --ctstate NEW --ctorigdstport "$port" \
    -m comment --comment "$TAG" -j DROP
  for src in ${ALLOW[$port]}; do
    iptables -I DOCKER-USER -p tcp -s "$src" -m conntrack --ctstate NEW --ctorigdstport "$port" \
      -m comment --comment "$TAG" -j RETURN
  done
  ip6tables -I INPUT -p tcp --dport "$port" -m comment --comment "$TAG" -j DROP
done

echo "$(date -u +%FT%TZ) $TAG applied:"
iptables -S DOCKER-USER | grep -- "$TAG"
ip6tables -S INPUT | grep -- "$TAG"
