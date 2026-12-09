import json, unittest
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

    def test_gateway_probe_fail_closed(self):
        self.assertIsInstance(app.probe_gateway(), str)

if __name__ == '__main__':
    unittest.main()
