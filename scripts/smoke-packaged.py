"""Exercise the distributed backend without touching any real cloud files."""
import json, os, re, subprocess, sys, tempfile
from pathlib import Path
from urllib.request import Request, urlopen
import fitz

binary=Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory() as tmp:
 root=Path(tmp);drive=root/'drive';downloads=root/'downloads';drive.mkdir();downloads.mkdir();(drive/'Eingang').mkdir()
 pdf=root/'scan.pdf';doc=fitz.open();page=doc.new_page();page.insert_text((72,72),'Rechnung Testprojekt\nRechnungsdatum: 03.12.2026');doc.save(pdf);doc.close()
 env={**os.environ,'ABLAGE_DATA_DIR':str(root/'state'),'ABLAGE_DRIVE_PATH':str(drive),'ABLAGE_DOWNLOADS_PATH':str(downloads)}
 process=subprocess.Popen([str(binary),'--no-browser','--port','0'],env=env,stdout=subprocess.PIPE,text=True)
 try:
  base=json.loads(process.stdout.readline())['url']
  html=urlopen(base,timeout=10).read().decode();token=re.search("const token='([^']+)'",html).group(1)
  def post(path,value,raw=False):
   body=value if raw else json.dumps(value).encode()
   return json.load(urlopen(Request(base+'/api/'+path,data=body,headers={'X-App-Token':token}),timeout=15))
  state=json.load(urlopen(Request(base+'/api/state',headers={'X-App-Token':token}),timeout=10))
  assert state['connection']['cloud']=='unverified'
  post('config',{'fallback':'Eingang','rules':[]})
  item=post('upload?name=scan.pdf',pdf.read_bytes(),True)
  analysis=post('analyze',item)
  assert analysis['date']=='2026-12-03',analysis
  assert analysis['method'].startswith('PDF-Text'),analysis
  item.update(analysis)
  [approval]=post('confirm-batch',{'items':[item]})
  assert approval['ok'];item.update(approval)
  result=post('commit',{'items':[item]})
  assert result[0]['ok'],result
  assert (drive/'Eingang'/analysis['proposedName']).read_bytes()==pdf.read_bytes()
  old=downloads/'ready.txt';old.write_text('Angebot Testprojekt');os.utime(old,(0,0))
  prepared=subprocess.run([str(binary),'--prepare-downloads'],env=env,capture_output=True,text=True,check=True,timeout=10)
  assert json.loads(prepared.stdout)['mode']=='prepare_only'
  assert len(json.load(urlopen(Request(base+'/api/candidates',headers={'X-App-Token':token}),timeout=10)))==1
  assert old.exists()
  print('Gebündelte App: Start, PDF-Analyse, Benennung und verifizierte Ablage erfolgreich.')
 finally:
  process.terminate();process.wait(timeout=10)
