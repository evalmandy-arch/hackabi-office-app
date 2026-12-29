"""Translate Flow session SSE events into OpenAI Chat Completions chunks/objects."""
from __future__ import annotations

import json
import time
import uuid
from typing import Any, Iterable

from .flow_client import FlowEvent


def _tool_call_delta(index: int, data: dict[str, Any]) -> dict[str, Any]:
    args = data.get("arguments")
    if isinstance(args, (dict, list)):
        args = json.dumps(args)
    return {
        "index": index,
        "id": data.get("id") or f"call_{uuid.uuid4().hex[:12]}",
        "type": "function",
        "function": {
            "name": data.get("name") or data.get("tool") or "",
            "arguments": args or "{}",
        },
    }


def sse_to_chunks(events: Iterable[FlowEvent], *, model: str,
                  completion_id: str | None = None,
                  created: int | None = None) -> Iterable[dict[str, Any]]:
    cid = completion_id or "chatcmpl-" + uuid.uuid4().hex[:16]
    ts = created or int(time.time())
    tool_index = 0
    usage: dict[str, Any] = {}
    approvals: list[dict[str, Any]] = []
    emitted_tools = False
    for ev in events:
        kind = ev.event.lower()
        data = ev.data
        base = {"id": cid, "object": "chat.completion.chunk", "created": ts, "model": model}
        if kind in ("delta", "token", "text", "message"):
            text = data.get("text") or data.get("delta") or data.get("content")
            if text:
                yield {**base, "choices": [{"index": 0, "delta": {"role": "assistant", "content": text},
                                            "finish_reason": None}]}
        elif kind == "tool_call":
            emitted_tools = True
            yield {**base, "choices": [{"index": 0, "delta": {"tool_calls": [_tool_call_delta(tool_index, data)]},
                                        "finish_reason": None}]}
            tool_index += 1
        elif kind == "approval_required":
            approvals.append(data)
            notice = f"\n[approval required: {data.get('tool') or data.get('id') or 'action'}]\n"
            yield {**base, "choices": [{"index": 0, "delta": {"content": notice}, "finish_reason": None}]}
        elif kind == "usage":
            usage = {
                "prompt_tokens": int(data.get("prompt_tokens", 0)),
                "completion_tokens": int(data.get("completion_tokens", 0)),
                "total_tokens": int(data.get("total_tokens", 0)),
            }
        elif kind in ("done", "end", "finish"):
            break
        elif kind == "error":
            raise RuntimeError(str(data.get("message") or data.get("error") or "Flow run failed"))
    final: dict[str, Any] = {**base,
                             "choices": [{"index": 0, "delta": {},
                                          "finish_reason": "tool_calls" if emitted_tools else "stop"}],
                             "usage": usage}
    if tool_index:
        final["approvals"] = approvals
    yield final


def sse_to_completion(events: Iterable[FlowEvent], *, model: str,
                      completion_id: str | None = None,
                      created: int | None = None) -> dict[str, Any]:
    cid = completion_id or "chatcmpl-" + uuid.uuid4().hex[:16]
    ts = created or int(time.time())
    content = ""
    tool_calls: list[dict[str, Any]] = []
    usage: dict[str, Any] = {}
    approvals: list[dict[str, Any]] = []
    finish_reason = "stop"
    for ev in events:
        kind, data = ev.event.lower(), ev.data
        if kind in ("delta", "token", "text", "message"):
            content += str(data.get("text") or data.get("delta") or data.get("content") or "")
        elif kind == "tool_call":
            finish_reason = "tool_calls"
            tool_calls.append({
                "id": data.get("id") or f"call_{len(tool_calls)}",
                "type": "function",
                "function": {"name": data.get("name") or data.get("tool") or "",
                             "arguments": json.dumps(data.get("arguments") or {})
                             if isinstance(data.get("arguments"), (dict, list))
                             else (data.get("arguments") or "{}")},
            })
        elif kind == "approval_required":
            approvals.append(data)
        elif kind == "usage":
            usage = {"prompt_tokens": int(data.get("prompt_tokens", 0)),
                     "completion_tokens": int(data.get("completion_tokens", 0)),
                     "total_tokens": int(data.get("total_tokens", 0))}
        elif kind in ("done", "end", "finish"):
            break
        elif kind == "error":
            raise RuntimeError(str(data.get("message") or data.get("error") or "Flow run failed"))
    return {"id": cid, "object": "chat.completion", "created": ts, "model": model,
            "choices": [{"index": 0,
                         "message": {"role": "assistant", "content": content or None,
                                     "tool_calls": tool_calls or None},
                         "finish_reason": finish_reason}],
            "usage": usage, "approvals": approvals}
