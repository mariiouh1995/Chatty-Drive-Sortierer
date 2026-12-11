import concurrent.futures, json, tempfile, threading, unittest, os, subprocess, time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import server as app

class ParallelAndSecurity(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
  self.saved={key:getattr(app,key) for key in ['DATA','STAGE','CONFIG','DRIVE','DOWNLOADS']}
  app.DATA=self.root/'state';app.DATA.mkdir();app.STAGE=app.DATA/'staging';app.STAGE.mkdir();app.CONFIG=app.DATA/'config.json';app.DRIVE=self.root/'drive';app.DRIVE.mkdir();app.DOWNLOADS=self.root/'downloads';app.DOWNLOADS.mkdir();(app.DRIVE/'Eingang').mkdir()
  self.server=app.UploadServer(('127.0.0.1',0),app.Handler);self.start()
 def start(self):
  threading.Thread(target=self.server.serve_forever,daemon=True).start();self.base='http://127.0.0.1:'+str(self.server.server_port)
 def tearDown(self):
  self.server.shutdown();self.server.server_close()
  for key,value in self.saved.items():setattr(app,key,value)
  self.tmp.cleanup()
 def request(self,path,body=None,headers=None):
  h={'X-App-Token':app.TOKEN};h.update(headers or {})
  if body is not None and not isinstance(body,bytes):body=json.dumps(body).encode()
  return urlopen(Request(self.base+path,data=body,headers=h),timeout=15)
 def test_security_and_read_only_sitemap(self):
  for headers in [{'Host':'attacker.example'},{'Origin':'https://attacker.example'},{'X-App-Token':'invalid'},{'Sec-Fetch-Site':'cross-site'}]:
   with self.assertRaises(HTTPError) as caught:self.request('/api/state',headers=headers)
   self.assertEqual(caught.exception.code,403)
  with self.assertRaises(HTTPError):urlopen(self.base+'/api/state')
  with self.request('/') as response:
   self.assertEqual(response.headers['Cache-Control'],'no-store');self.assertEqual(response.headers['X-Frame-Options'],'DENY');self.assertIn("frame-ancestors 'none'",response.headers['Content-Security-Policy']);self.assertIn(('nonce="'+app.NONCE+'"').encode(),response.read())
  for name in ['../bad.txt','.ssh','a\nb.txt']:
   from urllib.parse import quote
   with self.assertRaises(HTTPError):self.request('/api/upload?name='+quote(name,safe=''),b'unsafe')
  with self.assertRaises(HTTPError):self.request('/api/storage/tree',{'path':str(self.root/'not-added')})
  chosen=self.root/'chosen';chosen.mkdir();(chosen/'Project').mkdir();(chosen/'Project'/'example.txt').write_text('keep');(chosen/'.ssh').mkdir();(chosen/'external-link').symlink_to(self.root,target_is_directory=True)
  canonical=json.load(self.request('/api/locations',{'path':str(chosen)}))['path'];before=set(chosen.rglob('*'))
  tree=json.load(self.request('/api/storage/tree',{'path':canonical}))
  self.assertEqual([x['name'] for x in tree['children']],['Project']);self.assertEqual(set(chosen.rglob('*')),before);self.assertEqual((chosen/'Project/example.txt').read_text(),'keep')
 def test_nested_target_and_confirmation(self):
  fallback=app.DRIVE/'00_Eingang/Manuell zuordnen';fallback.mkdir(parents=True)
  target=app.DRIVE/'01_Privat/Allianz Krankenversicherung';target.mkdir(parents=True)
  app.FOLDER_CACHE['time']=0
  self.request('/api/config',{'fallback':'00_Eingang/Manuell zuordnen','rules':[]}).close()
  folder,reason=app.destination('Allianz Krankenversicherung Jahresbeitrag')
  self.assertEqual(folder,'01_Privat/Allianz Krankenversicherung')
  self.assertEqual(app.destination('Dokument ohne erkennbaren Bezug')[0],'00_Eingang/Manuell zuordnen')
  item=json.load(self.request('/api/upload?name=policy.txt',b'Allianz Krankenversicherung Jahresbeitrag'))
  item['folder']=folder
  self.assertFalse(json.load(self.request('/api/commit',{'items':[item]}))[0]['ok'])
  item.update(json.load(self.request('/api/confirm',item)))
  changed=dict(item,folder='00_Eingang/Manuell zuordnen')
  self.assertFalse(json.load(self.request('/api/commit',{'items':[changed]}))[0]['ok'])
  self.assertTrue(json.load(self.request('/api/commit',{'items':[item]}))[0]['ok'])
  self.assertTrue((target/'policy.txt').exists())
 def test_batch_approval_and_policy_change(self):
  items=[json.load(self.request('/api/upload?name=doc-'+str(i)+'.txt',('body '+str(i)).encode())) for i in range(2)]
  for item in items:item['folder']='Eingang'
  results=json.load(self.request('/api/confirm-batch',{'items':items}))
  self.assertTrue(all(r['ok'] for r in results))
  for item,result in zip(items,results):item['confirmation']=result['confirmation']
  items[0]['proposedName']='changed.txt'
  self.assertFalse(json.load(self.request('/api/commit',{'items':[items[0]]}))[0]['ok'])
  self.request('/api/config',{'fallback':'Eingang','rules':[],'naming':'standardize'}).close()
  self.assertFalse(json.load(self.request('/api/commit',{'items':[items[1]]}))[0]['ok'])
  results=json.load(self.request('/api/confirm-batch',{'items':items}))
  for item,result in zip(items,results):item['confirmation']=result['confirmation']
  self.assertTrue(all(r['ok'] for r in json.load(self.request('/api/commit',{'items':items}))))
 def test_prepared_downloads_are_read_only_and_require_approval(self):
  from policy import prepare,read
  source=app.DOWNLOADS/'Nested';source.mkdir();file=source/'offer.txt';file.write_text('Angebot Testprojekt')
  os.utime(file,(time.time()-700,time.time()-700))
  photo=app.DOWNLOADS/'photo.jpg';photo.write_bytes(b'photo');os.utime(photo,(time.time()-700,time.time()-700))
  before=file.read_bytes();snapshot=prepare(app.DATA,app.DOWNLOADS)
  self.assertEqual(len(snapshot['items']),1);self.assertEqual(file.read_bytes(),before)
  candidates=json.load(self.request('/api/candidates'));self.assertEqual(len(candidates),1)
  item=candidates[0];item['folder']='Eingang'
  self.assertFalse(json.load(self.request('/api/commit',{'items':[item]}))[0]['ok'])
  item.update(json.load(self.request('/api/confirm',item)))
  self.assertTrue(json.load(self.request('/api/commit',{'items':[item]}))[0]['ok'])
  self.assertEqual(json.load(self.request('/api/candidates')),[]);self.assertTrue(file.exists());self.assertEqual(file.read_bytes(),before)
  self.assertFalse(read(app.DATA)['safety']['create_folders'])
 def test_changed_prepared_source_requires_new_preparation(self):
  from policy import prepare
  file=app.DOWNLOADS/'document.txt';file.write_text('Original version')
  os.utime(file,(time.time()-700,time.time()-700))
  prepare(app.DATA,app.DOWNLOADS)
  item=json.load(self.request('/api/candidates'))[0];item['folder']='Eingang'
  item.update(json.load(self.request('/api/confirm',item)))
  file.write_text('Changed document, not the previously prepared version')
  os.utime(file,(time.time()-700,time.time()-700))
  self.assertEqual(json.load(self.request('/api/candidates')),[])
  for endpoint in ('/api/analyze','/api/confirm'):
   with self.assertRaises(HTTPError) as caught:self.request(endpoint,item)
   self.assertEqual(caught.exception.code,400)
   self.assertIn('erneut vorbereiten',json.load(caught.exception)['error'])
  self.assertFalse(json.load(self.request('/api/commit',{'items':[item]}))[0]['ok'])
  self.assertFalse((app.DRIVE/'Eingang'/file.name).exists())
  prepare(app.DATA,app.DOWNLOADS)
  fresh=json.load(self.request('/api/candidates'))[0];fresh['folder']='Eingang'
  fresh.update(json.load(self.request('/api/confirm',fresh)))
  self.assertTrue(json.load(self.request('/api/commit',{'items':[fresh]}))[0]['ok'])
  self.assertEqual((app.DRIVE/'Eingang'/file.name).read_bytes(),file.read_bytes())
  self.assertTrue(file.exists())
 def test_connection_does_not_claim_cloud_success(self):
  state=json.load(self.request('/api/state'))
  self.assertEqual(state['connection']['local'],'readable');self.assertEqual(state['connection']['cloud'],'unverified')
 def test_twenty_simultaneous_uploads(self):
  self.run_twenty(False)
 @unittest.skipUnless(os.environ.get("NATIVE_UPLOAD_TEST_BINARY"),"Nativer Testclient wird beim Mac-Build kompiliert")
 def test_twenty_native_uploads(self):
  self.run_twenty(True)
 def run_twenty(self,native):
  self.server.shutdown();self.server.server_close()
  barrier=threading.Barrier(20);lock=threading.Lock();active=[0];peak=[0]
  class GatedHandler(app.Handler):
   def do_POST(handler):
    with lock:active[0]+=1;peak[0]=max(peak[0],active[0])
    try:barrier.wait(timeout=10);super().do_POST()
    finally:
     with lock:active[0]-=1
  self.server=app.UploadServer(('127.0.0.1',0),GatedHandler);self.start()
  def upload(i):
   body=('Unique upload '+str(i)).encode()*1000
   data=json.load(self.request('/api/upload?name=batch-'+str(i)+'.txt',body))
   self.assertEqual((app.STAGE/data['id']).read_bytes(),body);return data['id']
  if native:
   folder=self.root/'native-files';folder.mkdir()
   for i in range(20):(folder/('native-'+str(i)+'.txt')).write_text('Native test '+str(i))
   result=subprocess.run([os.environ['NATIVE_UPLOAD_TEST_BINARY'],self.base,str(folder)],env={**os.environ,'ABLAGE_TEST_TOKEN':app.TOKEN},capture_output=True,text=True,timeout=35)
   self.assertEqual(result.returncode,0,result.stdout+result.stderr)
   ids=[p.name for p in app.STAGE.iterdir() if p.suffix!='.json']
  else:
   with concurrent.futures.ThreadPoolExecutor(max_workers=20) as pool:ids=list(pool.map(upload,range(20)))
  self.assertEqual(peak[0],20);self.assertEqual(len(set(ids)),20)
  restored=json.load(self.request('/api/staged'));self.assertEqual(len(restored),20);self.assertEqual({i['id'] for i in restored},set(ids))

if __name__=='__main__':unittest.main()
