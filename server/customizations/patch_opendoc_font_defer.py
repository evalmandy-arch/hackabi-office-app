"""Defer OpenDoc's four large Noto variable fonts on mobile.

The editor's eager named-font set includes four Noto Sans/Serif variable TTFs
(~8.7 MB raw, ~4.4 MB Brotli) that are fetched and registered on every editor
load. On phones they compete with the 10 MB WASM on first paint. On narrow
screens this patch defers those four faces until the engine is ready and the
browser is idle, so the WASM-bundled base fonts render first and Noto arrives
in the background. Desktop is unchanged.

Idempotent; fails loudly when the upstream anchor drifts.
"""
from __future__ import annotations

import sys
from pathlib import Path

OLD_EAGER = 'let s=[],l=await Promise.allSettled(Pa.map(u=>uf(u.url,e.fontCache))),c=l.filter'
NEW_EAGER = (
    'let HoHeavy=innerWidth<640?Pa.filter(u=>/Noto(Sans|Serif)-(Italic-)?Variable\\.ttf/'
    '.test(u.url||"")):[],HoEager=HoHeavy.length?Pa.filter(u=>!HoHeavy.includes(u)):Pa,'
    's=[],l=await Promise.allSettled(HoEager.map(u=>uf(u.url,e.fontCache))),c=l.filter'
)
OLD_CLEANUP = 'for(let u of Pa)e.fontCache.delete(u.url);for(let[u,h]of l.entries())'
NEW_CLEANUP = (
    'for(let u of HoEager)e.fontCache.delete(u.url);'
    'if(HoHeavy.length&&!i.hoHeavyScheduled){i.hoHeavyScheduled=!0;'
    'let go=()=>{let start=()=>{(async()=>{'
    'let hs=await Promise.allSettled(HoHeavy.map(u=>uf(u.url,e.fontCache))),'
    'ok=hs.filter(x=>x.status==="fulfilled").map(x=>x.value);'
    'if(ok.length>0&&!i.retired){let packed=sA(ok);a.registerFonts(packed.bytes,packed.lengths)}'
    'for(let u of HoHeavy)e.fontCache.delete(u.url)})()};'
    'if(document.documentElement.classList.contains("engine-ready"))'
    '{let ib=window.requestIdleCallback||(cb=>setTimeout(cb,1200));ib(start,{timeout:6000})}'
    'else{let w=setInterval(()=>{if(document.documentElement.classList.contains("engine-ready"))'
    '{clearInterval(w);let ib=window.requestIdleCallback||(cb=>setTimeout(cb,1200));'
    'ib(start,{timeout:6000})}},200);setTimeout(()=>clearInterval(w),30000)}};go()}'
    'for(let[u,h]of l.entries())'
)


def patch_text(text: str) -> tuple[str, list[str]]:
    actions: list[str] = []
    if "HoHeavy" in text:
        return text, ["mobile font deferral already patched"]
    if OLD_EAGER not in text or OLD_CLEANUP not in text:
        raise SystemExit("opendoc-font-defer: anchors missing in main.js")
    text = text.replace(OLD_EAGER, NEW_EAGER, 1)
    text = text.replace(OLD_CLEANUP, NEW_CLEANUP, 1)
    actions.append("deferred Noto variable fonts on mobile until engine-ready + idle")
    return text, actions


def patch_file(path: Path) -> None:
    text = path.read_text(encoding="utf-8", errors="surrogateescape")
    out, actions = patch_text(text)
    for action in actions:
        print("opendoc-font-defer:", path, action)
    if out != text:
        path.write_text(out, encoding="utf-8", errors="surrogateescape")


def main() -> None:
    bench = Path(sys.argv[1] if len(sys.argv) > 1 else "/home/frappe/frappe-bench")
    root = bench / "apps/suite/suite/public/unified/opendoc"
    if not root.is_dir():
        root = Path("/var/www/ho-unified/opendoc")
    if not root.is_dir():
        raise SystemExit(f"opendoc build root missing: {root}")
    for p in sorted(root.glob("*/src/main.js")):
        patch_file(p)
    root_main = root / "src/main.js"
    if root_main.is_file():
        patch_file(root_main)


if __name__ == "__main__":
    main()
