"""Forms: the site's published Web Forms, opened as screens in the suite app.

Frappe already has the whole feature: a Web Form is a published set of fields on
a real DocType, and submitting it creates (or updates) a real record with the
DocType's own validations and permissions. What was missing is a way to reach
one from inside the app instead of a website page.

So nothing is re-implemented here. `list_forms` reads the published Web Form
records, `form` shapes one for a phone (labels, field types, defaults, and the
user's existing entry when the form allows only one), and `submit_form` calls
Frappe's own `accept()`, which is the same code the website form posts to.
"""

import json

import frappe
from frappe import _

# Types that only lay the form out; the client draws no input for them.
LAYOUT_TYPES = {"Section Break", "Column Break", "Tab Break", "Fold"}

# Types the phone client can render. Anything else is shown as plain text, so a
# form never silently loses a field it could not draw.
RENDERABLE = {
	"Data",
	"Small Text",
	"Text",
	"Text Editor",
	"Long Text",
	"Select",
	"Date",
	"Datetime",
	"Time",
	"Int",
	"Float",
	"Currency",
	"Percent",
	"Check",
	"Link",
	"Dynamic Link",
	"Phone",
	"Email",
	"Password",
	"Attach",
	"Attach Image",
	"Table",
}


def _web_form(name: str):
	"""The Web Form, or a clear refusal."""
	if not name:
		frappe.throw(_("Which form?"), frappe.ValidationError)
	doc = frappe.get_doc("Web Form", name)
	doc.raise_if_unpublished()
	if doc.login_required and frappe.session.user == "Guest":
		frappe.throw(_("Sign in to use this form."), frappe.PermissionError)
	return doc


def _plain(html: str) -> str:
	if not html:
		return ""
	try:
		from frappe.utils import strip_html

		return strip_html(html).strip()
	except Exception:  # noqa: BLE001 - a missing helper must not hide the form
		return str(html)


def _can_open(doc) -> bool:
	"""Whether this session may at least try the form."""
	try:
		if frappe.has_permission(doc.doc_type, "create"):
			return True
		if doc.allow_edit and frappe.has_permission(doc.doc_type, "read"):
			return True
		return bool(doc.has_web_form_permission(doc.doc_type, None, "create"))
	except Exception:  # noqa: BLE001
		return False


@frappe.whitelist()
def list_forms() -> list[dict]:
	"""Published forms this user can open, alphabetical."""
	rows = frappe.get_all(
		"Web Form",
		filters={"published": 1},
		fields=[
			"name",
			"title",
			"route",
			"doc_type",
			"login_required",
			"allow_multiple",
			"allow_edit",
			"button_label",
			"introduction_text",
		],
		order_by="title asc",
		limit=100,
		ignore_permissions=True,
	)

	out = []
	for row in rows:
		doc = frappe.get_doc("Web Form", row.name)
		if not _can_open(doc):
			continue
		out.append(
			{
				"name": row.name,
				"title": row.title or row.name,
				# A form that only ever holds one record per person is an
				# "edit my entry" screen, not a "send another" screen.
				"entry_label": (
					"Submit"
					if row.allow_multiple
					else ("Update" if row.allow_edit else "Request")
				),
				"doc_type": row.doc_type,
				"description": _plain(row.introduction_text),
				"allow_multiple": bool(row.allow_multiple),
				"allow_edit": bool(row.allow_edit),
			}
		)
	return out


@frappe.whitelist()
def form(web_form: str) -> dict:
	"""One form: its fields, its defaults, and the user's entry if there is one."""
	from frappe.website.doctype.web_form.web_form import get_form_data

	doc = _web_form(web_form)
	data = get_form_data(
		doctype=doc.doc_type, docname=None, web_form_name=doc.name
	)

	existing = data.get("doc")
	values = {}
	if existing:
		for row in doc.web_form_fields:
			values[row.fieldname] = existing.get(row.fieldname)

	fields = []
	blocked = ""
	for row in doc.web_form_fields:
		if row.fieldtype in LAYOUT_TYPES:
			fields.append(
				{
					"fieldname": row.fieldname,
					"label": row.label or "",
					"fieldtype": row.fieldtype,
					"layout": True,
				}
			)
			continue
		value = values.get(row.fieldname, row.default or "")
		# A required field the form fills in itself (read-only or hidden) and
		# that has no value cannot be supplied from this screen. Say so plainly
		# instead of letting the save fail after the user has typed everything.
		if row.reqd and not blocked and (row.read_only or row.hidden) and not value:
			blocked = row.label or row.fieldname
		fields.append(
			{
				"fieldname": row.fieldname,
				"label": row.label or row.fieldname,
				"fieldtype": row.fieldtype,
				"options": row.options or "",
				"reqd": bool(row.reqd),
				"read_only": bool(row.read_only),
				"hidden": bool(row.hidden),
				"description": _plain(row.description),
				"renderable": row.fieldtype in RENDERABLE,
				"value": value,
			}
		)

	return {
		"name": doc.name,
		"title": doc.title or doc.name,
		"doc_type": doc.doc_type,
		"description": _plain(doc.introduction_text),
		"button_label": doc.button_label or _("Submit"),
		"success_message": doc.success_message or _("Thanks — that has been saved."),
		"allow_multiple": bool(doc.allow_multiple),
		"allow_edit": bool(doc.allow_edit),
		# Present when the form keeps exactly one record per user.
		"docname": getattr(existing, "name", None) if existing else None,
		"blocked": blocked,
		"has_entry": bool(existing),
		"fields": fields,
	}


@frappe.whitelist()
def submit_form(web_form: str, data) -> dict:
	"""Save the form through Frappe's own accept(), so every rule still applies."""
	from frappe.website.doctype.web_form.web_form import accept

	doc = _web_form(web_form)

	if isinstance(data, str):
		try:
			values = json.loads(data)
		except ValueError:
			frappe.throw(_("That form was not sent correctly."), frappe.ValidationError)
	else:
		values = dict(data or {})

	# Drop the layout markers the client sends back with the values.
	allowed = {row.fieldname for row in doc.web_form_fields if row.fieldtype not in LAYOUT_TYPES}
	values = {key: value for key, value in values.items() if key in allowed}

	accept(web_form=doc.name, data=json.dumps(values))
	frappe.db.commit()

	name = values.get("name")
	return {
		"ok": True,
		"doc_type": doc.doc_type,
		"name": name,
		"message": doc.success_message or _("Thanks — that has been saved."),
	}
