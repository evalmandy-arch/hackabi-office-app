"""Load OpenDoc's four large Noto variable fonts only on demand on mobile.

The editor's eager named-font set includes four Noto Sans/Serif variable TTFs
(~8.7 MB raw, ~4.4 MB Brotli) that are fetched and registered on every editor
load. On phones they compete with the 10 MB WASM on first paint. On narrow
screens this patch removes those four faces from the eager set entirely and
fetches them only when the user picks a Noto Sans/Noto Serif font in the UI.
Script-specific fallback glyphs still load via the engine's own
`ensureGlyphCoverage` path. Desktop is unchanged.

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
    'let start=()=>{(async()=>{'
    'let hs=await Promise.allSettled(HoHeavy.map(u=>uf(u.url,e.fontCache))),'
    'ok=hs.filter(x=>x.status==="fulfilled").map(x=>x.value);'
    'if(ok.length>0&&!i.retired){let packed=sA(ok);a.registerFonts(packed.bytes,packed.lengths)}'
    'for(let u of HoHeavy)e.fontCache.delete(u.url)})()},'
    'ib=window.requestIdleCallback||(cb=>setTimeout(cb,1200)),'
    'fire=()=>{if(!i.hoHeavyFired){i.hoHeavyFired=!0;ib(start,{timeout:6000})}},'
    'match=o=>/Noto(Sans|Serif)/i.test(String(o?.target?.textContent||"")+String(o?.target?.value||""));'
    'window.addEventListener("click",o=>{if(match(o))fire()},true);'
    'window.addEventListener("change",o=>{if(match(o))fire()},true)}'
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
    actions.append("load Noto variable fonts on demand on mobile")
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


def patch_root(root: Path, strict: bool = False) -> bool:
    """Patch one engine tree. Returns True when a change was written.

    A missing `src/main.js` is always a layout error. Anchor drift is only fatal
    in `strict` mode (used by the manual live host patch); image builds may
    bundle an older or freshly minified engine whose font loader differs, and
    must ship that engine unchanged rather than fail the whole release.
    """
    main = root / "src/main.js"
    if not main.is_file():
        raise SystemExit(f"opendoc-font-defer: {main} is missing")
    text = main.read_text(encoding="utf-8", errors="surrogateescape")
    try:
        out, actions = patch_text(text)
    except SystemExit as error:
        if strict:
            raise
        print("opendoc-font-defer: skipping unrecognised engine build at", root, f"({error})")
        return False
    for action in actions:
        print("opendoc-font-defer:", root, action)
    if out == text:
        return False
    main.write_text(out, encoding="utf-8", errors="surrogateescape")
    data = out.encode("utf-8", errors="surrogateescape")
    for ext in (".br", ".gz"):
        if Path(str(main) + ext).exists():
            refresh_companion(main, ext, data)
    return True


def main() -> None:
    strict = "--strict" in sys.argv or __import__("os").environ.get("HO_FONT_PATCH_STRICT") == "1"
    args = [a for a in sys.argv[1:] if a != "--strict"]
    arg = Path(args[0] if args else "/home/frappe/frappe-bench")
    unified = arg / "apps/suite/suite/public/unified"
    root = unified / "opendoc" if unified.is_dir() else arg
    patch_root(root, strict=strict)


if __name__ == "__main__":
    main()
