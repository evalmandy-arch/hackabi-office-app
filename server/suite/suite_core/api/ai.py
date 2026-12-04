"""Public API for the central AI + MCP gateway.

Every editor calls these methods with the normal Frappe session. The provider
key, the gateway key and every MCP credential stay server-side.
"""

from __future__ import annotations

import frappe

from suite.suite_core.ai import gateway, workflows


def _is_admin() -> bool:
	return "System Manager" in frappe.get_roles()


@frappe.whitelist()
def status() -> dict:
	"""Everything an editor needs to decide whether to show AI entry points."""
	cfg = gateway.settings(include_secret=True)
	user = frappe.session.user
	personal = gateway.byok(user)
	return {
		"enabled": bool(cfg.get("enabled")),
		"configured": bool(cfg.get("gateway_key")),
		"model": cfg.get("model"),
		"provider": "new-api",
		"byok_allowed": bool(cfg.get("allow_user_byok")),
		"byok_set": bool(personal.get("api_key")),
		"byok_provider": personal.get("provider", ""),
		"mcp_enabled": bool(cfg.get("mcp_enabled")),
		"can_configure": _is_admin(),
	}


@frappe.whitelist()
def workflows_list() -> list[dict]:
	return workflows.list_workflows()


@frappe.whitelist()
def mcp_tools() -> list[dict]:
	"""Tools available to Suite workflows (metadata only).

	New API is a model gateway; the tool registry is owned by the Suite so the
	agent host can approve each call before it runs.
	"""
	if frappe.session.user == "Guest":
		frappe.throw("Sign in to use AI tools.", frappe.PermissionError)
	return workflows.tools_list()


@frappe.whitelist()
def execute(
	workflow: str,
	text: str = "",
	language: str = "en",
	file: str = "",
	use_byok: int = 0,
) -> dict:
	"""Run one central workflow. Editors never supply a prompt or a key."""
	if frappe.session.user == "Guest":
		frappe.throw("Sign in to use AI tools.", frappe.PermissionError)
	definition = workflows.get(workflow)
	if not definition:
		frappe.throw("Unknown AI workflow.", frappe.ValidationError)

	text = (text or "").strip()
	if not text:
		frappe.throw("There is no text to work with.")
	if len(text) > definition.get("max_input", 12000):
		frappe.throw("That document is too long for AI tools.")

	if file:
		frappe.has_permission("File", doc=file, ptype="read", throw=True)

	system = definition["system"].replace("{language}", language)
	messages = [
		{"role": "system", "content": system},
		{"role": "user", "content": text[: definition.get("max_input", 12000)]},
	]
	result = gateway.complete(
		messages,
		workflow=workflow,
		user=frappe.session.user,
		use_byok=bool(int(use_byok or 0)),
	)
	return {
		"text": result["text"],
		"model": result["model"],
		"source": result["source"],
		"workflow": workflow,
	}


# Engine dock purposes are audit/routing labels, not all workflow ids. Map the
# known ones onto the shared registry and send everything else through `chat`
# instead of letting an arbitrary string become a "workflow".
DOCK_WORKFLOWS = {
    "chat": "chat",
    "rewrite": "rewrite",
    "draft": "chat",
    "summarise": "summarise",
    "translate": "translate",
    "review": "review",
    "comment": "chat",
    "test": "chat",
    "embed": "chat",
    "plugin": "chat",
}


@frappe.whitelist()
def chat(body: str, purpose: str = "chat") -> dict:
    """OpenAI-shaped completion for an embedded Office engine's AI dock.

    The editor sends a Chat Completions body; the key and the workflow stay on
    this side. No prompt or document text is logged — only metadata.
    """
    if frappe.session.user == "Guest":
        frappe.throw("Sign in to use AI tools.", frappe.PermissionError)
    payload = frappe.parse_json(body) if isinstance(body, str) else (body or {})
    messages = payload.get("messages") or []
    if (
        not isinstance(messages, list)
        or not messages
        or len(messages) > 60
        or any(
            not isinstance(item, dict)
            or item.get("role") not in ("system", "user", "assistant")
            or not isinstance(item.get("content"), str)
            for item in messages
        )
    ):
        frappe.throw("There is no valid AI request to run.", frappe.ValidationError)

    workflow_id = DOCK_WORKFLOWS.get(str(purpose or "chat"), "chat")
    workflow = workflows.get(workflow_id)
    if not workflow:
        frappe.throw("That AI workflow is not registered.", frappe.ValidationError)
    size = sum(len(item["content"]) for item in messages)
    if size > workflow["max_input"]:
        frappe.throw("That document is too long for this AI request.", frappe.ValidationError)
    # The dock builds a document-aware system message; only supply the central
    # one when the caller did not, so the registry still owns the default.
    if not any(item["role"] == "system" for item in messages):
        messages = [{"role": "system", "content": workflow["system"]}, *messages]

    try:
        max_tokens = min(max(int(payload.get("max_completion_tokens") or 1600), 1), 4000)
    except (TypeError, ValueError):
        max_tokens = 1600

    current = status()
    result = gateway.complete(
        messages,
        workflow=workflow_id,
        max_tokens=max_tokens,
        user=frappe.session.user,
        use_byok=bool(current.get("byok_set")),
    )
    return {
        "id": "suite-ai",
        "object": "chat.completion",
        "model": result["model"],
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": result["text"]},
                "finish_reason": "stop",
            }
        ],
        "usage": result.get("usage") or {},
    }


@frappe.whitelist()
def turn(body: str) -> dict:
    """One agent turn: messages + tool definitions in, one assistant message out.

    The browser never executes a model-proposed tool here. Tools are only
    described to the model; the Suite host decides what to run, asks the person
    to approve it, and audits the result. Kept separate from `chat` so an
    existing engine dock cannot accidentally gain tool access.
    """
    if frappe.session.user == "Guest":
        frappe.throw("Sign in to use AI tools.", frappe.PermissionError)
    payload = frappe.parse_json(body) if isinstance(body, str) else (body or {})
    messages = payload.get("messages") or []
    tools = payload.get("tools") or []
    if (
        not isinstance(messages, list)
        or not messages
        or len(messages) > 80
        or any(
            not isinstance(item, dict)
            or item.get("role") not in ("system", "user", "assistant", "tool")
            or not isinstance(item.get("content"), str)
            for item in messages
        )
    ):
        frappe.throw("There is no valid AI request to run.", frappe.ValidationError)
    if not isinstance(tools, list) or len(tools) > 20:
        frappe.throw("Too many AI tools were supplied.", frappe.ValidationError)
    clean_tools = []
    for tool in tools:
        function = tool.get("function") if isinstance(tool, dict) else None
        if not isinstance(function, dict):
            continue
        name = str(function.get("name") or "")
        if not name or len(name) > 64 or not name.replace("_", "").isalnum():
            frappe.throw("An AI tool has an invalid name.", frappe.ValidationError)
        schema = function.get("parameters") or {"type": "object", "properties": {}}
        if not isinstance(schema, dict):
            frappe.throw("An AI tool has an invalid schema.", frappe.ValidationError)
        clean_tools.append({
            "type": "function",
            "function": {
                "name": name,
                "description": str(function.get("description") or "")[:500],
                "parameters": schema,
            },
        })
    size = sum(len(item["content"]) for item in messages)
    if size > 120000:
        frappe.throw("That conversation is too long for this AI request.", frappe.ValidationError)

    result = gateway.complete(
        messages,
        workflow="chat",
        max_tokens=min(max(int(payload.get("max_tokens") or 1600), 1), 4000),
        tools=clean_tools,
        user=frappe.session.user,
        use_byok=bool(frappe.db.get_value("Suite AI User Key", frappe.session.user, "enabled")),
    )
    message = {"role": "assistant", "content": result["text"]}
    if result.get("tool_calls"):
        message["tool_calls"] = result["tool_calls"]
    return {
        "id": "suite-ai",
        "object": "chat.completion",
        "model": result["model"],
        "choices": [{"index": 0, "message": message, "finish_reason": "tool_calls" if message.get("tool_calls") else "stop"}],
        "usage": result.get("usage") or {},
    }


@frappe.whitelist()
def audit_tool(tool: str, file: str = "", approved: int = 0, ok: int = 0) -> None:
    """Record a host-side tool decision. Never store tool input or output."""
    if frappe.session.user == "Guest":
        frappe.throw("Sign in to use AI tools.", frappe.PermissionError)
    try:
        frappe.get_doc({
            "doctype": "Suite AI Log",
            "user": frappe.session.user,
            "workflow": "tool:" + str(tool)[:60],
            "model": "host",
            "source": "editor",
            "status": "Applied" if int(ok) else ("Approved" if int(approved) else "Rejected"),
            "tokens": 0,
            "latency_ms": 0,
            "error": str(file)[:200],
        }).insert(ignore_permissions=True)
    except Exception:  # noqa: BLE001 - audit must never break an editor action
        pass


@frappe.whitelist()
def admin_settings(
	enabled: int = None,
	gateway_url: str = None,
	gateway_key: str = "",
	model: str = None,
	allow_user_byok: int = None,
	mcp_enabled: int = None,
	monthly_budget_usd: float = None,
) -> dict:
	"""Org-level AI config. Only System Manager may write it."""
	if not _is_admin():
		frappe.throw("Not permitted to change AI settings.", frappe.PermissionError)
	doc = frappe.get_doc("Suite AI Settings", "Suite AI Settings")
	if enabled is not None:
		doc.enabled = int(enabled)
	if gateway_url:
		doc.gateway_url = gateway_url
	if gateway_key:
		doc.gateway_key = gateway_key
	if model:
		doc.model = model
	if allow_user_byok is not None:
		doc.allow_user_byok = int(allow_user_byok)
	if mcp_enabled is not None:
		doc.mcp_enabled = int(mcp_enabled)
	if monthly_budget_usd is not None:
		doc.monthly_budget_usd = float(monthly_budget_usd)
	doc.save(ignore_permissions=True)
	return status()


@frappe.whitelist()
def save_user_key(
	provider: str = "openai",
	api_key: str = "",
	base_url: str = "",
	model: str = "",
	enabled: int = 1,
) -> dict:
	"""Store the signed-in user's optional own key, encrypted at rest."""
	user = frappe.session.user
	if user == "Guest":
		frappe.throw("Sign in to save an AI key.", frappe.PermissionError)
	if not gateway.settings().get("allow_user_byok"):
		frappe.throw("This site does not allow personal AI keys.", frappe.PermissionError)
	if provider not in ("newapi", "openai", "anthropic", "google"):
		frappe.throw("Unsupported AI provider.", frappe.ValidationError)

	name = frappe.db.get_value("Suite AI User Key", {"user": user}, "name")
	if name:
		doc = frappe.get_doc("Suite AI User Key", name, ignore_permissions=True)
	else:
		doc = frappe.new_doc("Suite AI User Key")
		doc.user = user
	doc.enabled = int(enabled)
	doc.provider = provider
	doc.base_url = base_url
	doc.model = model
	if api_key:
		doc.api_key = api_key
	doc.save(ignore_permissions=True)
	return status()


@frappe.whitelist()
def ai_preferences() -> dict:
	"""The signed-in user's AI dock preferences."""
	user = frappe.session.user
	if user == "Guest":
		return {"always_allow_edit": False}
	name = frappe.db.get_value("Suite AI User Setting", {"user": user}, "name")
	allowed = frappe.db.get_value("Suite AI User Setting", name, "always_allow_edit") if name else 0
	return {"always_allow_edit": bool(allowed)}


@frappe.whitelist()
def set_ai_preferences(always_allow_edit: int = 0) -> dict:
	"""Opt in to running future AI edits without an approval prompt."""
	user = frappe.session.user
	if user == "Guest":
		frappe.throw("Sign in to change AI preferences.", frappe.PermissionError)
	name = frappe.db.get_value("Suite AI User Setting", {"user": user}, "name")
	if name:
		doc = frappe.get_doc("Suite AI User Setting", name, ignore_permissions=True)
	else:
		doc = frappe.new_doc("Suite AI User Setting")
		doc.user = user
	doc.always_allow_edit = int(bool(always_allow_edit))
	doc.save(ignore_permissions=True)
	return {"always_allow_edit": bool(doc.always_allow_edit)}


@frappe.whitelist()
def clear_user_key() -> dict:
	user = frappe.session.user
	name = frappe.db.get_value("Suite AI User Key", {"user": user}, "name")
	if name:
		frappe.delete_doc("Suite AI User Key", name, ignore_permissions=True)
	return status()
