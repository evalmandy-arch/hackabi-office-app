"""Secret access for the tenant app (T0.5).

The control plane's SecretStore arrives in T1.2; until then the source is the
site's own config. Callers depend on this interface, never on the backend.
"""

from __future__ import annotations

from typing import Protocol

import frappe


class SecretSource(Protocol):
    def get(self, name: str) -> str | None: ...

    def set(self, name: str, value: str) -> None: ...


class SiteConfigSecretSource:
    """Site config for now: ``frappe.conf`` backed by site_config.json."""

    def get(self, name: str) -> str | None:
        return frappe.conf.get(name)

    def set(self, name: str, value: str) -> None:
        from frappe.installer import update_site_config

        update_site_config(name, value)
        frappe.conf[name] = value


def secret_source() -> SecretSource:
    return SiteConfigSecretSource()
