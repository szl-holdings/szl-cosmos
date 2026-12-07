import json,unittest
from unittest.mock import patch
from app import inventory,sanitize,PublicCache,app,checked_url
def row(i='model',**kw):
    return {'id':'SZLHOLDINGS/'+i,'private':False,'sha':'a'*40,'lastModified':'2026-12-07T00:00:00Z',**kw}
class Tests(unittest.TestCase):
    def test_public(self):self.assertEqual(sanitize(row(),'models')['visibility'],'public')
    def test_private(self):
        for flag in [True,None,'false',0]:
            with self.assertRaises(ValueError):sanitize(row(private=flag),'models')
    def test_bad_id(self):
        for name in ['OTHER/name','SZLHOLDINGS/<script>','SZLHOLDINGS/../x']:
            with self.assertRaises(ValueError):sanitize(row(id=name),'models')
    def test_revision(self):
        with self.assertRaises(ValueError):sanitize(row(sha='main'),'models')
    def test_pagination(self):
        def read(u,k):
            if 'cursor=two' in u:return [row('second')],''
            return [row(k)],'<https://huggingface.co/api/'+k+'?cursor=two>; rel="next"'
        self.assertEqual(inventory(read)['counts'],dict.fromkeys(('models','datasets','spaces'),2))
    def test_duplicate(self):
        with self.assertRaises(ValueError):inventory(lambda u,k:([row(),row()],''))
    def test_cross_host(self):
        with self.assertRaises(ValueError):inventory(lambda u,k:([row()],'<https://other.invalid/api/'+k+'>; rel="next"'))
    def test_loop(self):
        with self.assertRaises(ValueError):inventory(lambda u,k:([row()],'<'+u+'>; rel="next"'))
    def test_unsafe_url(self):
        for u in ['http://huggingface.co/api/models','https://huggingface.co.evil/api/models','https://huggingface.co/api/spaces']:
            with self.assertRaises(ValueError):checked_url(u,'models')
    def test_expired_data_not_served(self):
        t=[0];calls=[]
        def load():
            calls.append(1)
            if len(calls)>1:raise RuntimeError('failure')
            return {'rows':[row()]}
        c=PublicCache(load,lambda:t[0]);self.assertTrue(c.read()['rows']);t[0]=31
        with self.assertRaises(RuntimeError):c.read()
        self.assertIsNone(c.data)
        with self.assertRaises(RuntimeError):c.read()
        self.assertEqual(len(calls),2)
    def test_api_failure(self):
        status=[]
        with patch('app.CACHE.read',side_effect=RuntimeError('private detail')):
            b=b''.join(app({'REQUEST_METHOD':'GET','PATH_INFO':'/api/inventory'},lambda s,h:status.append(s)))
        self.assertEqual(status,['503 Service Unavailable']);self.assertEqual(json.loads(b)['rows'],[]);self.assertNotIn(b'private detail',b)
    def test_health_and_headers(self):
        out=[];data=b''.join(app({'REQUEST_METHOD':'GET','PATH_INFO':'/healthz'},lambda s,h:out.append((s,dict(h)))))
        self.assertEqual(out[0][0],'200 OK');self.assertIn('Content-Security-Policy',out[0][1]);self.assertEqual(len(json.loads(data)['source_files']),6)
    def test_unknown_path(self):
        out=[];app({'REQUEST_METHOD':'GET','PATH_INFO':'/../app.py'},lambda s,h:out.append(s));self.assertEqual(out,['404 Not Found'])
if __name__=='__main__':unittest.main()
