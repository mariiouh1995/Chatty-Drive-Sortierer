import json,os,sys,time
from pathlib import Path

def scan(root):
 root=Path(root);paths=[];readable=False;deadline=time.monotonic()+1.2
 def emit(complete=False):print(json.dumps({'items':sorted(paths),'complete':complete,'readable':readable}),flush=True)
 def visit(p,depth):
  nonlocal readable
  children=[]
  with os.scandir(p) as entries:
   if p==root:readable=True
   for e in entries:
    if len(paths)>=2000 or time.monotonic()>deadline:return False
    if not e.name.startswith('.') and not e.is_symlink() and e.is_dir(follow_symlinks=False):
     child=Path(e.path);paths.append(str(child.relative_to(root)));children.append(child)
  emit()
  if depth:
   for child in children:
    try:
     if not visit(child,depth-1):return False
    except OSError:continue
  return True
 try:complete=visit(root,7)
 except OSError:complete=False
 emit(complete)
if __name__=='__main__':scan(sys.argv[1])
