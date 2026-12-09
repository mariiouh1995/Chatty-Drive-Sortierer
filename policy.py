"""One versioned policy for the app and the Downloads preparation job."""
import hashlib,json,os,secrets,time
from pathlib import Path
VERSION=1
SAFETY={'require_confirmation':True,'create_folders':False,'delete_originals':False,'change_sharing':False,'photo_exports':'defer','background_mode':'prepare_only'}
def read(data):
 p=Path(data)/'config.json';config=json.loads(p.read_text()) if p.exists() else {}
 return {'version':VERSION,'fallback':config.get('fallback','00_Eingang/Manuell zuordnen'),'rules':config.get('rules',[]),'naming':config.get('naming','preserve'),'safety':dict(SAFETY)}
def publish(data):
 data=Path(data);value=read(data);p=data/('policy-'+secrets.token_hex(8)+'.tmp');p.write_text(json.dumps(value,ensure_ascii=False,indent=2));p.replace(data/'shared-policy.json');return value

def identity(path):
 stat=path.stat();return hashlib.sha256(json.dumps([str(path.resolve()),stat.st_size,stat.st_mtime_ns]).encode()).hexdigest()
def legacy_records(data):
 if Path(data).resolve()!=(Path.home()/'Library/Application Support/Ablage').resolve():return {}
 p=Path.home()/'Library/Application Support/Codex/Drive-Ablage/work/downloads_sync_state.json'
 try:
  values=json.loads(p.read_text()).get('files',{}).values()
  return {r['source']:{'driveId':r.get('drive_id') or r.get('id'),'verifiedAt':r.get('last_verified_at'),'note':'Historischer Migrationsnachweis – aktuelle Cloud-Erreichbarkeit erneut prüfen'} for r in values if isinstance(r,dict) and r.get('source') and (r.get('drive_id') or r.get('id'))}
 except (OSError,ValueError,TypeError):return {}

def prepare(data,source):
 data=Path(data);source=Path(source).resolve()
 if not source.is_dir():raise ValueError('Downloads-Quelle nicht erreichbar; keine leere Prüfliste erzeugt')
 rows=[];skipped=0;legacy=legacy_records(data)
 # Only metadata is read. Packages, media exports and incomplete downloads stay untouched.
 media={'.jpg','.jpeg','.png','.heic','.raw','.cr2','.cr3','.nef','.arw','.dng','.mov','.mp4','.m4v','.wav','.mp3'}
 packages={'.app','.photoslibrary','.fcpbundle','.pages','.key','.numbers','.rtfd','.logicx','.band'}
 for root,dirs,files in os.walk(source,followlinks=False):
  dirs[:]=[d for d in dirs if not d.startswith('.') and Path(d).suffix.lower() not in packages and not (Path(root)/d).is_symlink() and not any(w in d.lower() for w in ('export','webres','preview'))]
  for name in files:
   p=Path(root)/name
   if name.startswith('.') or p.is_symlink() or p.suffix.lower() in media|{'.part','.tmp','.download','.crdownload'}:skipped+=1;continue
   try:
    stat=p.stat()
    if time.time()-stat.st_mtime<600:skipped+=1;continue
    rows.append({'relative':str(p.relative_to(source)),'fingerprint':identity(p),'size':stat.st_size,'mtime':stat.st_mtime_ns,'history':legacy.get(str(p)) or legacy.get(str(p.resolve()))})
   except OSError:skipped+=1
 data.mkdir(parents=True,exist_ok=True,mode=0o700)
 snapshot={'version':VERSION,'preparedAt':time.time(),'source':str(source),'items':rows,'skipped':skipped,'mode':'prepare_only'}
 p=data/('review-'+secrets.token_hex(8)+'.tmp');p.write_text(json.dumps(snapshot,ensure_ascii=False));p.replace(data/'review-candidates.json');publish(data)
 return snapshot
