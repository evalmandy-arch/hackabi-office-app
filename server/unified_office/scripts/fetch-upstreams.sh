#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROFILE="${1:-all}"
case "$PROFILE" in all|core|office|signing|service|desktop|ai|canvas|reference) ;; *) echo "Usage: $0 {all|core|office|signing|service|desktop|ai|canvas|reference}" >&2; exit 2 ;; esac
python3 - "$ROOT" "$PROFILE" <<'PYCODE'
import json, subprocess, sys
from pathlib import Path
root = Path(sys.argv[1]); profile = sys.argv[2]
manifest = json.loads((root / 'upstreams/sources.json').read_text())
lock = json.loads((root / 'upstreams/upstreams.lock.json').read_text())
profiles = {
 'frappe-suite':'core','frappe-ui':'core','umo-editor':'office','univer-oss-reference':'reference',
 'blocksuite':'canvas','affine-reference':'reference','casual-docs':'office','casual-sheets':'office',
 'casual-slides':'office','opendoc':'office','opencalc':'office','openpresent':'office','openseal':'signing','openduet':'service','signudoc':'service',
 'genoffice':'ai','casual-desktop':'desktop','casual-core':'office','casual-collab-docs':'office',
 'casual-collab-sheets-slides':'office','casual-design-book':'office','casual-univer-sheets':'office','casual-univer-slides':'office','pyhanko-verifier':'signing'
}
for item in manifest['sources']:
    name=item['name']; group=profiles.get(name, item.get('profile','office'))
    if profile != 'all' and group not in ('core', profile):
        continue
    pin=lock['sources'].get(name)
    if not pin or not pin.get('commit'):
        raise SystemExit(f'Missing exact commit pin for {name}; refusing to follow a moving branch')
    dest=root/item['path']; dest.parent.mkdir(parents=True,exist_ok=True)
    if not dest.exists():
        print(f'Cloning {name} at {pin["commit"]}')
        subprocess.run(['git','clone','--filter=blob:none','--no-checkout',item['url'],str(dest)],check=True)
    else:
        if not (dest/'.git').exists():
            raise SystemExit(f'{dest} exists but is not a git checkout; move it before retrying')
        print(f'Fetching pinned commit for {name}')
        subprocess.run(['git','-C',str(dest),'fetch','--filter=blob:none','origin',pin['commit']],check=True)
    subprocess.run(['git','-C',str(dest),'checkout','--detach',pin['commit']],check=True)
    # Respect gitlinks in the parent project. Convert Casual Office SSH submodule URLs to HTTPS.
    subprocess.run(['git','-C',str(dest),'submodule','sync','--recursive'],check=True)
    subprocess.run(['git','-C',str(dest),'-c','url.https://github.com/.insteadOf=git@github.com:','submodule','update','--init','--recursive'],check=True)
    actual=subprocess.check_output(['git','-C',str(dest),'rev-parse','HEAD'],text=True).strip()
    if actual != pin['commit']:
        raise SystemExit(f'Pin mismatch for {name}: expected {pin["commit"]}, got {actual}')
    print(f'  VERIFIED {name} {actual}')
print('\nAll selected repository roots are pinned. Review submodule status and license reports before extraction.')
PYCODE
