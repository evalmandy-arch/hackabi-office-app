"""Versioned AI workflows shared by Writer, Sheets, Slides, PDF and Drive.

Editors pass a workflow id, never a raw prompt or a provider key. A workflow
names the system instruction, the input limit and which MCP tools may be used;
the gateway enforces that list on every call.
"""

from __future__ import annotations

WORKFLOWS = {
	# The embedded Office docks chat about the open file. Their own system
	# message carries the document context; this workflow is the central floor
	# for limits, audit and tool permissions (none).
	"chat": {
		"label": "Ask in the editor",
		"system": "Answer briefly and concretely about the open document.",
		"max_input": 16000,
		"tools": [],
	},
	"rewrite": {
		"label": "Rewrite clearly",
		"system": "Rewrite the text so it reads more clearly, keeping the meaning and tone.",
		"max_input": 12000,
		"tools": [],
	},
	"summarise": {
		"label": "Summarise",
		"system": "You are summarising an Office document for the person who opened it. Be brief and factual.",
		"max_input": 12000,
		"tools": [],
	},
	"key-points": {
		"label": "Key points",
		"system": "List the key points of this Office document as a short bullet list.",
		"max_input": 12000,
		"tools": [],
	},
	"todos": {
		"label": "Action items",
		"system": "Extract a checklist of action items and open questions from this Office document.",
		"max_input": 12000,
		"tools": [],
	},
	"review": {
		"label": "Review",
		"system": "Review this Office document: what is wrong, unclear or missing? Be concrete and short.",
		"max_input": 12000,
		"tools": [],
	},
	"translate": {
		"label": "Translate",
		"system": "Translate the text into {language}. Keep names, numbers and layout cues intact.",
		"max_input": 12000,
		"tools": [],
	},
	"continue": {
		"label": "Continue writing",
		"system": "Continue the text naturally, in the same voice.",
		"max_input": 12000,
		"tools": [],
	},
	"fix-grammar": {
		"label": "Fix grammar",
		"system": "Correct the spelling and grammar of the text, changing nothing else.",
		"max_input": 12000,
		"tools": [],
	},
	"ask": {
		"label": "Ask about a document",
		"system": "Answer the question about this document. If the answer is not in it, say so plainly.",
		"max_input": 12000,
		"tools": [],
	},
	# Sheets asks for a structured action plan through a forced tool call.
	"sheet-actions": {
		"label": "Spreadsheet actions",
		"system": (
			"You are a spreadsheet assistant. Translate the request into concrete "
			"actions through the emit_actions tool. Never compute results yourself — "
			"return formulas the engine can evaluate."
		),
		"max_input": 12000,
		"tools": ["emit_actions"],
	},
}


# The Suite's tool registry. New API is a model gateway and has no
# /mcp-rest/tools/list equivalent; the editor tools are owned here and the
# agent host decides which of them the person approved.
TOOLS = {
	"emit_actions": {
		"name": "emit_actions",
		"description": "Return a structured action plan for the open spreadsheet.",
	},
	"insert_text": {
		"name": "insert_text",
		"description": "Insert the given text at the caret in the open document.",
	},
	"replace_selection": {
		"name": "replace_selection",
		"description": "Replace the current selection with the given text.",
	},
	"add_comment": {
		"name": "add_comment",
		"description": "Add the given text as a comment on the current selection.",
	},
	"send_document": {
		"name": "send_document",
		"description": "Share the open document with its current collaborators.",
	},
}


def tools_list() -> list[dict]:
	return [dict(tool) for tool in TOOLS.values()]


def get(workflow_id: str) -> dict:
	"""Return a copy of one workflow definition."""
	workflow = WORKFLOWS.get(workflow_id)
	if not workflow:
		return {}
	return dict(workflow)


def list_workflows() -> list[dict]:
	"""Metadata only — safe to send to any signed-in editor."""
	return [
		{"id": key, "label": value["label"], "tools": value["tools"]}
		for key, value in WORKFLOWS.items()
	]
