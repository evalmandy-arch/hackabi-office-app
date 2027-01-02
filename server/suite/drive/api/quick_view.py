"""Pure payload helper for the mobile quick-view endpoint.

Kept free of Frappe imports so the truncation contract is unit-testable without
a bench. The whitelisted endpoint lives in `suite.drive.api.unified`.
"""

from __future__ import annotations

DEFAULT_LIMIT = 60_000


def _field(doc, key: str, default=None):
    if isinstance(doc, dict):
        return doc.get(key, default)
    return getattr(doc, key, default)


def quick_view_payload(doc, text: str, limit: int = DEFAULT_LIMIT) -> dict:
    """Return a small, read-only text preview of an Office file."""
    limit = max(1, min(int(limit or DEFAULT_LIMIT), DEFAULT_LIMIT))
    body = text or ""
    return {
        "name": _field(doc, "name"),
        "file_name": _field(doc, "file_name"),
        "text": body[:limit],
        "truncated": len(body) > limit,
        "can_write": bool(_field(doc, "can_write", False)),
    }
