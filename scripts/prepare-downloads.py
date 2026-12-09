#!/usr/bin/env python3
"""Prepare local review metadata. Never uploads, renames, moves or deletes files."""
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from policy import prepare
if __name__=='__main__':
 data=Path.home()/'Library/Application Support/Ablage'
 source=Path.home()/'Library/Mobile Documents/com~apple~CloudDocs/Downloads'
 result=prepare(data,source)
 print(json.dumps({'prepared':len(result['items']),'skipped':result['skipped'],'mode':result['mode']}))
