"""Alertmanager / Grafana -> Hermes webhook relay.

Alertmanager and Grafana can send a bearer token but cannot produce Hermes's
generic webhook signature (X-Webhook-Signature-V2 = hex HMAC-SHA256 of
"<timestamp>.<body>", plus X-Webhook-Timestamp). This relay sits between them:

  POST /alert   Authorization: Bearer <relay token>
                body: Alertmanager or Grafana webhook JSON (same top-level shape)
  GET  /health  liveness

It keeps only firing alerts (resolved-only notifications and the Watchdog
heartbeat are dropped: each forward costs an LLM triage run), condenses them to a
small JSON document, signs it and POSTs it to the Hermes webhook route. A sliding
one-hour budget caps forwards so an alert storm cannot become an LLM-bill storm;
ntfy still gets every alert directly, so nothing is lost by dropping here.

Stdlib only. Secrets are read from files (never env, never logged).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOG = logging.getLogger("hermes-alert-relay")

TARGET_URL = os.environ.get("TARGET_URL", "http://hermes-agent:8644/webhooks/homelab-alerts")
LISTEN_PORT = int(os.environ.get("LISTEN_PORT", "8080"))
MAX_PER_HOUR = int(os.environ.get("MAX_FORWARDS_PER_HOUR", "6"))
MAX_BODY = 512 * 1024
DROP_ALERTNAMES = {"Watchdog"}
LABEL_KEYS = ("severity", "host", "instance", "job", "container", "pool", "service")


def _read_secret(env_name: str) -> str:
    path = os.environ[env_name]
    with open(path, encoding="utf-8") as fh:
        value = fh.read().strip()
    if len(value) < 32:
        raise SystemExit(f"{env_name}: secret in {path} is shorter than 32 chars")
    return value


def condense(payload: dict) -> dict | None:
    """Firing alerts only, trimmed to what triage needs; None when nothing fires."""
    firing = []
    for alert in payload.get("alerts") or []:
        if not isinstance(alert, dict) or alert.get("status", "firing") != "firing":
            continue
        labels = alert.get("labels") or {}
        name = labels.get("alertname", "unknown")
        if name in DROP_ALERTNAMES:
            continue
        annotations = alert.get("annotations") or {}
        firing.append({
            "alertname": name,
            "labels": {k: labels[k] for k in LABEL_KEYS if k in labels},
            "summary": annotations.get("summary", ""),
            "description": annotations.get("description", ""),
            "starts_at": alert.get("startsAt", ""),
        })
    if not firing:
        return None
    source = "grafana" if "orgId" in payload or "grafana" in str(payload.get("externalURL", "")) else "alertmanager"
    lines = []
    for a in firing:
        where = ", ".join(f"{k}={v}" for k, v in a["labels"].items())
        detail = a["description"] or a["summary"]
        lines.append(f"- {a['alertname']} ({where}) since {a['starts_at']}: {detail}".strip())
    return {"source": source, "count": len(firing), "alerts": firing, "text": "\n".join(lines)}


def sign(secret: str, body: bytes, timestamp: str) -> str:
    return hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()


class Budget:
    """At most *limit* forwards in any rolling hour."""

    def __init__(self, limit: int) -> None:
        self.limit, self.sent, self.lock = limit, deque(), threading.Lock()

    def take(self) -> bool:
        now = time.monotonic()
        with self.lock:
            while self.sent and now - self.sent[0] > 3600:
                self.sent.popleft()
            if len(self.sent) >= self.limit:
                return False
            self.sent.append(now)
            return True


class Handler(BaseHTTPRequestHandler):
    relay_token = ""
    webhook_secret = ""
    budget = Budget(MAX_PER_HOUR)

    def log_message(self, fmt: str, *args) -> None:  # route access logs through logging
        LOG.info("%s %s", self.address_string(), fmt % args)

    def _reply(self, code: int, text: str) -> None:
        body = (text + "\n").encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        self._reply(200 if self.path == "/health" else 404, "ok" if self.path == "/health" else "not found")

    def do_POST(self) -> None:
        if self.path != "/alert":
            return self._reply(404, "not found")
        auth = self.headers.get("Authorization", "")
        if not hmac.compare_digest(auth.encode(), f"Bearer {self.relay_token}".encode()):
            return self._reply(401, "unauthorized")
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BODY:
            return self._reply(413, "bad length")
        try:
            payload = json.loads(self.rfile.read(length))
        except ValueError:
            return self._reply(400, "invalid json")
        condensed = condense(payload) if isinstance(payload, dict) else None
        if condensed is None:
            return self._reply(202, "nothing firing; dropped")
        if not self.budget.take():
            LOG.warning("hourly budget (%d) spent; dropping %d alert(s)", MAX_PER_HOUR, condensed["count"])
            return self._reply(202, "budget spent; dropped")
        body = json.dumps(condensed, separators=(",", ":")).encode()
        ts = str(int(time.time()))
        req = urllib.request.Request(TARGET_URL, data=body, method="POST", headers={
            "Content-Type": "application/json",
            "X-Webhook-Timestamp": ts,
            "X-Webhook-Signature-V2": sign(self.webhook_secret, body, ts),
        })
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                code = resp.status
        except urllib.error.HTTPError as exc:
            code = exc.code
        except OSError as exc:
            LOG.error("forward failed: %s", exc)
            return self._reply(502, "hermes unreachable")
        LOG.info("forwarded %d alert(s) from %s -> hermes %d", condensed["count"], condensed["source"], code)
        # Alertmanager/Grafana retry on 5xx; a Hermes 4xx is not going to fix itself.
        return self._reply(202 if code < 500 else 502, f"hermes {code}")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    Handler.relay_token = _read_secret("RELAY_TOKEN_FILE")
    Handler.webhook_secret = _read_secret("WEBHOOK_SECRET_FILE")
    LOG.info("listening on :%d -> %s (max %d/h)", LISTEN_PORT, TARGET_URL, MAX_PER_HOUR)
    ThreadingHTTPServer(("0.0.0.0", LISTEN_PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
