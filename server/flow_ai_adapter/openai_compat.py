"""Build OpenAI Chat Completions objects/chunks from a Flow turn result."""
from __future__ import annotations

import json
import time
import uuid
from typing import Any


def _usage(result: dict[str, Any]) -> dict[str, Any]:
    u = result.get("usage") or {}
    prompt = int(u.get("input_tokens") or u.get("prompt_tokens") or 0)
    completion = int(u.get("output_tokens") or u.get("completion_tokens") or 0)
    return {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "total_tokens": prompt + completion,
    }


def completion_from_result(result: dict[str, Any], *, model: str,
                           completion_id: str | None = None,
                           created: int | None = None) -> dict[str, Any]:
    cid = completion_id or "chatcmpl-" + uuid.uuid4().hex[:16]
    ts = created or int(time.time())
    tool_calls = [
        {
            "id": tc.get("id") or f"call_{i}",
            "type": "function",
            "function": {
                "name": tc.get("name") or "",
                "arguments": json.dumps(tc.get("arguments") or {})
                if isinstance(tc.get("arguments"), (dict, list))
                else (tc.get("arguments") or "{}"),
            },
        }
        for i, tc in enumerate(result.get("tool_calls") or [])
    ]
    message: dict[str, Any] = {"role": "assistant", "content": result.get("content") or None}
    if tool_calls:
        message["tool_calls"] = tool_calls
    return {
        "id": cid,
        "object": "chat.completion",
        "created": ts,
        "model": model,
        "choices": [{
            "index": 0,
            "message": message,
            "finish_reason": "tool_calls" if tool_calls else "stop",
        }],
        "usage": _usage(result),
        "approvals": result.get("approvals") or [],
    }


def completion_chunks(result: dict[str, Any], *, model: str,
                      completion_id: str | None = None,
                      created: int | None = None) -> list[dict[str, Any]]:
    cid = completion_id or "chatcmpl-" + uuid.uuid4().hex[:16]
    ts = created or int(time.time())
    base = {"id": cid, "object": "chat.completion.chunk", "created": ts, "model": model}
    chunks: list[dict[str, Any]] = []
    content = result.get("content") or ""
    if content:
        # A few coarse chunks preserve streaming semantics for the gateway.
        size = max(256, len(content) // 8)
        for i in range(0, len(content), size):
            delta: dict[str, Any] = {"content": content[i:i + size]}
            if i == 0:
                delta["role"] = "assistant"
            chunks.append({**base, "choices": [{"index": 0, "delta": delta, "finish_reason": None}]})
    elif not result.get("tool_calls"):
        chunks.append({**base, "choices": [{"index": 0, "delta": {"role": "assistant", "content": ""}, "finish_reason": None}]})
    for idx, tc in enumerate(result.get("tool_calls") or []):
        args = tc.get("arguments")
        if isinstance(args, (dict, list)):
            args = json.dumps(args)
        chunks.append({
            **base,
            "choices": [{
                "index": 0,
                "delta": {
                    "tool_calls": [{
                        "index": idx,
                        "id": tc.get("id") or f"call_{idx}",
                        "type": "function",
                        "function": {"name": tc.get("name") or "", "arguments": args or "{}"},
                    }],
                },
                "finish_reason": None,
            }],
        })
    chunks.append({
        **base,
        "choices": [{
            "index": 0,
            "delta": {},
            "finish_reason": "tool_calls" if result.get("tool_calls") else "stop",
        }],
        "usage": _usage(result),
        **({"approvals": result.get("approvals")} if result.get("approvals") else {}),
    })
    return chunks
