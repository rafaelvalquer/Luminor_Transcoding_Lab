import unittest,sys,pathlib,threading,json,urllib.request,urllib.error,tempfile
from unittest.mock import patch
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
 def test_capacity_can_confirm_above_a_failed_load(self):
  attempts=[]
  def run(config,engine,calls,repeat,*args):
   attempts.append((calls,config['seconds']))
   return {'id':str(repeat),'sustainable':calls==15,
           'metrics':{'late':int(calls!=15),'missing':0,'p99_ms':2,
                      'cpu_percent_workers':20,'workers':[{'cpu_percent':20}]}}
  c=server.validate({'calls':10,'max_calls':16,'seconds':1,'sweep':True,'engines':['baseline']})
  with tempfile.TemporaryDirectory() as temp:
   directory=pathlib.Path(temp)
   with patch.object(server,'RESULTS',directory),patch.object(server,'run_one',side_effect=run),patch.object(server,'append_log'):
    server.execute_capacity(c,'baseline','run','suite','Capacity test')
   result=json.loads((directory/'capacity'/'run-baseline.json').read_text())
  self.assertEqual(result['confirmed_calls'],15)
  self.assertEqual(attempts.count((10,1)),3)
  self.assertEqual(attempts.count((15,30)),3)
 def test_resume_runs_only_pending_trials(self):
  c=server.validate({'repeat':2,'engines':['baseline','scalar']})
  original=[{'run_id':'run','repeat':1,'engine':'baseline'}]
  with patch.object(server,'run_one') as trial:
   self.assertTrue(server.execute_case(c,'run','suite','preset',original))
   self.assertEqual([(r.args[1],r.args[3]) for r in trial.call_args_list],
                    [('scalar',1),('scalar',2),('baseline',2)])
if __name__=='__main__':unittest.main()
