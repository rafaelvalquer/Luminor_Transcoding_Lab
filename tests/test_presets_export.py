import unittest,sys,pathlib,json,io,csv,zipfile,threading
from unittest.mock import Mock,patch
import xml.etree.ElementTree as ET
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import server,presets,export_results
class PresetTests(unittest.TestCase):
 def test_all_presets_valid(self):
  with patch('server.os.cpu_count',return_value=32):
   for p in presets.PRESETS:
    with self.subTest(p=p['id']):server.validate(p['config'])
  self.assertEqual(len(presets.BY_ID),len(presets.PRESETS))
 def test_resolution(self):
  i={'logical_cpus':2,'avx2':True}
  with patch('server.available_engines',return_value=['baseline','avx2-pitch']),patch('server.os.cpu_count',return_value=2):
   tasks,skipped=server.resolve_suite({'ids':['quick','cores16','encoder'],'overrides':{'seconds':2,'repeat':1}},i)
  self.assertEqual(len(tasks),2);self.assertEqual(tasks[0]['config']['engines'],['baseline','avx2-pitch']);self.assertEqual(tasks[0]['config']['seconds'],2);self.assertTrue(skipped);self.assertNotEqual(tasks[0]['run_id'],tasks[1]['run_id'])
 def test_matched_research_preset_requires_both_builds(self):
  request={'ids':['exp-ryzen-c4']}
  target=presets.BY_ID['exp-ryzen-c4']['config']['engines']
  machine={'logical_cpus':2,'avx2':True}
  with patch('server.available_engines',return_value=target[:1]):
   with self.assertRaisesRegex(ValueError,'Nenhum preset executável'):
    server.resolve_suite(request,machine)
  with patch('server.available_engines',return_value=target):
   tasks,skipped=server.resolve_suite(request,machine)
  self.assertEqual(tasks[0]['config']['engines'],target)
  self.assertEqual(skipped,[])
 def test_postfilter_preset_requires_decoder_and_codec_pipeline(self):
  config=presets.BY_ID['exp-postfilter-short-term']['config']
  for overrides in ({'direction':'encode'},{'pipeline':'scheduler'}):
   with self.subTest(overrides=overrides),self.assertRaisesRegex(ValueError,'Decoder em lote exige'):
    server.validate({**config,**overrides})
 def test_research_record_preserves_validated_source(self):
  config=server.validate(presets.BY_ID['exp-ryzen-c4']['config'])
  engine=config['engines'][1]
  row={'ready':True,'commit':'validated-source','sha256':'validated-binary',
       'classification':'experimental','trace_frames':21504}
  process=Mock(stdout=['{"type":"result"}'],wait=Mock(return_value=0))
  with patch.dict(server.STATE,{'results':[]},clear=False),patch('server.subprocess.Popen',return_value=process),\
       patch('server.clock_snapshot'),patch('server.info',return_value={'research':{engine:row}}),\
       patch('server.git_commit',return_value='running-checkout'),patch('server.save_result'):
   server.CANCEL.clear()
   record=server.run_one(config,engine,200,1,'run','suite','preset')
  self.assertEqual((record['commit'],record['build_sha256']),('validated-source','validated-binary'))
 def test_queue_rotation(self):
  c=server.validate({'engines':['baseline','scalar','avx2-pitch'],'repeat':3,'calls':10});seen=[];server.CANCEL.clear()
  with patch('server.run_one',side_effect=lambda c,e,n,r,*args:seen.append((r,e))):server.execute_case(c,'test','suite','preset')
  self.assertEqual(seen,[(1,'baseline'),(1,'scalar'),(1,'avx2-pitch'),(2,'scalar'),(2,'avx2-pitch'),(2,'baseline'),(3,'avx2-pitch'),(3,'baseline'),(3,'scalar')])
 def test_cancel_and_continue(self):
  c=server.validate({'engines':['baseline'],'calls':10});server.CANCEL.clear();tasks=[{'name':name,'run_id':name.lower(),'config':c,'status':'pending'} for name in ('A','B')]
  with patch.dict(server.STATE,{'suite':{'id':'suite','index':0},'tasks':tasks,'running':True,'log':[]},clear=False),patch('server.checkpoint'),patch('server.execute_case',side_effect=[RuntimeError('A fail'),True]):
   server.execute_queue(tasks,'suite');self.assertEqual(server.STATE['tasks'][0]['status'],'error');self.assertEqual(server.STATE['tasks'][1]['status'],'done');self.assertFalse(server.STATE['running'])
  server.CANCEL.set()
  with patch('server.run_one') as r:server.execute_case(c,'t','s','p');r.assert_not_called()
  server.CANCEL.clear()
 def test_exports(self):
  r={'id':'1','run_id':'r','timestamp':'2026-12-02','engine':'baseline','calls':200,'repeat':1,'config':{'mode':'throughput','profile':False},'metrics':{'cpu_us_per_frame':19.2758,'fps':48400.2,'profile':[{'name':'Pitch','ns':100,'calls':2}]},'sustainable':False}
  data=list(csv.reader(io.StringIO(export_results.csv_bytes([r]).decode('utf-8-sig')),delimiter=';'));i=data[0].index('cpu_us_per_frame');self.assertEqual(data[1][i],'19,2758')
  data=list(csv.reader(io.StringIO(export_results.csv_bytes([r],False).decode('utf-8-sig'))));self.assertEqual(data[1][i],'19.2758')
  with zipfile.ZipFile(io.BytesIO(export_results.xlsx_bytes([r]))) as z:
   self.assertIsNone(z.testzip());xml=ET.fromstring(z.read('xl/worksheets/sheet1.xml'));ns={'x':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'};cell=xml.find(f".//x:c[@r='{export_results.letters(i)}2']/x:v",ns);self.assertEqual(cell.text,'19.2758');ET.fromstring(z.read('xl/worksheets/sheet2.xml'))
 def test_decoder_occupancy_export(self):
  hist=[0,0,0,0,3,0,0,0,6]
  record={'metrics':{'decoder_batch_hist':hist,'decoder_simd_batches':6,'decoder_simd_frame_share':0.8}}
  exported=list(csv.DictReader(io.StringIO(export_results.csv_bytes([record],False).decode('utf-8-sig'))))[0]
  self.assertEqual(json.loads(exported['decoder_batch_hist']),hist)
  self.assertEqual(exported['decoder_simd_batches'],'6')
  self.assertEqual(exported['decoder_simd_frame_share'],'0.8')
  with zipfile.ZipFile(io.BytesIO(export_results.xlsx_bytes([record]))) as book:
   xml=ET.fromstring(book.read('xl/worksheets/sheet1.xml'))
   ns={'x':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
   column=export_results.letters(export_results.FIELDS.index('decoder_simd_batches'))
   self.assertEqual(xml.find(f".//x:c[@r='{column}2']/x:v",ns).text,'6')
if __name__=='__main__':unittest.main()
