import copy
import json
import unittest
from catalog import load_snapshot, validate, manifest, safe_json, hologram, ledger_rows

class PublicInventoryTests(unittest.TestCase):
    def setUp(self):
        self.s = load_snapshot()
    def test_public_only(self):
        self.assertTrue(all(r['visibility']=='public' for r in validate(self.s)))
        self.assertTrue(all(r['public'] is True for r in manifest(self.s)['stars']))
    def test_private_denied(self):
        self.s['rows'][0]['visibility']='private'
        with self.assertRaises(ValueError): validate(self.s)
    def test_duplicate_denied(self):
        self.s['rows'].append(copy.deepcopy(self.s['rows'][0]))
        with self.assertRaises(ValueError): validate(self.s)
    def test_unpinned_denied(self):
        self.s['rows'][0]['revision']='main'
        with self.assertRaises(ValueError): validate(self.s)
    def test_html_breakout(self):
        v=safe_json({'value':'</script><script>alert(1)</script>&'})
        self.assertNotIn('<',v)
        self.assertNotIn('>',v)
        self.assertNotIn('&',v)
        self.assertEqual(json.loads(v)['value'],'</script><script>alert(1)</script>&')
    def test_projection(self):
        m=manifest(self.s)
        self.assertEqual(len(m['stars']),sum(x['kind']=='model' for x in self.s['rows']))
        self.assertEqual(len(m['orbits']),sum(x['kind']=='space' for x in self.s['rows']))
        self.assertEqual(len(ledger_rows(self.s)),len(self.s['rows']))
        self.assertNotIn('__MANIFEST__',hologram(self.s))
        self.assertIn('no live receipt',m['receipts'][0])
