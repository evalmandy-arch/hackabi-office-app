"""Make Flow's mobile launcher a bottom sheet and load the island only on demand.

Upstream Flow's launcher takes the whole viewport below 640px, hiding the
document being edited, and prefetches the ~1.2 MB chat island on idle even
when nobody opens Flow. This patch turns the phone layout into a bottom sheet
(~70vh, at least 132px of editor left visible) and removes idle prefetching
so the island is fetched only when `window.flow.open()` is called.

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

PREFETCH_LINES = (
    "\t\telse prefetch_island();",
    "\t\telse if (innerWidth >= PHONE_WIDTH) prefetch_island();",
)


def patch_text(text: str) -> tuple[str, list[str]]:
    actions: list[str] = []
    if "bottom sheet, so the editor stays visible" in text:
        actions.append("bottom sheet already patched")
    else:
        if OLD not in text:
            raise SystemExit("flow-mobile: mobile media-query anchor missing")
        text = text.replace(OLD, NEW, 1)
        actions.append("patched bottom-sheet layout")
    for line in PREFETCH_LINES:
        if line in text:
            text = text.replace(line, "\t\telse if (false) prefetch_island();", 1)
            actions.append("deferred island prefetch until opened")
            break
    else:
        if "else if (false) prefetch_island();" in text:
            actions.append("island prefetch already deferred")
    return text, actions


def main() -> None:
    if not BUNDLE.is_file():
        print("flow_launcher.bundle.js absent; skipping")
        return
    text = BUNDLE.read_text(encoding="utf-8")
    out, actions = patch_text(text)
    for action in actions:
        print("flow-mobile:", action)
    if out != text:
        BUNDLE.write_text(out, encoding="utf-8")
    print("flow-mobile: new bundle sha256=" + hashlib.sha256(out.encode("utf-8")).hexdigest()[:16])


if __name__ == "__main__":
    main()
