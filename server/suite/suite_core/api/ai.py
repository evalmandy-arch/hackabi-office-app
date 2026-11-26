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
		"provider": "litellm",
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
	"""Tools available through LiteLLM's MCP gateway (metadata only)."""
	if frappe.session.user == "Guest":
		frappe.throw("Sign in to use AI tools.", frappe.PermissionError)
	return gateway.mcp_tools()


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
	if provider not in ("openai", "anthropic", "google"):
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
def clear_user_key() -> dict:
	user = frappe.session.user
	name = frappe.db.get_value("Suite AI User Key", {"user": user}, "name")
	if name:
		frappe.delete_doc("Suite AI User Key", name, ignore_permissions=True)
	return status()
