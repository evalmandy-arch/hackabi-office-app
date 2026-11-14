#!/usr/bin/env python3
import json, subprocess, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
manifest=json.loads((ROOT/'upstreams/sources.json').read_text())
lock=json.loads((ROOT/'upstreams/upstreams.lock.json').read_text())
missing=[]; mismatches=[]; present=0
for s in manifest['sources']:
    p=ROOT/s['path']; pin=lock['sources'].get(s['name'],{})
    if not (p/'.git').exists():
        missing.append(s['name']); continue
    present+=1
    sha=subprocess.check_output(['git','-C',str(p),'rev-parse','HEAD'],text=True).strip()
    if sha != pin.get('commit'): mismatches.append((s['name'],pin.get('commit'),sha))
print(f'Verified repositories present: {present}/{len(manifest["sources"])}')
if missing: print('Not cloned:', ', '.join(missing))
if mismatches:
    print('PIN MISMATCHES:')
    for name,expected,actual in mismatches: print(f'  {name}: expected {expected}, got {actual}')
    sys.exit(1)
if not present: sys.exit(2)
print('All present repository roots match their exact lock commits.')
