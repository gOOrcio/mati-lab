"""Run: python3 nas/hermes-alert-relay/test_relay.py"""
import hashlib, hmac, json, os, sys, unittest
sys.path.insert(0, os.path.dirname(__file__))
import relay  # noqa: E402

AM = {"status": "firing", "externalURL": "http://alertmanager:9093", "alerts": [
    {"status": "firing", "labels": {"alertname": "ScrapeTargetDown", "severity": "warning", "instance": "x:9100", "secret": "no"},
     "annotations": {"summary": "down"}, "startsAt": "2026-12-15T20:00:00Z"},
    {"status": "resolved", "labels": {"alertname": "Old"}, "annotations": {}},
    {"status": "firing", "labels": {"alertname": "Watchdog"}, "annotations": {}}]}
GRAFANA = {"orgId": 1, "status": "firing", "alerts": [
    {"status": "firing", "labels": {"alertname": "hermes-investor-plugin-missing", "container": "ix-hermes"},
     "annotations": {"description": "skill not found"}, "startsAt": "t"}]}

class T(unittest.TestCase):
    def test_keeps_only_firing_non_watchdog(self):
        c = relay.condense(AM)
        self.assertEqual(c["count"], 1)
        self.assertEqual(c["source"], "alertmanager")
        self.assertNotIn("secret", c["alerts"][0]["labels"])
        self.assertIn("ScrapeTargetDown (severity=warning, instance=x:9100)", c["text"])
    def test_grafana_shape(self):
        c = relay.condense(GRAFANA)
        self.assertEqual(c["source"], "grafana")
        self.assertIn("skill not found", c["text"])
    def test_nothing_firing(self):
        self.assertIsNone(relay.condense({"status": "resolved", "alerts": [{"status": "resolved", "labels": {"alertname": "A"}}]}))
        self.assertIsNone(relay.condense({"alerts": [{"labels": {"alertname": "Watchdog"}}]}))
    def test_signature_matches_hermes_v2(self):
        body, ts, secret = b'{"a":1}', "1700000000", "s" * 32
        want = hmac.new(secret.encode(), ts.encode() + b"." + body, hashlib.sha256).hexdigest()
        self.assertEqual(relay.sign(secret, body, ts), want)
    def test_budget(self):
        b = relay.Budget(2)
        self.assertEqual([b.take(), b.take(), b.take()], [True, True, False])

class Logs(unittest.TestCase):
    def test_selector_from_host_container_instance(self):
        self.assertEqual(relay.loki_selector({"host": "nas", "container": "grafana"}), '{host="nas", container=~".*grafana.*"}')
        self.assertEqual(relay.loki_selector({"instance": "192.168.1.252:9100"}), '{host="network-pi"}')
        self.assertIsNone(relay.loki_selector({"job": "node", "host": "unknown-box"}))
    def test_scrub(self):
        out = relay.scrub("x Authorization: Bearer abc123 password=hunter2 api_key: zzz")
        for leaked in ("abc123", "hunter2", "zzz"):
            self.assertNotIn(leaked, out)
    def test_context_dedupes_and_caps(self):
        calls = []
        def fake(sel):
            calls.append(sel); return ["E" * 300] * 30
        alerts = [{"labels": {"host": "nas"}}, {"labels": {"host": "nas"}}, {"labels": {"host": "network-pi"}}]
        out = relay.log_context(alerts, fetch=fake)
        self.assertEqual(len(calls), 2)
        self.assertLessEqual(len(out), relay.LOG_CONTEXT_MAX + 20)
    def test_context_without_labels(self):
        self.assertIn("no logs were fetched", relay.log_context([{"labels": {}}], fetch=lambda s: ["x"]))
    def test_loki_down_is_empty(self):
        old = relay.LOKI_URL; relay.LOKI_URL = "http://127.0.0.1:9"
        try:
            self.assertEqual(relay.fetch_logs('{host="nas"}'), [])
        finally:
            relay.LOKI_URL = old

if __name__ == "__main__":
    unittest.main()
