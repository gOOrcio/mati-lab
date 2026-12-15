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

if __name__ == "__main__":
    unittest.main()
