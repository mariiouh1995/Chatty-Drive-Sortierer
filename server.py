#!/usr/bin/env python3
import hashlib, json, os, re, secrets, shutil, sqlite3, threading, unicodedata, webbrowser, sys, argparse
from pathlib import Path
if '--extract-content' in sys.argv:
    from analyze_content import main
    main(sys.argv[2],sys.argv[3])
    sys.exit(0)
from analysis import extract, describe, duplicates
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

ROOT = Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))
DATA = Path(os.environ.get('ABLAGE_DATA_DIR',str(Path.home() / 'Library/Application Support/Ablage')))
DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
STAGE = DATA / 'staging'
STAGE.mkdir(exist_ok=True, mode=0o700)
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
LOCK = threading.Lock()

def config():
    return json.loads(CONFIG.read_text()) if CONFIG.exists() else {'fallback':'','rules':[]}

def folders():
    return sorted(p.name for p in DRIVE.iterdir() if p.is_dir() and not p.is_symlink() and not p.name.startswith('.')) if DRIVE.is_dir() else []

def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def norm(s):
    return re.sub(r'[^a-z0-9]+',' ',unicodedata.normalize('NFKD',s).encode('ascii','ignore').decode().lower()).strip()

def destination(name):
    c=config(); available=folders(); matches=set()
    for r in c['rules']:
        if r['folder'] in available and r['keyword'].strip() and norm(r['keyword']) in norm(name): matches.add(r['folder'])
    if len(matches)==1:return next(iter(matches)), 'Passende Regel'
    return c['fallback'], 'Mehrere Regeln passen' if matches else 'Keine eindeutige Regel'

def db():
    c=sqlite3.connect(str(DATA/'history.sqlite')); c.execute('CREATE TABLE IF NOT EXISTS events (time TEXT DEFAULT CURRENT_TIMESTAMP, name TEXT, folder TEXT, sha TEXT, status TEXT)'); return c

def state():
    with db() as c: history=[dict(zip(['time','name','folder','status'],r)) for r in c.execute('SELECT time,name,folder,status FROM events ORDER BY rowid DESC LIMIT 30')]
    return {'drive':DRIVE.is_dir(),'downloads':DOWNLOADS.is_dir(),'drivePath':str(DRIVE),'downloadsPath':str(DOWNLOADS),'folders':folders(),'config':config(),'history':history}

def safe_name(n):
    if not n or n in ('.','..') or '/' in n or '\\' in n or '\x00' in n or len(n)>240: raise ValueError('Ungültiger Datei- oder Ordnername')
    return n

def get_items():
    items=[]
    if DOWNLOADS.is_dir():
        for p in sorted(DOWNLOADS.iterdir(),key=lambda p:p.name.lower()):
            if p.is_file() and not p.is_symlink() and not p.name.startswith('.'):
                folder,reason=destination(p.name)
                items.append({'id':p.name,'name':p.name,'size':p.stat().st_size,'folder':folder,'reason':reason,'source':'downloads'})
    return items

def resolve_item(item):
    if item['source']=='downloads':
        name=safe_name(item['id']); source=DOWNLOADS/name
    elif item['source']=='upload':
        ident=item['id']
        if not re.fullmatch('[a-f0-9]{32}',ident): raise ValueError('Ungültige Upload-ID')
        source=STAGE/ident; name=safe_name(json.loads((STAGE/(ident+'.json')).read_text())['name'])
    else: raise ValueError('Ungültige Quelle')
    if source.is_symlink() or not source.is_file(): raise ValueError('Quelldatei nicht verfügbar')
    return source,name

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def send(self,value,status=200):
        b=json.dumps(value,ensure_ascii=False).encode(); self.send_response(status); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        path=urlparse(self.path).path
        if path=='/':
            b=(ROOT/'web/index.html').read_text().replace('__TOKEN__',TOKEN).encode(); self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)
        elif path=='/api/state': self.send(state())
        elif path=='/api/downloads': self.send(get_items())
        else: self.send({'error':'Nicht gefunden'},404)
    def do_POST(self):
        if self.headers.get('X-App-Token')!=TOKEN: return self.send({'error':'Zugriff verweigert'},403)
        try:
            length=int(self.headers.get('Content-Length','0'))
            if length<0 or length>20*1024**3: raise ValueError('Datei ist zu groß (maximal 20 GB)')
            path=urlparse(self.path).path
            if path=='/api/upload':
                name=safe_name(parse_qs(urlparse(self.path).query)['name'][0]); ident=secrets.token_hex(16); p=STAGE/ident
                try:
                    with p.open('xb') as f:
                        remaining=length
                        while remaining:
                            chunk=self.rfile.read(min(1024*1024,remaining))
                            if not chunk: raise ValueError('Upload abgebrochen')
                            f.write(chunk); remaining-=len(chunk)
                    (STAGE/(ident+'.json')).write_text(json.dumps({'name':name}))
                except Exception:
                    p.unlink(missing_ok=True); raise
                folder,reason=destination(name)
                return self.send({'id':ident,'name':name,'size':length,'source':'upload','folder':folder,'reason':reason})
            if length>1024*1024: raise ValueError('Anfrage zu groß')
            body=json.loads(self.rfile.read(length))
            if path=='/api/config':
                if body['fallback'] not in folders(): raise ValueError('Bitte einen bestehenden Sammelordner auswählen')
                for r in body['rules']:
                    if not r['keyword'].strip() or r['folder'] not in folders(): raise ValueError('Regel benötigt Stichwort und vorhandenen Zielordner')
                temp=CONFIG.with_suffix('.tmp'); temp.write_text(json.dumps(body,ensure_ascii=False)); temp.replace(CONFIG); return self.send({'ok':True})
            if path=='/api/analyze':
                source,name=resolve_item(body)
                content=extract(source,name)
                report=describe(name,content['text'])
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
                            folder=safe_name(item['folder'])
                            if not DRIVE.is_dir(): raise ValueError('Google Drive nicht verbunden')
                            if folder not in folders(): raise ValueError('Unbekannter Zielordner')
                            target_dir=DRIVE/folder
                            if target_dir.is_symlink() or target_dir.resolve().parent!=DRIVE.resolve(): raise ValueError('Unsicherer Zielordner')
                            duplicate=duplicates(source,DRIVE)
                            if duplicate['matches']:
                                status='Bereits vorhanden: '+duplicate['matches'][0]
                                with db() as c: c.execute('INSERT INTO events(name,folder,sha,status) VALUES(?,?,?,?)',(name,folder,'',status))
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
    server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    url='http://127.0.0.1:'+str(server.server_port)
    print(json.dumps({'url':url}),flush=True)
    if not args.no_browser: webbrowser.open(url)
    server.serve_forever()
