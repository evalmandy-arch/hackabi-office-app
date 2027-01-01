"""Defer OpenDoc's four large Noto variable fonts on mobile.

The editor's eager named-font set includes four Noto Sans/Serif variable TTFs
(~8.7 MB raw, ~4.4 MB Brotli) that are fetched and registered on every editor
load. On phones they compete with the 10 MB WASM on first paint. On narrow
screens this patch defers those four faces until the engine is ready and the
browser is idle, so the WASM-bundled base fonts render first and Noto arrives
in the background. Desktop is unchanged.

Image-build-time only: it patches the unpublished root engine tree before
`publish_engine_builds.py` publishes versioned builds, and never mutates an
already-published versioned build directory or its precompressed companions.

Idempotent; fails loudly when the upstream anchor drifts.
"""
from __future__ import annotations

import gzip
import subprocess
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
    'let fired=!1,ib=window.requestIdleCallback||(cb=>setTimeout(cb,1200)),'
    'onReady=()=>{if(fired)return;fired=!0;mo.disconnect();clearInterval(w);'
    'ib(start,{timeout:6000})},'
    'mo=new MutationObserver(()=>{if(document.documentElement.classList.contains("engine-ready"))onReady()}),'
    'w=setInterval(()=>{if(document.documentElement.classList.contains("engine-ready"))onReady()},200);'
    'mo.observe(document.documentElement,{attributes:true,attributeFilter:["class"]});'
    # Even if WASM boot takes minutes on a slow phone, never leave the fonts
    # permanently unloaded for the session.
    'setTimeout(onReady,180000)};go()}'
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


def refresh_companion(main: Path, ext: str, data: bytes) -> None:
    out = Path(str(main) + ext)
    if ext == ".gz":
        with out.open("wb") as dst:
            with gzip.GzipFile(filename="", mode="wb", compresslevel=9, mtime=0, fileobj=dst) as gz:
                gz.write(data)
    elif ext == ".br":
        with out.open("wb") as dst:
            subprocess.run(["brotli", "-q", "9", "-c"], input=data, stdout=dst, check=True)
    else:
        raise SystemExit(f"opendoc-font-defer: unsupported companion {ext}")


def patch_root(root: Path) -> None:
    main = root / "src/main.js"
    if not main.is_file():
        raise SystemExit(f"opendoc-font-defer: {main} is missing")
    text = main.read_text(encoding="utf-8", errors="surrogateescape")
    out, actions = patch_text(text)
    for action in actions:
        print("opendoc-font-defer:", root, action)
    if out == text:
        return
    main.write_text(out, encoding="utf-8", errors="surrogateescape")
    data = out.encode("utf-8", errors="surrogateescape")
    for ext in (".br", ".gz"):
        if Path(str(main) + ext).exists():
            refresh_companion(main, ext, data)


def main() -> None:
    arg = Path(sys.argv[1] if len(sys.argv) > 1 else "/home/frappe/frappe-bench")
    unified = arg / "apps/suite/suite/public/unified"
    root = unified / "opendoc" if unified.is_dir() else arg
    patch_root(root)


if __name__ == "__main__":
    main()
