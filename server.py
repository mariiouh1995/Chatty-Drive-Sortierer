#!/usr/bin/env python3
import hashlib, hmac, json, os, re, secrets, shutil, sqlite3, threading, unicodedata, webbrowser, sys, argparse, time
from pathlib import Path
if '--prepare-downloads' in sys.argv:
    from policy import prepare
    os.umask(0o077)
    result=prepare(Path(os.environ.get('ABLAGE_DATA_DIR',str(Path.home()/'Library/Application Support/Ablage'))),Path(os.environ.get('ABLAGE_DOWNLOADS_PATH',str(Path.home()/'Library/Mobile Documents/com~apple~CloudDocs/Downloads'))))
    print(json.dumps({'prepared':len(result['items']),'skipped':result['skipped'],'mode':result['mode']}))
    sys.exit(0)
if '--extract-content' in sys.argv:
    from analyze_content import main
    main(sys.argv[2],sys.argv[3])
    sys.exit(0)
if len(sys.argv)>1 and sys.argv[1] in ('--check-duplicates','--check-storage','--check-folders'):
    from checks import child
    child(sys.argv[1][8:],sys.argv[2:])
    sys.exit(0)
from contextlib import contextmanager
from policy import read as read_policy, publish as publish_policy, identity
from analysis import extract, describe
from checks import isolated_duplicates as duplicates, isolated_sitemap as sitemap, isolated_folders
from storage import locations, add_location
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

os.umask(0o077)
ROOT = Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))
DATA = Path(os.environ.get('ABLAGE_DATA_DIR',str(Path.home() / 'Library/Application Support/Ablage')))
DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
STAGE = DATA / 'staging'
STAGE.mkdir(exist_ok=True, mode=0o700)
if DATA.is_symlink() or STAGE.is_symlink(): raise RuntimeError('Unsicherer App-Datenordner')
DATA.chmod(0o700);STAGE.chmod(0o700)
def detect_drive():
    base=Path.home() / 'Library/CloudStorage'
    candidates=[]
    if base.is_dir():
        for account in sorted(base.glob('GoogleDrive-*')):
            for label in ('Meine Ablage','My Drive'):
                if (account/label).is_dir(): candidates.append(account/label)
    return candidates[0] if candidates else base/'Google Drive nicht verbunden'

DRIVE = Path(os.environ.get('ABLAGE_DRIVE_PATH',str(detect_drive())))
DOWNLOADS = Path(os.environ.get('ABLAGE_DOWNLOADS_PATH',str(Path.home() / 'Library/Mobile Documents/com~apple~CloudDocs/Downloads')))
CONFIG = DATA / 'config.json'
TOKEN = secrets.token_urlsafe(32)
NONCE = secrets.token_urlsafe(24)
LOCK = threading.Lock()
UPLOAD_SLOTS = threading.BoundedSemaphore(20)
UPLOAD_GUARD = threading.Lock()
RESERVED_BYTES = 0

def config():return read_policy(DATA)

FOLDER_CACHE={'root':None,'time':0,'items':[],'complete':False,'readable':False}
FOLDER_LOCK=threading.Lock()
def folders():
    with FOLDER_LOCK:
        if FOLDER_CACHE['root']!=str(DRIVE) or time.monotonic()-FOLDER_CACHE['time']>20:
            index=isolated_folders(DRIVE)
            FOLDER_CACHE.update(root=str(DRIVE),time=time.monotonic(),items=index['items'],complete=index['complete'],readable=index.get('readable',bool(index['items'])))
        return FOLDER_CACHE['items'][:]

def target_folder(value):
    if not isinstance(value,str) or not value or value.startswith('/') or '\\' in value:raise ValueError('Ungültiger Zielordner')
    current=DRIVE
    for part in value.split('/'):
        safe_name(part);current=current/part
        if current.is_symlink():raise ValueError('Verknüpfungen sind als Ziel nicht erlaubt')
    if value not in folders() or not current.is_dir():raise ValueError('Zielordner nicht lokal verfügbar; Google-Drive-Synchronisation prüfen')
    return current

def confirmation(item):
    source,name=resolve_item(item);target_folder(item['folder']);name=safe_name(item.get('proposedName') or name);stat=source.stat()
    payload=json.dumps([str(source),stat.st_size,stat.st_mtime_ns,item['folder'],name,config()],ensure_ascii=False).encode()
    return hmac.new(TOKEN.encode(),payload,hashlib.sha256).hexdigest()

def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def norm(s):
    return re.sub(r'[^a-z0-9]+',' ',unicodedata.normalize('NFKD',s).encode('ascii','ignore').decode().lower()).strip()

def destination(name):
    c=config();available=folders();matches=set();text=' '+norm(name)+' '
    for r in c['rules']:
        keyword=norm(r['keyword'])
        if r['folder'] in available and keyword and ' '+keyword+' ' in text:matches.add(r['folder'])
    if not matches:
        ignored={'und','der','die','das','fur','von','mit','privat','geschaftlich','dokumente','dokument','dateien','archiv','projekte','projekt','medien','videos','videomaterial','footage','raw','photos','fotos','eingang','manuell','zuordnen'}
        for folder in available:
            label=norm(Path(folder).name);tokens=[t for t in label.split() if len(t)>=4 and not t.isdigit() and t not in ignored]
            if folder==c['fallback'] or not tokens:continue
            if (' '+label+' ' in text) or (len(tokens)>=2 and all(' '+t+' ' in text for t in tokens)):matches.add(folder)
    # Prefer the deepest matching existing folder on one branch; different branches remain ambiguous.
    leaves={m for m in matches if not any(other.startswith(m+'/') for other in matches)}
    if len(leaves)==1:return next(iter(leaves)), 'Eindeutiger Inhalts-/Namensbezug · Ziel bitte bestätigen'
    return c['fallback'], ('Mehrere Ziele passen' if leaves else 'Inhalt nicht eindeutig zuordenbar')+' · Sammelordner vorgeschlagen'

@contextmanager
def db():
    c=sqlite3.connect(str(DATA/'history.sqlite'))
    try:
        c.execute('CREATE TABLE IF NOT EXISTS events (time TEXT DEFAULT CURRENT_TIMESTAMP, name TEXT, folder TEXT, sha TEXT, status TEXT)')
        c.execute('CREATE TABLE IF NOT EXISTS processed (fingerprint TEXT PRIMARY KEY)')
        with c:yield c
    finally:c.close()

def candidate_snapshot():
    p=DATA/'review-candidates.json'
    try:
        snapshot=json.loads(p.read_text())
        if Path(snapshot['source']).resolve()!=DOWNLOADS.resolve():return {'items':[]}
        return snapshot
    except (OSError,ValueError,KeyError):return {'items':[]}

def candidates():
    result=[]
    with db() as c:processed={r[0] for r in c.execute('SELECT fingerprint FROM processed')}
    for row in candidate_snapshot()['items']:
        try:
            source=download_path(row['relative'])
            if row['fingerprint'] in processed or identity(source)!=row['fingerprint']:continue
            folder,reason=destination(source.name)
            result.append({'id':row['relative'],'source':'automation','name':source.name,'size':row['size'],'folder':folder,'reason':reason,'selected':False,'status':'Historische Übernahme – Cloud-Prüfung erforderlich' if row.get('history') else 'Vorbereitet · Freigabe erforderlich','history':row.get('history'),'policyHold':bool(row.get('history'))})
        except (OSError,ValueError,KeyError):continue
    return result

def state():
    with db() as c:
        history=[dict(zip(['time','name','folder','status'],r)) for r in c.execute('SELECT time,name,folder,status FROM events ORDER BY rowid DESC LIMIT 30')]
        processed={r[0] for r in c.execute('SELECT fingerprint FROM processed')}
    available=folders();settings=publish_policy(DATA);fallback_ready=settings['fallback'] in available
    connection={'local':'readable' if FOLDER_CACHE['readable'] else 'unavailable','structure':'incomplete' if not FOLDER_CACHE['complete'] else 'fallback_missing' if not fallback_ready else 'local_ready','cloud':'unverified','fallbackReady':fallback_ready,'checkedAt':time.time()}
    return {'drive':FOLDER_CACHE['readable'],'downloads':DOWNLOADS.is_dir(),'drivePath':str(DRIVE),'downloadsPath':str(DOWNLOADS),'folders':available,'config':settings,'history':history,'connection':connection,'folderIndexComplete':FOLDER_CACHE['complete'],'preparedCount':sum(r.get('fingerprint') not in processed for r in candidate_snapshot()['items'])}

def download_path(value):
    if not isinstance(value,str) or value.startswith('/') or '\\' in value:raise ValueError('Ungültiger Download-Pfad')
    current=DOWNLOADS
    for part in value.split('/'):
        safe_name(part);current=current/part
        if current.is_symlink():raise ValueError('Verknüpfungen werden nicht geöffnet')
    if not current.is_file():raise ValueError('Quelldatei nicht verfügbar')
    return current

def safe_name(n):
    if not isinstance(n,str) or not n or n.startswith('.') or '/' in n or '\\' in n or any(ord(c)<32 for c in n) or len(n.encode('utf-8'))>240: raise ValueError('Ungültiger Datei- oder Ordnername')
    return n

def get_items():
    items=[]
    if DOWNLOADS.is_dir():
        for p in sorted(DOWNLOADS.iterdir(),key=lambda p:p.name.lower()):
            if p.is_file() and not p.is_symlink() and not p.name.startswith('.'):
                folder,reason=destination(p.name)
                items.append({'id':p.name,'name':p.name,'size':p.stat().st_size,'folder':folder,'reason':reason,'source':'downloads'})
    return items

def get_staged_items():
    result=[]
    for meta in STAGE.glob('*.json'):
        ident=meta.stem
        if not re.fullmatch('[a-f0-9]{32}',ident) or meta.is_symlink(): continue
        source=STAGE/ident
        try:
            if source.is_symlink() or not source.is_file(): continue
            name=safe_name(json.loads(meta.read_text())['name']);folder,reason=destination(name)
            result.append({'id':ident,'name':name,'size':source.stat().st_size,'folder':folder,'reason':reason,'source':'upload','selected':False,'status':'Wiederhergestellt · zum Prüfen auswählen'})
        except (OSError,ValueError,KeyError):continue
    return result

def resolve_item(item):
    if item['source']=='downloads':
        name=safe_name(item['id']); source=DOWNLOADS/name
    elif item['source']=='automation':
        source=download_path(item['id']);name=source.name
        # Use one snapshot and verify that the prepared file is still current.
        row=next((r for r in candidate_snapshot()['items'] if r['relative']==item['id']),None)
        if row is None:raise ValueError('Download wurde nicht zur Prüfung vorbereitet')
        if row.get('history'):raise ValueError('Historischer Migrationsnachweis: vor erneuter Übernahme Cloud-Erreichbarkeit prüfen')
        if identity(source)!=row['fingerprint']:raise ValueError('Quelldatei seit der Vorbereitung verändert; bitte erneut vorbereiten und prüfen')
    elif item['source']=='upload':
        ident=item['id']
        if not re.fullmatch('[a-f0-9]{32}',ident): raise ValueError('Ungültige Upload-ID')
        source=STAGE/ident; name=safe_name(json.loads((STAGE/(ident+'.json')).read_text())['name'])
    else: raise ValueError('Ungültige Quelle')
    if source.is_symlink() or not source.is_file(): raise ValueError('Quelldatei nicht verfügbar')
    return source,name

class UploadServer(ThreadingHTTPServer):
    request_queue_size=128

class Handler(BaseHTTPRequestHandler):
    server_version='Ablage'
    sys_version=''
    def setup(self):
        super().setup();self.connection.settimeout(30)
    def log_message(self,*a): pass
    def end_headers(self):
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self' 'nonce-"+NONCE+"'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'")
        super().end_headers()
    def trusted(self,auth=False):
        allowed={'127.0.0.1:'+str(self.server.server_port),'localhost:'+str(self.server.server_port)}
        hosts=self.headers.get_all('Host') or []
        if len(hosts)!=1 or hosts[0] not in allowed:
            self.send({'error':'Unzulässiger Host'},403);return False
        origin=self.headers.get('Origin')
        if origin and origin not in {'http://'+h for h in allowed}:
            self.send({'error':'Fremde Herkunft blockiert'},403);return False
        if auth and (self.headers.get('Sec-Fetch-Site')=='cross-site' or not secrets.compare_digest(self.headers.get('X-App-Token','').encode('utf-8'),TOKEN.encode('ascii'))):
            self.send({'error':'Zugriff verweigert'},403);return False
        return True
    def send(self,value,status=200):
        b=json.dumps(value,ensure_ascii=False).encode(); self.send_response(status); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        path=urlparse(self.path).path
        if not self.trusted(auth=path.startswith('/api/')): return
        if path=='/':
            b=(ROOT/'web/index.html').read_text().replace('__TOKEN__',TOKEN).replace('__NONCE__',NONCE).encode(); self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)
        elif path=='/upload-queue.js':
            b=(ROOT/'web/upload-queue.js').read_bytes(); self.send_response(200); self.send_header('Content-Type','text/javascript; charset=utf-8'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)
        elif path=='/api/candidates': self.send(candidates())
        elif path=='/api/staged': self.send(get_staged_items())
        elif path=='/api/storage': self.send(locations(DATA,DRIVE,DOWNLOADS))
        elif path=='/api/state': self.send(state())
        elif path=='/api/downloads': self.send(get_items())
        else: self.send({'error':'Nicht gefunden'},404)
    def receive_upload(self,length,name):
        global RESERVED_BYTES
        if not UPLOAD_SLOTS.acquire(timeout=2): raise ValueError('20 Übertragungen aktiv – bitte erneut versuchen')
        reserved=False;ident=secrets.token_hex(16);p=STAGE/ident;meta=STAGE/(ident+'.json')
        try:
            with UPLOAD_GUARD:
                if length>shutil.disk_usage(STAGE).free-RESERVED_BYTES-100*1024**2: raise ValueError('Nicht genügend freier Speicher für den Upload')
                RESERVED_BYTES+=length;reserved=True
            with p.open('xb') as f:
                remaining=length
                while remaining:
                    chunk=self.rfile.read(min(1024*1024,remaining))
                    if not chunk: raise ValueError('Upload abgebrochen')
                    f.write(chunk);remaining-=len(chunk)
            meta.write_text(json.dumps({'name':name}))
            folder,reason=destination(name)
            return {'id':ident,'name':name,'size':length,'source':'upload','folder':folder,'reason':reason}
        except Exception:
            p.unlink(missing_ok=True);meta.unlink(missing_ok=True);raise
        finally:
            if reserved:
                with UPLOAD_GUARD: RESERVED_BYTES-=length
            UPLOAD_SLOTS.release()
    def do_POST(self):
        if not self.trusted(auth=True): return
        if self.headers.get('Transfer-Encoding') or len(self.headers.get_all('Content-Length') or [])!=1: return self.send({'error':'Ungültige Übertragung'},400)
        try:
            length=int(self.headers.get('Content-Length','0'))
            if length<0 or length>20*1024**3: raise ValueError('Datei ist zu groß (maximal 20 GB)')
            path=urlparse(self.path).path
            if path=='/api/upload':
                name=safe_name(parse_qs(urlparse(self.path).query)['name'][0])
                return self.send(self.receive_upload(length,name))
            if length>1024*1024: raise ValueError('Anfrage zu groß')
            body=json.loads(self.rfile.read(length))
            if path=='/api/locations':
                return self.send({'path':add_location(DATA,body['path'])})
            if path=='/api/storage/tree':
                known={r['path'] for r in locations(DATA,DRIVE,DOWNLOADS)}
                if body.get('path') not in known: raise ValueError('Speicherort zuerst hinzufügen')
                return self.send(sitemap(body['path']))
            if path=='/api/confirm':
                return self.send({'confirmation':confirmation(body)})
            if path=='/api/confirm-batch':
                results=[]
                for item in body.get('items',[]):
                    try:results.append({'id':item['id'],'source':item['source'],'confirmation':confirmation(item),'ok':True})
                    except Exception as error:results.append({'id':item.get('id'),'source':item.get('source'),'ok':False,'error':str(error)})
                return self.send(results)
            if path=='/api/config':
                if body.get('naming','preserve') not in ('preserve','standardize'):raise ValueError('Unbekannte Namensregel')
                if body['fallback'] not in folders() and body['fallback']!=config()['fallback']: raise ValueError('Bitte einen bestehenden Sammelordner auswählen')
                for r in body['rules']:
                    if not r['keyword'].strip() or r['folder'] not in folders(): raise ValueError('Regel benötigt Stichwort und vorhandenen Zielordner')
                temp=DATA/('config-'+secrets.token_hex(8)+'.tmp'); temp.write_text(json.dumps({'fallback':body['fallback'],'rules':body['rules'],'naming':body.get('naming','preserve')},ensure_ascii=False)); temp.replace(CONFIG); publish_policy(DATA); return self.send({'ok':True})
            if path=='/api/analyze':
                source,name=resolve_item(body)
                content=extract(source,name)
                report=describe(name,content['text'],config()['naming'])
                folder,reason=destination(name+' '+content['text'])
                report.update({'folder':folder,'reason':reason,'method':content['method'],'duplicates':duplicates(source,DRIVE)})
                return self.send(report)
            if path=='/api/commit':
                with LOCK:
                    results=[]
                    for item in body['items']:
                        try:
                            source,original_name=resolve_item(item)
                            name=safe_name(item.get('proposedName') or original_name)
                            folder=item['folder']
                            if not secrets.compare_digest(str(item.get('confirmation','')),confirmation(item)):raise ValueError('Zielordner zuerst ausdrücklich bestätigen')
                            if not DRIVE.is_dir(): raise ValueError('Google Drive nicht verbunden')
                            target_dir=target_folder(folder)
                            duplicate=duplicates(source,DRIVE)
                            if duplicate['matches']:
                                status='Bereits vorhanden: '+duplicate['matches'][0]
                                with db() as c: c.execute('INSERT INTO events(name,folder,sha,status) VALUES(?,?,?,?)',(name,folder,'',status))
                                if item['source']=='automation':
                                    with db() as c:c.execute('INSERT OR IGNORE INTO processed VALUES(?)',(identity(source),))
                                if item['source']=='upload':
                                    source.unlink(); (STAGE/(item['id']+'.json')).unlink()
                                results.append({'id':item['id'],'ok':True,'status':status})
                                continue
                            sha=digest(source); target=target_dir/name
                            if target.exists():
                                if target.is_file() and not target.is_symlink() and digest(target)==sha:
                                    status='Bereits vorhanden'
                                else: raise ValueError('Gleicher Dateiname mit anderem Inhalt – bitte umbenennen')
                            else:
                                temp=target_dir/('.organizer-'+secrets.token_hex(12))
                                try:
                                    shutil.copyfile(source,temp)
                                    if digest(temp)!=sha or digest(source)!=sha: raise ValueError('Prüfsumme stimmt nicht überein')
                                    os.link(temp,target)
                                finally: temp.unlink(missing_ok=True)
                                status='Kopiert & geprüft'+(' · Dublettenprüfung unvollständig' if not duplicate['complete'] else '')
                            with db() as c: c.execute('INSERT INTO events(name,folder,sha,status) VALUES(?,?,?,?)',(name,folder,sha,status))
                            if item['source']=='automation':
                                with db() as c:c.execute('INSERT OR IGNORE INTO processed VALUES(?)',(identity(source),))
                            if item['source']=='upload': source.unlink(); (STAGE/(item['id']+'.json')).unlink()
                            results.append({'id':item['id'],'ok':True,'status':status})
                        except Exception as e: results.append({'id':item.get('id'),'ok':False,'error':str(e)})
                    return self.send(results)
            self.send({'error':'Nicht gefunden'},404)
        except Exception as e: self.send({'error':str(e)},400)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int,default=8765)
    parser.add_argument('--no-browser',action='store_true')
    args=parser.parse_args()
    server=UploadServer(('127.0.0.1',args.port),Handler)
    url='http://127.0.0.1:'+str(server.server_port)
    print(json.dumps({'url':url}),flush=True)
    if not args.no_browser: webbrowser.open(url)
    server.serve_forever()
