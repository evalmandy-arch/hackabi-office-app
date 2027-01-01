"""Make Flow's mobile launcher a bottom sheet instead of a full-screen cover.

Upstream Flow's launcher takes the whole viewport below 640px, hiding the
document being edited. This patch turns the phone layout into a bottom sheet
(~70vh, at least 132px of editor left visible) with a rounded top edge and
slide-up/down transition.

Idempotent; fails the image build when the upstream anchor drifts.
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

BENCH = Path(sys.argv[1] if len(sys.argv) > 1 else "/home/frappe/frappe-bench")
BUNDLE = BENCH / "apps/frappe/frappe/public/js/flow_launcher.bundle.js"

OLD = """@media (max-width: ${PHONE_WIDTH - 1}px) {
\t.panel { inset: 0; width: auto; height: auto; }
\t.window { border-width: 0; }
\t.edge { display: none; }
}
"""

NEW = """@media (max-width: ${PHONE_WIDTH - 1}px) {
\t/* Home Office: a bottom sheet, so the editor stays visible above the chat. */
\t.panel { top: auto; bottom: 0; left: 0; right: 0; width: auto; height: min(70vh, calc(100vh - 132px)); }
\t.panel[inert] { transform: translateY(100%); }
\t.panel:not([inert]) .window { border-width: 1px 0 0; border-radius: 14px 14px 0 0; box-shadow: 0 -8px 24px rgba(0, 0, 0, 0.18); }
\t.panel:not([inert]) .window::before { content: ""; display: block; width: 36px; height: 4px; margin: 6px auto 0; border-radius: 2px; background: var(--outline-gray-3, rgba(128, 128, 128, 0.35)); flex: none; }
\t.edge { display: none; }
}
"""


def main() -> None:
    if not BUNDLE.is_file():
        print("flow_launcher.bundle.js absent; skipping")
        return
    text = BUNDLE.read_text(encoding="utf-8")
    changed = False
    if "bottom sheet, so the editor stays visible" in text:
        print("flow-mobile: bottom sheet already patched")
    else:
        if OLD not in text:
            raise SystemExit(f"flow-mobile: anchor missing in {BUNDLE}")
        text = text.replace(OLD, NEW, 1)
        changed = True
        print("flow-mobile: patched bottom-sheet layout")
    # Mobile should not compete with the editor's WASM/font download for the
    # chat island before the person actually opens Flow.
    prefetch_old = "\t\tif (this.state.open) this.open({ focus: false, slide: false });\n\t\telse prefetch_island();"
    prefetch_new = "\t\tif (this.state.open) this.open({ focus: false, slide: false });\n\t\telse if (innerWidth >= PHONE_WIDTH) prefetch_island();"
    if prefetch_old in text:
        text = text.replace(prefetch_old, prefetch_new, 1)
        changed = True
        print("flow-mobile: deferred island prefetch on phone widths")
    elif "else if (innerWidth >= PHONE_WIDTH) prefetch_island();" in text:
        print("flow-mobile: island prefetch already deferred on phone widths")
    if changed:
        BUNDLE.write_text(text, encoding="utf-8")
    print("flow-mobile: new bundle sha256=" + hashlib.sha256(BUNDLE.read_bytes()).hexdigest()[:16])


if __name__ == "__main__":
    main()
