import importlib.util,json,tempfile,threading,unittest,sys
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
sys.path.insert(0,str(Path(__file__).parent))
import server as app
from analysis import describe

class Workflow(unittest.TestCase):
 def test_dates(self):
  a=describe('Scan123.txt','Rechnung Musterprojekt\nRechnungsdatum: 03.12.2026\nBetrag 200 EUR')
  self.assertTrue(a['proposedName'].startswith('2026-12-03 – Rechnung'))
  self.assertIsNone(describe('Scan123.txt','Termin 03.12.2026 oder 04.12.2026')['date'])
  self.assertTrue(describe('2026-12-01 Rechnung.txt','Datum: 03.12.2026')['warnings'])
 def test_workflow(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);app.DATA=root/'data';app.DATA.mkdir();app.STAGE=app.DATA/'staging';app.STAGE.mkdir();app.CONFIG=app.DATA/'config.json';app.DRIVE=root/'drive';app.DRIVE.mkdir();app.DOWNLOADS=root/'downloads';app.DOWNLOADS.mkdir()
   for name in ['Projekt','Eingang']:(app.DRIVE/name).mkdir()
   server=app.ThreadingHTTPServer(('127.0.0.1',0),app.Handler);threading.Thread(target=server.serve_forever,daemon=True).start();base='http://127.0.0.1:'+str(server.server_port)
   def post(path,value,raw=False):
    body=value if raw else json.dumps(value).encode()
    return json.load(urlopen(Request(base+'/api/'+path,data=body,headers={'X-App-Token':app.TOKEN})))
   try:
    with self.assertRaises(HTTPError):urlopen(Request(base+'/api/config',data=b'{}'))
    with self.assertRaises(HTTPError):post('config',{'fallback':'Neuer Ordner','rules':[]})
    post('config',{'fallback':'Eingang','rules':[{'keyword':'Musterprojekt','folder':'Projekt'}]})
    upload=post('upload?name=Scan123.txt',b'Rechnung Musterprojekt\nRechnungsdatum: 03.12.2026',True)
    report=post('analyze',upload);self.assertEqual(report['folder'],'Projekt');self.assertEqual(report['date'],'2026-12-03');upload.update(report)
    self.assertFalse(post('commit',{'items':[upload]})[0]['ok'])
    upload.update(post('confirm',upload))
    self.assertTrue(post('commit',{'items':[upload]})[0]['ok'])
    target=app.DRIVE/'Projekt'/report['proposedName'];self.assertTrue(target.exists())
    source=app.DOWNLOADS/'different-name.txt';source.write_bytes(target.read_bytes())
    item={'source':'downloads','id':source.name,'folder':'Eingang'};item.update(post('confirm',item))
    report=post('analyze',item);self.assertTrue(report['duplicates']['matches']);self.assertTrue(post('commit',{'items':[item]})[0]['status'].startswith('Bereits vorhanden'));self.assertFalse((app.DRIVE/'Eingang'/source.name).exists());self.assertTrue(source.exists())
    source.write_text('different');item['folder']='New folder';self.assertFalse(post('commit',{'items':[item]})[0]['ok']);self.assertFalse((app.DRIVE/'New folder').exists())
    item['folder']='Eingang';item['proposedName']='saved.txt';item.update(post('confirm',item));self.assertTrue(post('commit',{'items':[item]})[0]['ok']);source.write_text('changed');item.update(post('confirm',item));self.assertFalse(post('commit',{'items':[item]})[0]['ok']);self.assertEqual((app.DRIVE/'Eingang/saved.txt').read_text(),'different')
    item['proposedName']='../outside';self.assertFalse(post('commit',{'items':[item]})[0]['ok'])
   finally:server.shutdown();server.server_close()
if __name__=='__main__':unittest.main()
