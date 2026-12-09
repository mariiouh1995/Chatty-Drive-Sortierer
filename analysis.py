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
 pattern=r'(?<!\d)(?:(20\d{2})[-_.](\d{1,2})[-_.](\d{1,2})|(\d{1,2})[./-](\d{1,2})[./-](20\d{2}))(?!\d)'
 for m in re.finditer(pattern,text):
  a,b,c,d,e,f=m.groups()
  try:
   value=datetime.date(int(a or f),int(b or e),int(c or d)).isoformat()
   if value not in found:found.append(value)
  except ValueError:pass
 return found

TYPE_PATTERNS={
 'Rechnung':r'rechnung|honorarnote|invoice',
 'Angebot':r'angebot|kostenvoranschlag|quotation',
 'Vertrag':r'(?:dienstleistungs|buchungs|arbeits|miet|kauf)?vertrag|vereinbarung',
 'Protokoll':r'protokoll', 'Einladung':r'einladung', 'Quittung':r'quittung|zahlungsbeleg',
 'Zeugnis':r'(?:arbeits|abschluss|schul)?zeugnis|notenbeleg',
 'Bescheid':r'(?:steuer|bewilligungs|ablehnungs)?bescheid',
 'Anschreiben':r'anschreiben|bewerbung', 'AGB':r'agb|allgemeine gesch[aä]ftsbedingungen'}

def document_type(name,text):
 lines=[line.strip() for line in text.splitlines() if line.strip()][:12]
 scores={kind:0 for kind in TYPE_PATTERNS};evidence={kind:[] for kind in scores}
 for i,line in enumerate(lines):
  if re.fullmatch(r'(?:[A-ZÄÖÜ]\s+){3,}[A-ZÄÖÜ]',line):line=re.sub(r'\s+','',line)
  for kind,pattern in TYPE_PATTERNS.items():
   if re.match(r'^(?:\d+[.)]\s*)?(?:'+pattern+r')\b',line,re.I):
    scores[kind]+=12 if i<3 else 7;evidence[kind].append('Dokumentüberschrift: '+line[:90])
 for kind,pattern in TYPE_PATTERNS.items():
  if re.search(r'\b(?:'+pattern+r')\b',Path(name).stem.replace('_',' '),re.I):scores[kind]+=4;evidence[kind].append('Bezeichnung im Dateinamen')
 labels={'Rechnung':[r'rechnungs(?:nummer|datum)\s*:',r'invoice\s*(?:no|date)\s*:'],
         'Angebot':[r'angebots(?:nummer|datum)\s*:'], 'Vertrag':[r'vertrags(?:nummer|parteien)\s*:']}
 for kind,patterns in labels.items():
  hits=sum(len(re.findall(pattern,text,re.I)) for pattern in patterns)
  if hits:scores[kind]+=min(hits,3)*3;evidence[kind].append('Typische beschriftete Belegmerkmale')
 ranked=sorted(scores,key=scores.get,reverse=True);best=ranked[0]
 if scores[best]<6 or scores[best]-scores[ranked[1]]<3:return 'Datei','unsicher',['Dokumenttyp nicht eindeutig belegt']
 return best,('hoch' if scores[best]>=12 else 'mittel'),evidence[best]

def describe(name,text,naming='preserve'):
 filename_dates=dates(name);content_dates=dates(text);labelled=[]
 for line in text.splitlines():
  if re.search(r'(?i)\b(rechnungsdatum|belegdatum|ausstellungsdatum|veranstaltungsdatum|angebotsdatum|termin|datum)\s*:',line):labelled+=dates(line)
 labelled=list(dict.fromkeys(labelled))
 conflict=bool(filename_dates and content_dates and not set(filename_dates)&set(content_dates))
 if len(labelled)==1:chosen=labelled[0];date_source='Beschriftetes Inhaltsdatum'
 elif len(filename_dates)==1 and not conflict:chosen=filename_dates[0];date_source='Dateiname'
 elif not filename_dates and len(content_dates)==1:chosen=content_dates[0];date_source='Einziges Datum im Text'
 else:chosen=None;date_source='Kein eindeutiges Datum'
 kind,confidence,type_evidence=document_type(name,text)
 lines=[re.sub(r'[^\w ÄÖÜäöüß&-]',' ',line).strip() for line in text.splitlines()]
 title=next((line for line in lines if 8<=len(line)<=90 and not re.search(r'(?i)^(datum|seite|iban|tel|www|http)',line)),None)
 generic=bool(re.match(r'(?i)^(?:adobe[ _-]*)?(scan|img|dsc|document|dokument|download|untitled|unbenannt|file)[ _\d()-]*$',Path(name).stem))
 warnings=[]
 if not text.strip():warnings.append('Inhalt nicht erschlossen')
 if confidence=='unsicher':warnings.append('Dokumenttyp bitte prüfen')
 if not chosen:warnings.append('Inhaltsdatum fehlt oder ist mehrdeutig')
 if conflict:warnings.append('Datum im Namen weicht vom Inhalt ab – bitte prüfen')
 if generic and not title:warnings.append('Thema nicht erkennbar')
 # Preserve useful existing names by default. No identifiers are copied from body text.
 if naming=='preserve' and not generic:proposed=name
 else:
  topic=(title if generic and title else Path(name).stem)
  topic=re.sub(r'(?<!\d)20\d{2}[-_.]\d{1,2}[-_.]\d{1,2}(?!\d)|(?<!\d)\d{1,2}[./-]\d{1,2}[./-]20\d{2}(?!\d)',' ',topic)
  topic=re.sub(r'[_\s]+',' ',topic).strip(' -')[:90] or 'Unbenannt'
  if kind!='Datei' and kind.lower() not in topic.lower():topic=kind+' – '+topic
  proposed=(chosen+' – ' if chosen else '')+topic+Path(name).suffix.lower()
 return {'proposedName':proposed,'date':chosen,'dateEvidence':date_source,'summary':(title or 'Kein lesbarer Titel')[:120],'warnings':warnings,'kind':kind,'typeConfidence':confidence,'typeEvidence':type_evidence,'nameEvidence':'Verständlichen Originalnamen erhalten' if proposed==name else 'Vorschlag aus belegtem Datum und Titel'}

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
