"""Configuration for the read-only Flow Editor Assistant (Option B).

Idempotent; called from office-init after migrate so a fresh site gets the
same Flow provider/model/agent that the editor AI adapter uses.
"""
from __future__ import annotations

import os

import frappe

AGENT = "Editor Assistant"
MODEL_NAME = "Z.ai"
MODEL_ID = "custom_openai/GLM-4.7-Flash"
PROVIDER = "custom_openai"
READ_ONLY_TOOLS = [
    "frappe/read",
    "frappe/grep",
    "frappe/read_records",
    "frappe/describe",
    "frappe/find_doctypes",
    "frappe/read_attachment",
]
INSTRUCTIONS = (
    "You are the read-only Editor Assistant for Home Office document editors. "
    "Help the signed-in user understand, summarize, review and improve their document. "
    "Never create, update, delete, send or schedule anything; only use read tools. "
    "If a change is requested, propose the exact text instead of applying it."
)


def ensure_editor_assistant() -> dict:
    api_key = os.environ.get("FLOW_MODEL_API_KEY", "")
    api_base = os.environ.get("FLOW_MODEL_API_BASE", "").strip()
    if not api_key:
        print("flow_config: FLOW_MODEL_API_KEY not set; skipping provider setup")
        return {"ok": False, "reason": "no_api_key"}

    if frappe.db.exists("Flow Provider", PROVIDER):
        provider = frappe.get_doc("Flow Provider", PROVIDER)
    else:
        provider = frappe.new_doc("Flow Provider")
        provider.name = PROVIDER
        provider.provider = PROVIDER
    provider.enabled = 1
    if api_base:
        provider.base_url = api_base
    provider.api_key = api_key
    provider.save(ignore_permissions=True)

    if frappe.db.exists("Flow Model", MODEL_NAME):
        model = frappe.get_doc("Flow Model", MODEL_NAME)
    else:
        model = frappe.new_doc("Flow Model")
        model.name = MODEL_NAME
        model.title = MODEL_NAME
    model.enabled = 1
    model.embedding = 0
    model.provider = PROVIDER
    model.model_id = MODEL_ID
    model.save(ignore_permissions=True)

    if frappe.db.exists("Flow Agent", AGENT):
        agent = frappe.get_doc("Flow Agent", AGENT)
        agent.tools = []
    else:
        agent = frappe.new_doc("Flow Agent")
        agent.name = AGENT
        agent.title = AGENT
        agent.is_system_generated = 0
    agent.enabled = 1
    agent.public = 0
    agent.model = MODEL_NAME
    agent.instructions = INSTRUCTIONS
    agent.max_iterations = 30
    agent.token_budget = 0
    for tool in READ_ONLY_TOOLS:
        if frappe.db.exists("Flow Tool", tool):
            agent.append("tools", {"tool": tool})
    agent.save(ignore_permissions=True)
    # Single AI architecture: editors use Flow only; no personal provider keys.
    if frappe.db.exists("DocType", "Suite AI Settings"):
        frappe.db.set_single_value("Suite AI Settings", "allow_user_byok", 0)
    frappe.db.commit()
    print("flow_config: Editor Assistant, Z.ai model and provider ensured")
    return {"ok": True, "agent": AGENT, "model": MODEL_NAME}
