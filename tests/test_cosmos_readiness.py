import http.client
import unittest
from unittest.mock import patch

import cosmos_readiness


class CosmosReadinessTests(unittest.TestCase):
    def test_invalid_gateway_holds(self):
        self.assertIn("HOLD", cosmos_readiness.probe_cosmos_gateway("http://localhost"))

    @patch("cosmos_readiness._get_json")
    def test_missing_model_and_lease_holds(self, get_json):
        get_json.side_effect = [
            (200, {"status": "ok"}),
            (200, {"data": [{"id": "szl-fast"}]}),
        ]
        result = cosmos_readiness.probe_cosmos_gateway()
        self.assertIn("HOLD", result)
        self.assertIn("Cosmos model listing", result)
        self.assertIn("dedicated GPU lease receipt", result)

    def setUp(self):
        self.record = {"id": cosmos_readiness.COSMOS_MODEL_ID,
                       "revision": cosmos_readiness.COSMOS_MODEL_SHA}
        self.lease = {"state": "LEASED", "owner": "cosmos", "gpu_uuid": "gpu-1",
                      "dedicated": True, "busy": False}

    def probe(self, data, lease, health=None):
        with patch("cosmos_readiness._get_json", side_effect=[
            (200, {"status": "ok"} if health is None else health),
            (200, {"data": data}),
        ]):
            return cosmos_readiness.probe_cosmos_gateway(lease_receipt=lease)

    def test_complete_profile_is_explicitly_scoped(self):
        actual = self.probe([self.record], self.lease)
        self.assertIn("profile READY", actual)
        self.assertIn("generation and payment authorization remain unverified", actual)

    def test_missing_revision_and_malformed_registries_hold(self):
        for data in (None, 1, {}, "bad", [1], [self.record, {}], [self.record] * 2,
                     [{"id": self.record["id"]}], [dict(self.record, revision="main")]):
            with self.subTest(data=data):
                self.assertIn("HOLD", self.probe(data, self.lease))

    def test_shared_busy_unknown_and_malformed_leases_hold(self):
        for changes in ({"busy": True}, {"busy": 0}, {"dedicated": 1}, {"dedicated": False},
                        {"gpu_uuid": "  "}, {"gpu_uuid": 123}, {"owner": "other"}, {"state": "EXPIRED"}):
            with self.subTest(changes=changes):
                self.assertIn("HOLD", self.probe([self.record], self.lease | changes))
        for field in self.lease:
            partial = self.lease.copy()
            del partial[field]
            self.assertIn("HOLD", self.probe([self.record], partial))

    @patch("cosmos_readiness.urllib.request.build_opener")
    def test_unreadable_gateway_responses_hold(self, build_opener):
        response = build_opener.return_value.open.return_value.__enter__.return_value
        response.status = 200
        for payload, error in (
            (http.client.IncompleteRead(b"partial"), "IncompleteRead"),
            (b"[" * 2000 + b"]" * 2000, "nested array"),
        ):
            with self.subTest(error=error):
                response.read.side_effect = [b'{"status":"ok"}', payload]
                result = cosmos_readiness.probe_cosmos_gateway(lease_receipt=self.lease)
                self.assertIn("Cosmos readiness HOLD", result)
                # The recursion limit varies between runtimes. Decoding
                # an array and refusing its shape is also a valid HOLD.
                if error == "nested array":
                    self.assertRegex(result, "RecursionError|Cosmos model listing")
                else:
                    self.assertIn(error, result)
                self.assertNotIn("partial", result)

    @patch("cosmos_readiness.urllib.request.build_opener")
    def test_decoder_recursion_failure_holds(self, build_opener):
        response = build_opener.return_value.open.return_value.__enter__.return_value
        response.status = 200
        response.read.return_value = b"{}"
        with patch("cosmos_readiness.json.loads", side_effect=RecursionError("partial")):
            result = cosmos_readiness.probe_cosmos_gateway(lease_receipt=self.lease)
        self.assertIn("Cosmos readiness HOLD", result)
        self.assertIn("RecursionError", result)
        self.assertNotIn("partial", result)

    def test_contradictory_health_holds(self):
        for health in ({"ok": True, "status": "down"}, {"ok": False, "status": "ok"}, {"ok": 1}):
            self.assertIn("HOLD", self.probe([self.record], self.lease, health))

    def test_noncanonical_https_is_rejected_before_network(self):
        with patch("cosmos_readiness._get_json") as fetch:
            self.assertIn("HOLD", cosmos_readiness.probe_cosmos_gateway("https://example.org"))
            fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
