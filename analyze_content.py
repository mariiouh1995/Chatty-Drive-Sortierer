"""Bounded extraction worker. Invoked with a two-second timeout."""
import json, sys, zipfile, re
from pathlib import Path
def main(path, extension):
 p=Path(path);suffix=extension.lower();text='';method='Inhalt nicht lesbar'
 if suffix in {'.txt','.md','.csv','.json','.xml','.html','.log','.ics','.eml'}:
  with p.open('rb') as f: text=f.read(160000).decode('utf-8',errors='replace')
  method='Textauszug (max. 160 KB)'
 elif suffix=='.docx':
  with zipfile.ZipFile(p) as z:
   info=z.getinfo('word/document.xml')
   if info.file_size>2000000: raise ValueError('Dokument zu groß für Schnellprüfung')
   text=re.sub('<[^>]+>',' ',z.read(info).decode('utf-8'))
  method='Word-Dokument'
 elif suffix=='.pdf':
  import fitz
  with fitz.open(p) as doc: text='\n'.join(doc[i].get_text()[:25000] for i in range(min(4,len(doc))))
  method='PDF-Text, erste vier Seiten' if text.strip() else 'Scan-PDF: OCR erforderlich'
 print(json.dumps({'text':text[:100000],'method':method}))

if __name__=='__main__':main(sys.argv[1],sys.argv[2])
