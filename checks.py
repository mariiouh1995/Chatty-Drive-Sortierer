"""Keep slow cloud/mount reads outside the responsive local HTTP service."""
import json, subprocess, sys
from pathlib import Path
ROOT=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))
def child(kind,args):
 if kind=='folders':
  from folder_index import scan
  scan(args[0]);return
 if kind=='duplicates':
  from analysis import duplicates
  result=duplicates(Path(args[0]),Path(args[1]))
 elif kind=='storage':
  from storage import sitemap
  result=sitemap(args[0])
 else:raise ValueError('Unbekannte Prüfung')
 print(json.dumps(result))
def run(kind,args,fallback):
 command=([sys.executable,'--check-'+kind,*map(str,args)] if getattr(sys,'frozen',False) else [sys.executable,str(ROOT/'checks.py'),kind,*map(str,args)])
 try:
  result=subprocess.run(command,capture_output=True,text=True,timeout=2.5)
  if result.returncode==0:return json.loads(result.stdout.splitlines()[-1])
 except subprocess.TimeoutExpired as error:
  if kind=='folders' and error.output:
   try:return json.loads(error.output.splitlines()[-1])
   except (ValueError,IndexError):pass
 except (OSError,ValueError):pass
 return fallback

def isolated_duplicates(source,drive):
 return run('duplicates',[source,drive],{'matches':[],'complete':False,'label':'Zeitlimit erreicht – Dublettenprüfung unvollständig'})
def isolated_sitemap(path):
 return run('storage',[path],{'name':Path(path).name or path,'path':path,'children':[],'partial':True,'status':'Zeitlimit erreicht – Laufwerk reagiert nicht rechtzeitig'})
if __name__=='__main__':child(sys.argv[1],sys.argv[2:])

def isolated_folders(root):return run('folders',[root],{'items':[],'complete':False})
