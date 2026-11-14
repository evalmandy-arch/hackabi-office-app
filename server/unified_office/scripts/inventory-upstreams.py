#!/usr/bin/env python3
# Inventory checked-out upstream repositories to help agents locate reusable code.
import csv, json, os
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((ROOT / 'upstreams/sources.json').read_text())
SKIP = {'.git', 'node_modules', 'target', 'dist', 'build', '.next', '.turbo', 'vendor', '__pycache__'}
MANIFEST_NAMES = {'package.json','Cargo.toml','pyproject.toml','setup.py','go.mod','composer.json'}
LICENSE_NAMES = {'LICENSE','LICENSE.md','LICENSE.txt','COPYING','NOTICE','NOTICE.md'}
KEYWORDS = ('docx','ooxml','xlsx','pptx','pades','signature','timestamp','pdfium','yjs','hocuspocus','mcp','ollama','agent','formula','pivot','collaboration','tauri','capacitor')
rows, report = [], {'schema_version':1,'repositories':[]}
for source in MANIFEST['sources']:
    repo = ROOT / source['path']
    item = {**source, 'present': repo.exists(), 'manifests': [], 'licenses': [], 'source_file_count': 0, 'keyword_hits': {}}
    if repo.exists():
        for current, dirs, names in os.walk(repo):
            dirs[:] = [d for d in dirs if d not in SKIP]
            base = Path(current)
            for name in names:
                path = base / name
                rel = path.relative_to(repo).as_posix()
                if name in MANIFEST_NAMES: item['manifests'].append(rel)
                if name in LICENSE_NAMES: item['licenses'].append(rel)
                if path.suffix.lower() in {'.ts','.tsx','.js','.jsx','.vue','.rs','.py','.go','.md'} and path.stat().st_size < 1_000_000:
                    item['source_file_count'] += 1
                    try: text = path.read_text(errors='ignore').lower()
                    except OSError: continue
                    for word in KEYWORDS:
                        if word in text: item['keyword_hits'][word] = item['keyword_hits'].get(word, 0) + 1
        item['manifests'].sort(); item['licenses'].sort()
    report['repositories'].append(item)
    rows.append({'name':source['name'],'present':item['present'],'path':source['path'],'source_files':item['source_file_count'],'manifests':';'.join(item['manifests']),'licenses':';'.join(item['licenses']),'keywords':';'.join(f"{k}:{v}" for k,v in sorted(item['keyword_hits'].items()))})
(ROOT / 'upstreams/source-inventory.json').write_text(json.dumps(report, indent=2) + '\n')
with (ROOT / 'upstreams/source-inventory.csv').open('w', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ['name','present','path','source_files','manifests','licenses','keywords'])
    writer.writeheader(); writer.writerows(rows)
print(f"Wrote inventory for {sum(1 for r in report['repositories'] if r['present'])} of {len(report['repositories'])} configured sources.")
print('Keyword hits are discovery hints, not proof a feature is complete.')
