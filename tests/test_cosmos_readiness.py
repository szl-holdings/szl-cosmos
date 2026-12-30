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
        self.lease = {"state": "LEASED", "owner": "cosmos", "gpu_uuid": "GPU-1",
                      "lease_id": "fixture", "issued_at": 100, "expires_at": 400,
                      "dedicated": True, "busy": False}

    def probe(self, data, lease, health=None, *, observed="GPU-1", now=150):
        with patch("cosmos_readiness._get_json", side_effect=[
            (200, {"status": "ok"} if health is None else health),
            (200, {"data": data}),
        ]), patch('cosmos_readiness.time.time', return_value=now):
            return cosmos_readiness.probe_cosmos_gateway(
                lease_receipt=lease, observed_gpu_uuid=observed,
            )

    def test_complete_profile_is_explicitly_scoped(self):
        actual = self.probe([self.record], self.lease)
        self.assertIn("profile READY", actual)
        self.assertIn("generation and payment authorization remain unverified", actual)

    def test_observed_device_is_independent(self):
        for observed in (None, "GPU-2", True, "gpu-1", ""):
            with self.subTest(observed=observed):
                result = self.probe([self.record], self.lease, observed=observed)
                self.assertIn("HOLD", result)
                self.assertNotIn("GPU-1", result)
        for bad in ("gpu-1", "GPU-", "GPU-a\\b", "GPU-" + "a" * 125):
            self.assertIn("HOLD", self.probe(
                [self.record], self.lease | {"gpu_uuid": bad}, observed=bad,
            ))

    def test_scheduler_lifetime_and_exact_types(self):
        for now in (100, 100.0, 399.999):
            self.assertIn("profile READY", self.probe([self.record], self.lease, now=now))
        for now in (99, 400, 401, -1, "100", float("nan"), float("inf"), None):
            self.assertIn("HOLD", self.probe([self.record], self.lease, now=now))
        for change in ({"issued_at": 99}, {"expires_at": 401}, {"issued_at": 400},
                       {"expires_at": 99}, {"issued_at": 100.0}, {"expires_at": 400.0},
                       {"lease_id": "  "}, {"lease_id": 1}, {"lease_id": None}):
            self.assertIn("HOLD", self.probe([self.record], self.lease | change))
        short = self.lease | {"issued_at": 0, "expires_at": 1}
        self.assertIn("profile READY", self.probe([self.record], short, now=0.5))
        for changes, now in (({"issued_at": False}, 0), ({"expires_at": True}, 0),
                             ({}, False), ({"expires_at": 2}, True)):
            self.assertIn("HOLD", self.probe([self.record], short | changes, now=now))

    @patch("cosmos_readiness._get_json")
    def test_lease_expires_during_model_read(self, get_json):
        with patch("cosmos_readiness.time.time", return_value=399) as clock:
            def fetch(url, timeout):
                if url.endswith("/health"):
                    return 200, {"ok": True}
                clock.return_value = 400
                return 200, {"data": [self.record]}
            get_json.side_effect = fetch
            result = cosmos_readiness.probe_cosmos_gateway(
                lease_receipt=self.lease, observed_gpu_uuid="GPU-1",
            )
        self.assertIn("HOLD", result)

    @patch("cosmos_readiness.urllib.request.build_opener")
    def test_duplicate_json_keys_cannot_establish_health(self, build_opener):
        response = build_opener.return_value.open.return_value.__enter__.return_value
        response.status = 200
        for first, second in ((b'{"ok":false,"ok":true}', b'{}'),
                              (b'{"ok":true}', b'{"data":[{"id":"a","id":"b"}]}')):
            response.read.side_effect = [first, second]
            self.assertIn("ValueError", cosmos_readiness.probe_cosmos_gateway())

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

    def test_metadata_is_not_runtime_health_even_with_a_lease(self):
        health = {"service": "szl-inference-guard", "scope": "model_metadata",
                  "ready": True, "inference_verified": False, "reason": "model_list_valid"}
        for fields in ({}, {"ok": True}, {"status": "ok", "inference_verified": True}):
            with self.subTest(fields=fields):
                actual = self.probe([self.record], self.lease, {**health, **fields})
                self.assertIn("HOLD", actual)
                self.assertIn("model metadata only", actual)

    def test_negative_and_mistyped_readiness_flags_override_ok(self):
        for field in ("ready", "inference_verified"):
            for flag in (False, 0, 1, "true", None):
                with self.subTest(field=field, flag=flag):
                    actual = self.probe([self.record], self.lease, {"status": "ok", field: flag})
                    self.assertIn("HOLD", actual)
                    self.assertIn("backend health", actual)
        valid = {"ok": True, "ready": True, "inference_verified": True}
        self.assertIn("profile READY", self.probe([self.record], self.lease, valid))

    def test_contradictory_health_holds(self):
        for health in ({"ok": True, "status": "down"}, {"ok": False, "status": "ok"}, {"ok": 1}):
            self.assertIn("HOLD", self.probe([self.record], self.lease, health))

    def test_noncanonical_https_is_rejected_before_network(self):
        with patch("cosmos_readiness._get_json") as fetch:
            self.assertIn("HOLD", cosmos_readiness.probe_cosmos_gateway("https://example.org"))
            fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
