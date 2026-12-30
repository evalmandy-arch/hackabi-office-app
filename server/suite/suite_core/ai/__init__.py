"""Central AI + MCP gateway used by every Suite editor.

No editor, browser bundle or mobile app ever holds a provider key. All model
traffic goes through the LiteLLM proxy selected in Suite AI Settings; an
optional per-user key is a fallback that is also resolved here, server-side.
"""

from . import gateway, workflows  # noqa: F401
