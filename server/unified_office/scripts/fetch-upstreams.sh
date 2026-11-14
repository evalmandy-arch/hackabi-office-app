#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROFILE="${1:-core}"
case "$PROFILE" in core|office|signing|desktop|ai|canvas|reference|all) ;; *) echo "Usage: $0 {core|office|signing|desktop|ai|canvas|reference|all}" >&2; exit 2 ;; esac
python3 - "$ROOT" "$PROFILE" <<'PYCODE'
import json, subprocess, sys
from pathlib import Path
root = Path(sys.argv[1])
profile = sys.argv[2]
manifest = json.loads((root / 'upstreams/sources.json').read_text())
lock_path = root / 'upstreams/upstreams.lock.json'
lock = {'schema_version': 1, 'sources': {}}
if lock_path.exists():
    try: lock['sources'] = json.loads(lock_path.read_text()).get('sources', {})
    except Exception: pass
for item in manifest['sources']:
    if profile != 'all' and item['profile'] not in (profile, 'core'):
        continue
    dest = root / item['path']
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        print(f"Cloning {item['name']} from {item['url']}")
        subprocess.run(['git', 'clone', '--filter=blob:none', item['url'], str(dest)], check=True)
    else:
        print(f"Fetching {item['name']}")
        subprocess.run(['git', '-C', str(dest), 'fetch', '--prune', 'origin'], check=True)
    # Resolve the remote's advertised default branch, then pin its exact commit.
    symref = subprocess.check_output(['git', 'ls-remote', '--symref', item['url'], 'HEAD'], text=True)
    branch = next((line.split()[1].removeprefix('refs/heads/') for line in symref.splitlines() if line.startswith('ref: ') and line.endswith(' HEAD')), None)
    if not branch:
        raise RuntimeError(f"Could not determine default branch for {item['name']}; inspect repository manually")
    subprocess.run(['git', '-C', str(dest), 'fetch', 'origin', branch], check=True)
    sha = subprocess.check_output(['git', '-C', str(dest), 'rev-parse', 'FETCH_HEAD'], text=True).strip()
    subprocess.run(['git', '-C', str(dest), 'checkout', '--detach', sha], check=True)
    lock['sources'][item['name']] = {
        'url': item['url'], 'path': item['path'], 'default_branch': branch,
        'commit': sha, 'license_claim': item['license'], 'role': item['role']
    }
    print(f"  pinned {item['name']} -> {sha}")
lock['sources'] = dict(sorted(lock['sources'].items()))
lock_path.write_text(json.dumps(lock, indent=2) + '\n')
print(f"\nUpdated {lock_path}. Review licenses and commit this lock before agent implementation.")
PYCODE
