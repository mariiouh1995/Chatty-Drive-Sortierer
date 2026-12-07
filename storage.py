"""Read-only, bounded directory sitemap. No file contents or account credentials."""
import json, os, shutil, time
from pathlib import Path

def locations(data,drive,downloads):
 home=Path.home();candidates=[('Mac','Macintosh HD',Path('/')),('Lokal','Benutzerordner',home),('Lokal','Dokumente',home/'Documents'),('Lokal','Downloads',home/'Downloads'),('iCloud','iCloud Drive',home/'Library/Mobile Documents/com~apple~CloudDocs'),('iCloud','iCloud Downloads',downloads)]
 cloud=home/'Library/CloudStorage'
 if cloud.is_dir():
  try:candidates += [('Cloud',p.name,p) for p in cloud.iterdir() if p.is_dir() and not p.is_symlink() and not p.name.startswith('.')]
  except OSError:pass
 candidates.append(('Google Drive','Google Drive · Meine Ablage',drive))
 volumes=Path('/Volumes')
 if volumes.is_dir():
  try:candidates += [('Laufwerk',p.name,p) for p in volumes.iterdir() if p.is_dir() and not p.is_symlink() and not p.name.startswith('.') and p.name!='com.apple.TimeMachine.localsnapshots']
  except OSError:pass
 saved=data/'locations.json'
 if saved.exists():candidates += [('Hinzugefügt',Path(p).name or p,Path(p)) for p in json.loads(saved.read_text())]
 result=[];seen=set()
 for kind,label,path in candidates:
  key=str(path)
  if key in seen:continue
  seen.add(key)
  result.append({'kind':kind,'label':label,'path':key})
 return result

def add_location(data,value):
 if not isinstance(value,str) or not Path(value).is_absolute():raise ValueError('Bitte einen absoluten Ordnerpfad wählen')
 p=Path(value).expanduser().resolve(strict=True)
 if not p.is_dir():raise ValueError('Speicherort ist kein Ordner')
 if not os.access(p,os.R_OK|os.X_OK):raise ValueError('Keine Leseberechtigung für diesen Ordner')
 saved=data/'locations.json';existing=json.loads(saved.read_text()) if saved.exists() else []
 if str(p) not in existing:existing.append(str(p))
 temp=data/('locations-'+__import__('secrets').token_hex(8)+'.tmp');temp.write_text(json.dumps(existing));temp.replace(saved)
 return str(p)

def sitemap(path):
 root=Path(path);deadline=time.monotonic()+1.5;remaining=[200]
 def scan(p,depth):
  node={'name':p.name or str(p),'path':str(p),'children':[],'files':0,'folders':0,'partial':False}
  if p.is_symlink():node['status']='Verknüpfung wird nicht verfolgt';return node
  try:
   with os.scandir(p) as entries:
    dirs=[]
    for entry in entries:
     if remaining[0]<=0 or time.monotonic()>deadline:node['partial']=True;break
     if entry.name.startswith('.'):continue
     remaining[0]-=1
     if entry.is_symlink():continue
     if entry.is_dir(follow_symlinks=False):node['folders']+=1;dirs.append(Path(entry.path))
     else:node['files']+=1
   for child in sorted(dirs,key=lambda x:x.name.lower()):
    if len(node['children'])>=20 or time.monotonic()>deadline:node['partial']=True;break
    node['children'].append(scan(child,depth-1) if depth else {'name':child.name,'path':str(child),'expandable':True})
   node['status']='Lesbar'
  except PermissionError:node['status']='Keine Berechtigung'
  except FileNotFoundError:node['status']='Nicht verbunden'
  except OSError:node['status']='Nicht erreichbar'
  return node
 tree=scan(root,1)
 try:
  usage=shutil.disk_usage(root);tree['capacity']=usage.total;tree['free']=usage.free
 except OSError:pass
 return tree
