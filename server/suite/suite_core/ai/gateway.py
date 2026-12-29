"""The single outbound path from Frappe to the LiteLLM AI/MCP gateway.

Org traffic uses one master key from Suite AI Settings. A user who opted into
BYOK gets their own encrypted key resolved here — never in the browser. No
function logs message content; the audit record stores only metadata.
"""

from __future__ import annotations

import json
import time

import requests

import frappe

SETTINGS = "Suite AI Settings"
USER_KEY = "Suite AI User Key"
LOG = "Suite AI Log"

DEFAULTS = {
	"enabled": False,
	"gateway_url": "http://suite-ai-1:3000",
	"model": "gemini-3.5-flash",
	"allow_user_byok": True,
	"mcp_enabled": True,
}

_BYOK_BASES = {
	# Option B: the New API stack is decommissioned; BYOK "newapi" repoints at
	# the Flow OpenAI-compat adapter when configured.
	"newapi": "http://ho-flow-ai-adapter:4010/v1",
	"openai": "https://api.openai.com/v1",
	"anthropic": "https://api.anthropic.com/v1",
	"google": "https://generativelanguage.googleapis.com/v1beta/openai",
}

# Flow's pinned model layer requires exact casing: lowercase "glm-4.7-flash"
# silently stops emitting tool_calls.
FLOW_MODEL = "GLM-4.7-Flash"


def _settings_doc():
	try:
		return frappe.get_doc(SETTINGS, SETTINGS, ignore_permissions=True)
	except frappe.DoesNotExistError:
		return None


def settings(include_secret: bool = False) -> dict:
	"""Central config. The gateway key is only returned when explicitly asked."""
	doc = _settings_doc()
	result = dict(DEFAULTS)
	if doc:
		for field in DEFAULTS:
			result[field] = getattr(doc, field, DEFAULTS[field])
		if include_secret:
			result["gateway_key"] = doc.get_password("gateway_key", raise_exception=False) or ""
	return result


def byok(user: str) -> dict:
	"""The current user's own key, decrypted server-side, or an empty dict."""
	if not user or user == "Guest":
		return {}
	name = frappe.db.get_value(USER_KEY, {"user": user}, "name")
	if not name:
		return {}
	doc = frappe.get_doc(USER_KEY, name, ignore_permissions=True)
	return {
		"enabled": bool(doc.enabled),
		"provider": doc.provider or "openai",
		"base_url": (doc.base_url or "").rstrip("/") or _BYOK_BASES.get(doc.provider or "openai"),
		"model": doc.model or "",
		"api_key": doc.get_password("api_key", raise_exception=False) or "",
	}


def _log(user, workflow, model, source, status, started, tokens=0, error=""):
	"""Best-effort audit — a logging failure must never fail an AI request."""
	try:
		frappe.get_doc({
			"doctype": LOG,
			"user": user or "Guest",
			"workflow": workflow or "",
			"model": model or "",
			"source": source,
			"status": status,
			"tokens": int(tokens or 0),
			"latency_ms": int((time.monotonic() - started) * 1000),
			"error": (error or "")[:300],
		}).insert(ignore_permissions=True)
	except Exception:  # noqa: BLE001
		pass


def _org_call(url, headers, payload, timeout=90):
	try:
		return requests.post(url, headers=headers, json=payload, timeout=timeout)
	except requests.RequestException as error:
		frappe.throw(f"The AI gateway could not be reached: {type(error).__name__}")


def _anthropic_from_openai(payload, key, base):
	"""Translate one OpenAI-style request to Anthropic's messages API."""
	headers = {
		"x-api-key": key,
		"anthropic-version": "2023-06-01",
		"Content-Type": "application/json",
	}
	system = "\n\n".join(
		str(m.get("content", "")) for m in payload["messages"] if m.get("role") == "system"
	)
	body = {
		"model": payload["model"],
		"max_tokens": payload.get("max_tokens", 2048),
		"messages": [m for m in payload["messages"] if m.get("role") != "system"],
	}
	if system:
		body["system"] = system
	tools = []
	for tool in payload.get("tools", []):
		function = tool.get("function", tool)
		tools.append({
			"name": function.get("name"),
			"description": function.get("description", ""),
			"input_schema": function.get("parameters") or {"type": "object", "properties": {}},
		})
	if tools:
		body["tools"] = tools
	choice = payload.get("tool_choice")
	if isinstance(choice, dict) and choice.get("function"):
		body["tool_choice"] = {"type": "tool", "name": choice["function"]["name"]}
	response = _org_call(f"{base}/messages", headers, body)
	if response.status_code != 200:
		frappe.throw(f"The AI provider answered {response.status_code}.")
	try:
		data = response.json()
		blocks = data.get("content", [])
		message = {"role": "assistant", "content": None, "tool_calls": []}
		for block in blocks:
			if block.get("type") == "text":
				message["content"] = (message["content"] or "") + block.get("text", "")
			elif block.get("type") == "tool_use":
				message["tool_calls"].append({
					"id": block.get("id", "call_0"),
					"type": "function",
					"function": {
						"name": block.get("name"),
						"arguments": json.dumps(block.get("input") or {}),
					},
				})
		data["choices"] = [{"message": message, "finish_reason": "stop"}]
		return data
	except (ValueError, KeyError):
		frappe.throw("The AI provider returned something unexpected.")


def complete(
	messages: list[dict],
	*,
	workflow: str = "",
	model: str = "",
	tools: list[dict] | None = None,
	tool_choice: dict | None = None,
	max_tokens: int = 2048,
	user: str = "",
	doc: str = "",
	use_byok: bool = False,
) -> dict:
	"""One OpenAI-compatible completion. Returns {text, tool_calls, model, source, usage}."""
	started = time.monotonic()
	cfg = settings(include_secret=True)
	if not cfg.get("enabled"):
		frappe.throw("AI is not enabled for this site.", frappe.ValidationError)

	budget = float(cfg.get("monthly_budget_usd") or 0)
	if budget > 0 and user and user != "Guest":
		month_start = frappe.utils.get_first_day(frappe.utils.nowdate())
		used = frappe.db.sql(
			"select coalesce(sum(tokens), 0) from `tabSuite AI Log` where user = %s and creation >= %s",
			(user, month_start),
		)[0][0]
		if float(used or 0) >= budget * 1_000_000:
			frappe.throw("This account has reached its monthly AI budget.", frappe.ValidationError)

	source = "org"
	chosen_model = model or cfg.get("model") or "suite-default"
	if chosen_model.lower() == FLOW_MODEL.lower() and chosen_model != FLOW_MODEL:
		frappe.throw(f"Model must be spelled exactly {FLOW_MODEL!r} for tool calling.", frappe.ValidationError)
	payload = {
		"model": chosen_model,
		"messages": messages,
		"max_tokens": max_tokens,
		"tenant_id": frappe.local.site,
		"user": user or frappe.session.user,
		"doc": doc or workflow or "default",
	}
	if tools:
		payload["tools"] = tools
	if tool_choice:
		payload["tool_choice"] = tool_choice

	personal = byok(user) if (use_byok and cfg.get("allow_user_byok")) else {}
	if personal.get("enabled") and personal.get("api_key") and personal["provider"] == "newapi":
		# A Suite user's own New API token still goes through this gateway.
		source = "byok"
		payload["model"] = personal.get("model") or chosen_model
		response = _org_call(
			f"{cfg['gateway_url'].rstrip('/')}/v1/chat/completions",
			{"Authorization": "Bearer " + personal["api_key"], "Content-Type": "application/json"},
			payload,
		)
	elif personal.get("enabled") and personal.get("api_key"):
		source = "byok"
		payload["model"] = personal.get("model") or chosen_model
		if personal["provider"] == "anthropic":
			response = _anthropic_from_openai(payload, personal["api_key"], personal["base_url"])
		else:
			response = _org_call(
				f"{personal['base_url']}/chat/completions",
				{
					"Authorization": "Bearer " + personal["api_key"],
					"Content-Type": "application/json",
				},
				payload,
			)
	else:
		key = cfg.get("gateway_key")
		if not key:
			frappe.throw("The AI gateway key is not configured.", frappe.ValidationError)
		headers = {
			"Authorization": "Bearer " + key,
			"Content-Type": "application/json",
		}
		if user and user != "Guest":
			headers["x-litellm-end-user-id"] = user
		response = _org_call(f"{cfg['gateway_url'].rstrip('/')}/v1/chat/completions", headers, payload)

	if response.status_code != 200:
		detail = (response.text or "")[:200]
		frappe.throw(f"The AI provider answered {response.status_code}: {detail}")
	try:
		data = response.json()
		message = data["choices"][0]["message"]
	except (ValueError, KeyError, IndexError):
		frappe.throw("The AI provider returned something unexpected.")

	_log(user, workflow, payload["model"], source, "Success", started, data.get("usage", {}).get("total_tokens", 0))
	return {
		"text": message.get("content") or "",
		"tool_calls": message.get("tool_calls") or [],
		"model": payload["model"],
		"source": source,
		"usage": data.get("usage") or {},
	}


def complete_stream(
	messages: list[dict],
	*,
	workflow: str = "",
	model: str = "",
	max_tokens: int = 2048,
	user: str = "",
	doc: str = "",
):
	"""Stream OpenAI chat.completion.chunk SSE lines from the configured adapter.

	Yields raw SSE lines (including the terminating `data: [DONE]`) so the
	editor engines receive live typing from Flow's sessions without touching
	their bundles.
	"""
	started = time.monotonic()
	cfg = settings(include_secret=True)
	if not cfg.get("enabled"):
		frappe.throw("AI is not enabled for this site.", frappe.ValidationError)
	key = cfg.get("gateway_key")
	if not key:
		frappe.throw("The AI gateway key is not configured.", frappe.ValidationError)
	chosen_model = model or cfg.get("model") or FLOW_MODEL
	if chosen_model.lower() == FLOW_MODEL.lower() and chosen_model != FLOW_MODEL:
		frappe.throw(f"Model must be spelled exactly {FLOW_MODEL!r} for tool calling.", frappe.ValidationError)
	payload = {
		"model": chosen_model,
		"messages": messages,
		"max_tokens": max_tokens,
		"stream": True,
		"tenant_id": frappe.local.site,
		"user": user or frappe.session.user,
		"doc": doc or workflow,
	}
	headers = {"Authorization": "Bearer " + key, "Content-Type": "application/json"}
	with requests.post(
		f"{cfg['gateway_url'].rstrip('/')}/v1/chat/completions",
		headers=headers, json=payload, timeout=90, stream=True,
	) as response:
		if response.status_code != 200:
			_log(user, workflow, chosen_model, "org", "Failed", started, error=str(response.status_code))
			frappe.throw(f"The AI provider answered {response.status_code}: {(response.text or '')[:200]}")
		for line in response.iter_lines(decode_unicode=True):
			if line:
				yield line
	_log(user, workflow, chosen_model, "org", "Success", started)


def mcp_tools() -> list[dict]:
	"""Tools currently registered in LiteLLM's MCP gateway (metadata only)."""
	cfg = settings(include_secret=True)
	if not cfg.get("mcp_enabled") or not cfg.get("gateway_key"):
		return []
	try:
		response = requests.get(
			f"{cfg['gateway_url'].rstrip('/')}/mcp-rest/tools/list",
			headers={"Authorization": "Bearer " + cfg["gateway_key"]},
			timeout=20,
		)
		if response.status_code != 200:
			return []
		tools = response.json().get("tools") or []
		return [
			{"name": tool.get("name"), "description": tool.get("description", "")}
			for tool in tools
		]
	except (requests.RequestException, ValueError):
		return []
