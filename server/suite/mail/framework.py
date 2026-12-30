"""Framework hooks ported from upstream frappe/suite v0.1.0 (selective port)."""

import frappe


def close_mail_clients() -> None:
	"""Close Mail HTTP pools after a background job finishes."""
	clients = getattr(frappe.local, "mail_http_clients", [])
	frappe.local.mail_http_clients = []
	for client in clients:
		client.close()
