import json, unittest
from unittest.mock import patch
import app

class CosmosV3Tests(unittest.TestCase):
    def test_models_schema(self):
        for row in app.MODELS:
            self.assertEqual(len(row), 5)
            name, fam, upd, dl, pub = row
            self.assertTrue(name and fam and upd)
            self.assertIsInstance(dl, int)
            self.assertIsInstance(pub, bool)

    def test_ledger_rows_match_models(self):
        rows = app.ledger_rows()
        self.assertEqual(len(rows), len(app.MODELS))
        for r in rows:
            self.assertEqual(len(r), 5)
            self.assertIn(r[4], ('public', 'private'))

    def test_manifest_json_valid(self):
        m = json.loads(app.manifest_json())
        self.assertEqual(len(m['stars']), len(app.MODELS))
        self.assertEqual(len(m['orbits']), len(app.SPACES))
        self.assertEqual(len(m['gauntlet']['challengers']) + 1, len(app.gauntlet_rows()))

    def test_gauntlet_rows_shape(self):
        for row in app.gauntlet_rows():
            self.assertEqual(len(row), 4)

    def test_baked_receipts_present(self):
        self.assertGreaterEqual(len(app.RECEIPTS_BAKED), 1)

    def test_probe_button_wiring(self):
        clicks = [
            fn for fn in app.demo.fns.values()
            if (app.probe_btn._id, "click") in fn.targets
        ]
        self.assertEqual(len(clicks), 1)
        self.assertIs(clicks[0].fn, app.probe_gateway)
        self.assertEqual(clicks[0].inputs, [])
        self.assertEqual(clicks[0].outputs, [app.probe_out])

    @patch("cosmos_readiness._get_json")
    def test_invalid_model_list_holds_in_ui(self, fetch):
        for data in (None, 42, False, {}, "invalid"):
            with self.subTest(data=data):
                fetch.side_effect = [(200, {"status": "ok"}), (200, {"data": data})]
                result = app.probe_gateway()
                self.assertIn("Cosmos readiness HOLD", result)
                self.assertIn("Cosmos model listing", result)
                self.assertIn("dedicated GPU lease receipt", result)

    @patch("cosmos_readiness._get_json")
    def test_public_metadata_guard_explains_each_missing_signal(self, fetch):
        fetch.side_effect = [
            (200, {"scope": "model_metadata", "ready": True, "inference_verified": False}),
            (200, {"data": [{"id": "other-model"}]}),
        ]
        result = app.probe_gateway()
        for part in ("HOLD", "model metadata only", "Cosmos model listing", "dedicated GPU lease"):
            self.assertIn(part, result)
        self.assertEqual(fetch.call_count, 2)

    @patch("cosmos_readiness._get_json")
    def test_gateway_probe_fail_closed(self, fetch):
        import cosmos_readiness
        fetch.side_effect = [
            (200, {"status": "ok"}),
            (200, {
                "data": [{
                    "id": cosmos_readiness.COSMOS_MODEL_ID,
                    "revision": cosmos_readiness.COSMOS_MODEL_SHA,
                }],
                # A public listing cannot supply the dedicated lease.
                "lease_receipt": {
                    "state": "LEASED", "owner": "cosmos", "gpu_uuid": "fixture",
                    "dedicated": True, "busy": False,
                },
            }),
        ]
        result = app.probe_gateway()
        self.assertEqual(result, "Cosmos readiness HOLD — missing dedicated GPU lease receipt")
        self.assertEqual([args.args[0] for args in fetch.call_args_list], [
            app.GATEWAY + "/health", app.GATEWAY + "/v1/models",
        ])

if __name__ == '__main__':
    unittest.main()
