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

    @patch("cosmos_readiness._get_json")
    def test_full_evidence_is_ready(self, get_json):
        get_json.side_effect = [
            (200, {"status": "ok"}),
            (200, {"data": [{"id": cosmos_readiness.COSMOS_MODEL_ID}]}),
        ]
        result = cosmos_readiness.probe_cosmos_gateway(
            lease_receipt={"state": "LEASED", "owner": "cosmos", "gpu_uuid": "gpu-1"}
        )
        self.assertIn("READY", result)


if __name__ == "__main__":
    unittest.main()
