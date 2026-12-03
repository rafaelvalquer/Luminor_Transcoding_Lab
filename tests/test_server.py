import unittest,sys,pathlib,threading,json,urllib.request,urllib.error
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]));import server
class TestServer(unittest.TestCase):
 def test_valid_config(self):
  c=server.validate({'calls':10,'workers':1,'engines':['baseline'],'mode':'realtime'});self.assertEqual(c['calls'],10);self.assertEqual(c['ptime'],20)
 def test_invalid_config(self):
  for raw in [{'calls':0},{'ptime':15},{'workers':0},{'engines':['/evil']},{'mode':'throughput','sweep':True},{'audio':'wav','wav':'../anything.wav'},{'batch':17}]:
   with self.subTest(raw=raw),self.assertRaises(ValueError):server.validate(raw)
 def test_http(self):
  s=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler);t=threading.Thread(target=s.serve_forever,daemon=True);t.start();url=f'http://127.0.0.1:{s.server_port}'
  try:
   for path in ['/','/style.css','/app.js','/api/state','/api/info','/api/history','/api/export.csv','/api/export.json','/api/datasets']:
    with urllib.request.urlopen(url+path) as r:self.assertEqual(r.status,200);self.assertTrue(r.read())
   req=urllib.request.Request(url+'/api/start',data=b'{"calls":0}',headers={'Content-Type':'application/json'})
   with self.assertRaises(urllib.error.HTTPError) as cm:urllib.request.urlopen(req)
   self.assertEqual(cm.exception.code,400)
   req=urllib.request.Request(url+'/api/cancel',data=b'{}',headers={'Content-Type':'application/json','Origin':'https://example.com'})
   with self.assertRaises(urllib.error.HTTPError) as cm:urllib.request.urlopen(req)
   self.assertEqual(cm.exception.code,403)
  finally:s.shutdown();s.server_close();t.join()
if __name__=='__main__':unittest.main()
