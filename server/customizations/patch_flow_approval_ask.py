"""Require explicit user approval for gated Flow tool calls in manual chats.

Upstream Flow defaults manual chats to `Auto`, where a helper model can approve
confirmation-gated tools (including Home Office editor document edits) without
asking the person. Home Office requires an approval card before edits land, and
auto-approve must be off for user chats.

Trigger sessions keep `Auto-approve`; guest chats are disabled on tenant sites.
Idempotent; fails the image build when an upstream anchor drifts.
"""
from __future__ import annotations

import sys
from pathlib import Path

BENCH = Path(sys.argv[1] if len(sys.argv) > 1 else "/home/frappe/frappe-bench")
FLOW = BENCH / "apps/frappe/frappe/flow"


def replace(path: Path, old: str, new: str, label: str) -> None:
    text = path.read_text(encoding="utf-8")
    if new.strip() in text:
        print(f"flow-approval: already patched {label}")
        return
    if old not in text:
        raise SystemExit(f"flow-approval: anchor missing in {path} ({label})")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    print(f"flow-approval: patched {label}")


def main() -> None:
    replace(
        FLOW / "lib/session.py",
        '\t\t\t"approval_mode": "Auto-approve" if source == "Trigger" else approval_mode or "Auto",',
        '\t\t\t"approval_mode": "Auto-approve" if source == "Trigger" else approval_mode or "Ask",',
        "default Ask for manual sessions",
    )
    replace(
        FLOW / "doctype/flow_session/flow_session.py",
        """\tdef validate(self):
\t\tself._validate_agent_unchanged()
\t\tself._validate_model_enabled()
\t\tif self.source == "Trigger":
\t\t\tself.approval_mode = "Auto-approve"
""",
        """\tdef validate(self):
\t\tself._validate_agent_unchanged()
\t\tself._validate_model_enabled()
\t\tif self.source == "Trigger":
\t\t\tself.approval_mode = "Auto-approve"
\t\telse:
\t\t\t# Home Office: never auto-approve gated tools in a person's chat.
\t\t\tself.approval_mode = "Ask"
""",
        "force Ask on session save",
    )
    replace(
        FLOW / "doctype/flow_session/flow_session.py",
        """\t\tif self.source == "Trigger" and mode != "Auto-approve":
\t\t\tfrappe.throw(_("Trigger sessions always auto-approve tool calls."))
\t\twith flow_server() as client:
""",
        """\t\tif self.source == "Trigger" and mode != "Auto-approve":
\t\t\tfrappe.throw(_("Trigger sessions always auto-approve tool calls."))
\t\tif self.source != "Trigger":
\t\t\t# Home Office: explicit approval before gated tools such as document edits.
\t\t\tmode = "Ask"
\t\twith flow_server() as client:
""",
        "force Ask on mode change",
    )
    replace(
        FLOW / "api/api.py",
        """\t_load_session(session, "write").set_approval_mode(mode)
\treturn {"approval_mode": mode}
""",
        """\tdoc = _load_session(session, "write")
\tdoc.set_approval_mode(mode)
\treturn {"approval_mode": doc.approval_mode}
""",
        "report effective approval mode",
    )
    print("flow-approval: complete")


if __name__ == "__main__":
    main()
