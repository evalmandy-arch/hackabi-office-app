import frappe
import json

frappe.init(site=os.environ["HO_SITE"])
frappe.connect()
frappe.set_user("evalmandy@gmail.com")

from suite.suite_core.api import ai
import os

chat = ai.chat(body=json.dumps({
    "messages": [{"role": "user", "content": "Reply with the single word OK."}],
    "max_completion_tokens": 128,
}), purpose="chat")
print("CHAT:", json.dumps(chat)[:400])

turn = ai.turn(body=json.dumps({
    "messages": [{"role": "user", "content": "Say hello."}],
    "tools": [{"type": "function", "function": {
        "name": "insert_text",
        "description": "Insert text at the caret",
        "parameters": {"type": "object", "properties": {"text": {"type": "string"}}},
    }}],
}))
print("TURN:", json.dumps(turn)[:400])
