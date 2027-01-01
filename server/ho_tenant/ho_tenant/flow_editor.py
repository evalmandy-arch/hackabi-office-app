"""Flow tools for the document editors and Drive Office files.

The Flow launcher panel lives in the Suite shell beside the editor iframe. The
tools here let the model identify, read and edit what is open there:

* ``read_open_document`` asks the open editor page (over Frappe realtime) for
  the document's identity and live content, then answers the waiting Flow tool
  call with the same result-token mechanism Flow's own ``read_screen`` uses.
* ``edit_open_document`` asks the same bridge to apply an insert/replace through
  the editor's own write path (one undo step). It asks the user for approval.
* ``list_documents`` / ``read_document`` work on saved Drive Office files, so
  Flow can identify a file by name and read its full saved content.
"""

from __future__ import annotations

import json
from typing import Any, Literal

import frappe
from frappe.flow.lib.tool import Pending, ToolContext, tool

READ_EVENT = "ho_tenant:flow_read_open_document"
EDIT_EVENT = "ho_tenant:flow_edit_open_document"
WAIT_TIMEOUT = 20  # seconds the open Suite page has to answer

FLOW_AGENT = "frappe/Flow"
EDITOR_TOOL_NAMES = (
    "ho_tenant/read_open_document",
    "ho_tenant/edit_open_document",
    "ho_tenant/list_documents",
    "ho_tenant/read_document",
)
EDITOR_INSTRUCTIONS = """HOME OFFICE DOCUMENT EDITORS (HIGHEST PRIORITY ON EDITOR ROUTES):
- When the page URL starts with /writer, /sheets, /slides or /pdf, do NOT call read_screen for the open file. read_screen only sees the Suite shell around the editor iframe, not the document. ALWAYS call ho_tenant__read_open_document first whenever the user says "this document", "this file", "this sheet", "this slide", "here", asks what is open, or asks to read/summarize/edit the open document.
- ho_tenant__read_open_document returns the open file's id, name, editor, write access and live content (Writer: document markdown; Sheets: active sheet, selection and nearby cells; Slides: current slide text). Use that exact file id with ho_tenant__read_document if you need more saved text.
- Use ho_tenant__list_documents to identify Office documents in Drive by name/kind, and ho_tenant__read_document with a returned file id to read the full saved content of a Word, Excel or PowerPoint file.
- To edit the open document, call ho_tenant__edit_open_document. action "insert" inserts text at the caret; action "replace" replaces the selected text. It edits the live editor as one undo step; tell the user to press Save (or Ctrl+S) so the change reaches Drive. Never claim the document changed unless the tool reported success."""


def _need_result_token(ctx: ToolContext) -> None:
    if not ctx.result_token:
        frappe.throw("This tool can only answer a call that waits for a result.")


@tool
def read_open_document(max_chars: int = 12000, *, ctx: ToolContext) -> Pending:
    """Read the document currently open in the Home Office editor beside this chat.

    Returns the open document's identity (editor, file id, file name, whether
    the user can write) and its live content. For Writer this is the document's
    text/markdown; for Sheets the active sheet, selection and nearby cells; for
    Slides the current slide's text. Call it before answering anything about
    "this document", "this file", "this sheet" or "this slide".
    """
    _need_result_token(ctx)
    limit = max(1000, min(int(max_chars or 12000), 50000))
    frappe.publish_realtime(
        READ_EVENT,
        {"session": ctx.session_id, "token": ctx.result_token, "max_chars": limit},
        user=ctx.user,
    )
    return Pending(timeout=WAIT_TIMEOUT)


def _confirm_edit(args: dict[str, Any]) -> str:
    action = "Replace the selected text" if args.get("action") == "replace" else "Insert text at the caret"
    text = str(args.get("text") or "")
    preview = text if len(text) <= 1500 else text[:1500] + "…"
    return f"{action} in the open document:\n{preview}"


@tool(requires_confirmation=True, confirm_prompt=_confirm_edit)
def edit_open_document(
    action: Literal["insert", "replace"], text: str, *, ctx: ToolContext
) -> Pending:
    """Edit the document currently open in the Home Office editor.

    ``action`` is "insert" (put text at the caret) or "replace" (replace the
    selected text). The edit goes through the editor's own write path as one
    undo step; the user still presses Save to write the file to Drive. The user
    must approve the edit before it runs.
    """
    _need_result_token(ctx)
    if not isinstance(text, str) or not text.strip():
        frappe.throw("There is no text to apply.")
    if len(text) > 100000:
        frappe.throw("That edit is too large for the editor.")
    frappe.publish_realtime(
        EDIT_EVENT,
        {
            "session": ctx.session_id,
            "token": ctx.result_token,
            "action": action,
            "text": text,
        },
        user=ctx.user,
    )
    return Pending(timeout=WAIT_TIMEOUT)


def _kind_for(file_name: str) -> str:
    from suite.drive.api.office import KIND_EXTENSIONS

    extension = (file_name or "").rsplit(".", 1)[-1].lower()
    for kind in ("word", "cell", "slide", "pdf"):
        if extension in KIND_EXTENSIONS.get(kind, []):
            return kind
    return "other"


_KIND_ALIASES = {
    "all": "all",
    "": "all",
    "word": "word",
    "document": "word",
    "doc": "word",
    "docx": "word",
    "cell": "cell",
    "sheet": "cell",
    "spreadsheet": "cell",
    "xlsx": "cell",
    "slide": "slide",
    "slides": "slide",
    "presentation": "slide",
    "pptx": "slide",
    "pdf": "pdf",
}


@tool
def list_documents(
    query: str = "", kind: str = "all", limit: int = 20, *, ctx: ToolContext
) -> dict[str, Any]:
    """Find Office documents in Drive that the signed-in user can open.

    ``query`` matches part of the file name (case-insensitive). ``kind`` is
    "all", "word", "cell", "slide" or "pdf". Returns each file's id, file_name,
    kind, modified time, size and owner; pass the id to read_document.
    """
    from suite.drive.api.office import KIND_EXTENSIONS, list_files

    wanted = _KIND_ALIASES.get((kind or "all").strip().lower())
    if not wanted:
        frappe.throw("Unknown document kind. Use all, word, cell, slide or pdf.")
    kinds = ["word", "cell", "slide", "pdf"] if wanted == "all" else [wanted]
    max_rows = max(1, min(int(limit or 20), 50))
    needle = (query or "").strip().lower()

    seen: set[str] = set()
    rows: list[dict[str, Any]] = []
    for one_kind in kinds:
        if one_kind not in KIND_EXTENSIONS:
            continue
        for row in list_files(kind=one_kind, limit=max(max_rows * 3, 60)):
            data = row if isinstance(row, dict) else row.as_dict()
            name = str(data.get("name") or "")
            if not name or name in seen:
                continue
            file_name = str(data.get("file_name") or "")
            if needle and needle not in file_name.lower():
                continue
            seen.add(name)
            rows.append(
                {
                    "id": name,
                    "file_name": file_name,
                    "kind": _kind_for(file_name),
                    "modified": str(data.get("modified") or ""),
                    "size": data.get("file_size"),
                    "owner": data.get("owner") or "",
                }
            )
    rows.sort(key=lambda item: item.get("modified") or "", reverse=True)
    return {"documents": rows[:max_rows], "count": min(len(rows), max_rows)}


@tool
def read_document(file: str, max_chars: int = 12000, *, ctx: ToolContext) -> dict[str, Any]:
    """Read the saved text of an Office document in Drive by its file id.

    Use list_documents first to identify the file. Supports Word (.docx),
    Excel (.xlsx) and PowerPoint (.pptx) files. Only text the user may read is
    returned, truncated to ``max_chars``.
    """
    from suite.drive.api.office import _file_text, _readable

    if not isinstance(file, str) or not file.strip():
        frappe.throw("A file id is required. Use list_documents to find it.")
    doc = _readable(file.strip())
    text = _file_text(doc) or ""
    limit = max(1000, min(int(max_chars or 12000), 50000))
    return {
        "file_id": doc.name,
        "file_name": doc.file_name,
        "kind": _kind_for(doc.file_name),
        "modified": str(doc.modified or ""),
        "text": text[:limit],
        "truncated": len(text) > limit,
        "characters": len(text),
    }


def ensure_flow_editor_tools() -> int:
    """Attach the editor tools and instructions to Flow's built-in agent.

    ``frappe.flow.assistant.sync_builtin_assistant`` rewrites the ``frappe/Flow``
    agent (tools and instructions) on every migrate, so this runs afterwards
    from ``ho_tenant.setup.enforce_flow_guest_access_off``.
    """
    if not frappe.db.exists("DocType", "Flow Agent") or not frappe.db.exists("Flow Agent", FLOW_AGENT):
        return 0
    if not frappe.db.exists("DocType", "Flow Tool"):
        return 0
    if not any(frappe.db.exists("Flow Tool", name) for name in EDITOR_TOOL_NAMES):
        try:
            from frappe.flow.lib.agent import sync_tools

            sync_tools()
        except Exception:  # noqa: BLE001 - Flow sync reports its own failures
            frappe.log_error(title="Could not sync Home Office Flow editor tools")

    agent = frappe.get_doc("Flow Agent", FLOW_AGENT)
    existing = {row.tool for row in (agent.get("tools") or [])}
    changed = 0
    for name in EDITOR_TOOL_NAMES:
        if frappe.db.exists("Flow Tool", name) and name not in existing:
            agent.append("tools", {"tool": name})
            changed += 1
    instructions = agent.instructions or ""
    if "HOME OFFICE DOCUMENT EDITORS" in instructions:
        instructions = instructions.split("HOME OFFICE DOCUMENT EDITORS", 1)[0].rstrip()
    if "HOME OFFICE DOCUMENT EDITORS (HIGHEST PRIORITY ON EDITOR ROUTES):" not in instructions:
        agent.instructions = (instructions + "\n\n" + EDITOR_INSTRUCTIONS).strip()
        changed += 1
    if changed:
        agent.save(ignore_permissions=True)
    return changed


def ensure_flow_editor_tools_on_model_change(doc, method=None) -> None:
    """Re-attach editor tools/instructions after Flow rebuilds its built-in agent."""
    try:
        ensure_flow_editor_tools()
    except Exception:  # noqa: BLE001 - never block adding a provider/model
        frappe.log_error(title="Could not re-attach Home Office Flow editor tools")


@frappe.whitelist(methods=["POST"])
def tool_result(
    session: str,
    token: str,
    result: dict[str, Any] | str | None = None,
    error: str | None = None,
) -> dict[str, bool]:
    """Answer a waiting editor tool call with the browser bridge's result."""
    from frappe.flow.api.api import _load_session
    from frappe.flow.daemon.client import DaemonClient

    doc = _load_session(session, "write")
    if not isinstance(token, str) or not token.strip():
        frappe.throw("Token is required.", title="Invalid Token")
    if error:
        payload = {"content": str(error)[:4000], "is_error": True}
    elif result is not None:
        content = result if isinstance(result, str) else json.dumps(result, default=str)
        payload = {"content": content[:200000], "is_error": False}
    else:
        frappe.throw("A result or an error is required.", title="Invalid Result")
    with DaemonClient.for_site() as daemon:
        return {"delivered": bool(daemon.tool_result(doc.name, token, payload).get("delivered"))}
