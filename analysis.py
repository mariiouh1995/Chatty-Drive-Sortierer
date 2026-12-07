import datetime, hashlib, json, os, re, subprocess, sys, time
from pathlib import Path

ROOT=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))


def extract(path,name):
 python=sys.executable
 try:
  command=([sys.executable,'--extract-content',str(path),Path(name).suffix] if getattr(sys,'frozen',False) else [python,str(ROOT/'analyze_content.py'),str(path),Path(name).suffix])
  r=subprocess.run(command,capture_output=True,text=True,timeout=3)
  if r.returncode==0:return json.loads(r.stdout)
  return {'text':'','method':'Inhalt nicht lesbar – manuell prüfen'}
 except subprocess.TimeoutExpired:return {'text':'','method':'Zeitlimit erreicht – manuell prüfen'}

def dates(text):
 found=[]
 pattern=r'(?<!\d)(?:(20\d{2})[-_.](\d{1,2})[-_.](\d{1,2})|(\d{1,2})[./](\d{1,2})[./](20\d{2}))(?!\d)'
 for m in re.finditer(pattern,text):
  a,b,c,d,e,f=m.groups()
  try:
   value=datetime.date(int(a or f),int(b or e),int(c or d)).isoformat()
   if value not in found:found.append(value)
  except ValueError:pass
 return found

def describe(name,text):
 filename_dates=dates(name);content_dates=dates(text)
 # Prefer explicitly labelled document/event dates; never use filesystem timestamps.
 labelled=[]
 for line in text.splitlines():
  if re.search(r'(?i)\b(rechnungsdatum|belegdatum|veranstaltungsdatum|termin|datum)\s*:',line):labelled+=dates(line)
 chosen=filename_dates[0] if len(filename_dates)==1 else next(iter(set(labelled))) if len(set(labelled))==1 else content_dates[0] if len(content_dates)==1 else None
 kind=next((label for word,label in [('rechnung','Rechnung'),('angebot','Angebot'),('vertrag','Vertrag'),('protokoll','Protokoll'),('einladung','Einladung'),('quittung','Quittung')] if word in text.lower()),None)
 lines=[re.sub(r'[^\w ÄÖÜäöüß&-]',' ',s).strip() for s in text.splitlines()]
 title=next((s for s in lines if 8<=len(s)<=90 and not re.search(r'(?i)^(datum|seite|iban|tel|www|http)',s)),None)
 generic=bool(re.match(r'(?i)^(scan|img|dsc|document|dokument|download|untitled|unbenannt|file)[ _\d()-]*$',Path(name).stem))
 topic=(title if generic and title else Path(name).stem)
 topic=re.sub(r'(?<!\d)20\d{2}[-_.]\d{1,2}[-_.]\d{1,2}(?!\d)|(?<!\d)\d{1,2}[./]\d{1,2}[./]20\d{2}(?!\d)',' ',topic)
 topic=re.sub(r'[_\s]+',' ',topic).strip(' -')[:100] or 'Unbenannt'
 if kind and kind.lower() not in topic.lower():topic=kind+' – '+topic
 proposed=(chosen+' – ' if chosen else '')+topic+Path(name).suffix.lower()
 warnings=[]
 if not text.strip():warnings.append('Inhalt nicht erschlossen')
 if not chosen:warnings.append('Inhaltsdatum fehlt oder ist mehrdeutig')
 if generic and not title:warnings.append('Thema nicht erkennbar')
 if filename_dates and content_dates and not set(filename_dates)&set(content_dates):warnings.append('Datum im Namen weicht vom Inhalt ab')
 return {'proposedName':proposed,'date':chosen,'dateEvidence':'Dateiname' if filename_dates and chosen else 'Beschriftetes Inhaltsdatum' if labelled and chosen else 'Einziges Datum im Text' if chosen else 'Kein belastbares Datum','summary':(title or 'Kein lesbarer Titel')[:120],'warnings':warnings,'kind':kind or 'Datei'}

def quick_hash(path,deadline):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for chunk in iter(lambda:f.read(1024*1024),b''):
   if time.monotonic()>deadline:raise TimeoutError()
   h.update(chunk)
 return h.hexdigest()

HASH_CACHE={}

def cached_hash(path,deadline):
 stat=path.stat();key=(str(path),stat.st_size,stat.st_mtime_ns,stat.st_ctime_ns)
 if key not in HASH_CACHE: HASH_CACHE[key]=quick_hash(path,deadline)
 return HASH_CACHE[key]

def duplicates(source,drive):
 deadline=time.monotonic()+1.5;size=source.stat().st_size;found=[];scanned=0;complete=True
 if size>64*1024**2:return {'matches':[],'complete':False,'label':'Große Datei: vollständige Dublettenprüfung ausstehend'}
 try:
  sha=cached_hash(source,deadline)
  def walk_error(error):
   nonlocal complete
   complete=False
  for root,dirs,files in os.walk(drive,followlinks=False,onerror=walk_error):
   dirs[:]=[d for d in dirs if not d.startswith('.') and not (Path(root)/d).is_symlink()]
   for name in files:
    scanned+=1
    if scanned>5000 or time.monotonic()>deadline:raise TimeoutError()
    p=Path(root)/name
    if name.startswith('.') or p.is_symlink() or p.resolve()==source.resolve():continue
    try:
     if p.stat().st_size==size and cached_hash(p,deadline)==sha:found.append(str(p.relative_to(drive)))
    except (OSError,PermissionError):complete=False
 except (TimeoutError,OSError):complete=False
 return {'matches':found,'complete':complete,'label':('Identische Datei vorhanden' if found else 'Keine Dublette gefunden' if complete else 'Schnellprüfung unvollständig – keine sichere Aussage')}
