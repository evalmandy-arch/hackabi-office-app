"""Allow multiple OpenAI-compatible Flow providers with their own keys/base URLs.

Upstream Flow names every Flow Provider after its canonical LiteLLM provider id,
so only one `custom_openai` (or `litellm_proxy`) provider can exist. This patch
keeps the canonical provider *type* while giving each repeated custom endpoint
its own Flow Provider document (`custom_openai_2`, ...), and makes Flow Model
credential resolution and model creation use the linked provider document
rather than re-deriving the canonical name and losing the per-endpoint key.

Idempotent; fails loudly when an upstream anchor has drifted.
"""
from __future__ import annotations

import sys
from pathlib import Path

BENCH = Path(sys.argv[1] if len(sys.argv) > 1 else "/home/frappe/frappe-bench")
FLOW = BENCH / "apps/frappe/frappe/flow"


def replace(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    if new.strip() in text:
        print(f"flow-multi: already patched {path.name}")
        return
    if old not in text:
        raise SystemExit(f"flow-multi: anchor missing in {path}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    print(f"flow-multi: patched {path.name}")


def patch_flow_provider() -> None:
    replace(
        FLOW / "doctype/flow_provider/flow_provider.py",
        """\tdef autoname(self):
\t\t# Normalize before naming so the docname is the canonical lowercase provider,
\t\t# matching what litellm.get_llm_provider returns for credential lookup.
\t\tself.provider = (self.provider or "").strip().lower()
\t\tself.name = self.provider
""",
        """\tdef autoname(self):
\t\t# Normalize before naming so the docname is the canonical lowercase provider,
\t\t# matching what litellm.get_llm_provider returns for credential lookup.
\t\tself.provider = (self.provider or "").strip().lower()
\t\tif self.name and not self.is_new():
\t\t\treturn
\t\tbase = self.provider
\t\tif base in ("custom_openai", "litellm_proxy"):
\t\t\t# Home Office: allow several OpenAI-compatible endpoints, each with its
\t\t\t# own key and Base URL, while keeping the canonical provider type.
\t\t\tname = base
\t\t\tn = 2
\t\t\twhile frappe.db.exists("Flow Provider", name):
\t\t\t\tname = f"{base}_{n}"
\t\t\t\tn += 1
\t\t\tself.name = name
\t\telse:
\t\t\tself.name = base
""",
    )
    provider = FLOW / "doctype/flow_provider/flow_provider.py"
    sync = """\tdef _sync_autoname_field(self):
\t\t# Home Office: repeated custom endpoints have a suffixed docname, but the
\t\t# `provider` field must stay canonical for LiteLLM credential lookup.
\t\tbase = (self.provider or "").strip().lower()
\t\tif base and (self.name or "").startswith(f"{base}_"):
\t\t\treturn
\t\tsuper()._sync_autoname_field()
"""
    text = provider.read_text(encoding="utf-8")
    if sync.strip() in text:
        print("flow-multi: already patched _sync_autoname_field")
        return
    anchor = "\n\tdef validate(self):"
    if anchor not in text:
        raise SystemExit(f"flow-multi: anchor missing in {provider}")
    provider.write_text(text.replace(anchor, "\n" + sync + anchor, 1), encoding="utf-8")
    print("flow-multi: patched _sync_autoname_field")


def patch_resolve_credentials() -> None:
    replace(
        FLOW / "lib/model.py",
        """\ttry:
\t\timport litellm

\t\tprovider = litellm.get_llm_provider(model_id)[1]
\texcept Exception:
\t\treturn {}

\tif not provider or not frappe.db.exists("Flow Provider", provider):
\t\treturn {}

\tdoc = frappe.get_doc("Flow Provider", provider)
""",
        """\tif provider and frappe.db.exists("Flow Provider", provider):
\t\tresolved = provider
\telse:
\t\ttry:
\t\t\timport litellm

\t\t\tresolved = litellm.get_llm_provider(model_id)[1]
\t\texcept Exception:
\t\t\treturn {}

\tif not resolved or not frappe.db.exists("Flow Provider", resolved):
\t\treturn {}

\tdoc = frappe.get_doc("Flow Provider", resolved)
""",
    )


def patch_flow_model() -> None:
    replace(
        FLOW / "doctype/flow_model/flow_model.py",
        """\t\tif not self.provider:
\t\t\treturn
\t\tprefix = f"{self.provider}/"
\t\tif self.model_id and not self.model_id.startswith(prefix):
\t\t\tself.model_id = prefix + self.model_id
""",
        """\t\tif not self.provider:
\t\t\treturn
\t\tcanonical = frappe.db.get_value("Flow Provider", self.provider, "provider") or self.provider
\t\tprefix = f"{canonical}/"
\t\tmodel = self.model_id or ""
\t\tfor consumed in (f"{self.provider}/", prefix):
\t\t\tif model.startswith(consumed):
\t\t\t\tmodel = model.partition("/")[2]
\t\t\t\tbreak
\t\tself.model_id = prefix + model
""",
    )


def patch_setup() -> None:
    setup = FLOW / "api/setup.py"
    replace(
        setup,
        """\tif provider in ("custom_openai", "litellm_proxy"):
\t\treturn urlparse(base_url).netloc if base_url else _("OpenAI-compatible endpoint")
""",
        """\tif provider.startswith(("custom_openai", "litellm_proxy")):
\t\treturn urlparse(base_url).netloc if base_url else _("OpenAI-compatible endpoint")
""",
    )
    replace(
        setup,
        """\tmodel = model_id.strip().removeprefix(f"{provider}/")
\tservice = frappe.get_doc("Flow Provider", provider)
\tservice.check_permission("read")
\tapi_key, base_url = service.get_password("api_key", raise_exception=False), service.base_url
\tif provider == SITE_PROVIDER:  # Grove's key and gateway are in site config
\t\tcredentials = site_credentials()
\t\tapi_key, base_url = credentials["api_key"], credentials["base_url"]
\targs = (f"{provider}/{model}", api_key, base_url)
""",
        """\tmodel = model_id.strip()
\tservice = frappe.get_doc("Flow Provider", provider)
\tcanonical = service.provider or provider
\tfor consumed in (f"{provider}/", f"{canonical}/"):
\t\tif model.startswith(consumed):
\t\t\tmodel = model[len(consumed) :]
\t\t\tbreak
\tservice.check_permission("read")
\tapi_key, base_url = service.get_password("api_key", raise_exception=False), service.base_url
\tif provider == SITE_PROVIDER:  # Grove's key and gateway are in site config
\t\tcredentials = site_credentials()
\t\tapi_key, base_url = credentials["api_key"], credentials["base_url"]
\targs = (f"{canonical}/{model}", api_key, base_url)
""",
    )
    replace(
        setup,
        """def _save_model(provider: str, model: str, embedding: bool = False) -> str:
\t\"\"\"The Flow Model for `model`, saved once: a second connection keeps the first one's.\"\"\"
\tmodel_id = f"{provider}/{model}"
\tif name := frappe.db.get_value("Flow Model", {"model_id": model_id}):
\t\tfrappe.has_permission("Flow Model", "write", doc=name, throw=True)
\t\tfrappe.get_doc("Flow Model", name).db_set({"enabled": 1, "embedding": embedding})
\t\treturn name
\ttitle = _title(model)
\tif frappe.db.exists("Flow Model", title):
\t\ttitle = f"{title} ({_label(provider)})"
\tdoc = frappe.new_doc(
\t\t"Flow Model", title=title, provider=provider, model_id=model, enabled=1, embedding=embedding
\t)
\tdoc.insert()
\treturn doc.name
""",
        """def _save_model(provider: str, model: str, embedding: bool = False) -> str:
\t\"\"\"The Flow Model for `model`, saved once per linked provider.\"\"\"
\tservice = frappe.get_doc("Flow Provider", provider)
\tcanonical = service.provider or provider
\tmodel_id = f"{canonical}/{model}"
\tif name := frappe.db.get_value("Flow Model", {"provider": provider, "model_id": model_id}):
\t\tfrappe.has_permission("Flow Model", "write", doc=name, throw=True)
\t\tfrappe.get_doc("Flow Model", name).db_set({"enabled": 1, "embedding": embedding})
\t\treturn name
\ttitle = _title(model)
\tif frappe.db.exists("Flow Model", title):
\t\ttitle = f"{title} ({_label(provider, service.base_url)})"
\tdoc = frappe.new_doc(
\t\t"Flow Model", title=title, provider=provider, model_id=model_id, enabled=1, embedding=embedding
\t)
\tdoc.insert()
\treturn doc.name
""",
    )


def patch_provider_json() -> None:
    path = FLOW / "doctype/flow_provider/flow_provider.json"
    text = path.read_text(encoding="utf-8")
    if '"unique": 0' in text:
        print("flow-multi: already patched flow_provider.json")
        return
    if '"unique": 1' not in text:
        raise SystemExit(f"flow-multi: anchor missing in {path}")
    path.write_text(text.replace('"unique": 1', '"unique": 0', 1), encoding="utf-8")
    print("flow-multi: patched flow_provider.json")


def main() -> None:
    patch_flow_provider()
    patch_provider_json()
    patch_resolve_credentials()
    patch_flow_model()
    patch_setup()
    print("flow-multi: complete")


if __name__ == "__main__":
    main()
