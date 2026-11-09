"""Forms: a Google-Forms-style builder and public collector.

Three real things:

  * an **Office Form** record holds the design: title, description, theme,
    cover image and an ordered list of fields (JSON, so a new field type never
    needs a schema change);
  * the same design makes a real **fillable PDF** (AcroForm fields) stored in an
    ordinary Drive folder, so it can be printed or filled in any PDF reader;
  * an **Office Form Submission** record holds each response, including the
    files and pictures people upload.

Sharing: a public form has a slug and is served at /f/<slug> to anyone, with no
account. Submissions from the public are stored the same way as internal ones,
marked as coming from a guest.
"""

import json
import os
import re
from pathlib import Path

import frappe
from frappe import _
from frappe.utils import get_fullname, now_datetime

FORM = "Office Form"
SUBMISSION = "Office Form Submission"
FORM_FOLDER = "Forms"
UPLOAD_FOLDER = "Form uploads"

FIELD_TYPES = {
	"text": "Short answer",
	"textarea": "Long answer",
	"radio": "Multiple choice",
	"checkboxes": "Checkboxes",
	"select": "Dropdown",
	"scale": "Linear scale",
	"number": "Number",
	"date": "Date",
	"time": "Time",
	"email": "Email",
	"phone": "Phone",
	"signature": "Signature",
	"file": "File upload",
	"image": "Picture",
	"heading": "Section heading",
	"paragraph": "Instructions",
}
LAYOUT_TYPES = ("heading", "paragraph", "image")

_READY = False


# --------------------------------------------------------------------------- #
# Schema
# --------------------------------------------------------------------------- #

FORM_FIELDS = [
	("title", "Title", "Data", {"reqd": 1, "in_list_view": 1}),
	("description", "Description", "Small Text", {}),
	("fields_json", "Fields", "Long Text", {}),
	("published", "Published", "Check", {"default": "1"}),
	("is_public", "Public", "Check", {"default": "0", "in_list_view": 1}),
	("slug", "Public link", "Data", {"unique": 1, "read_only": 1}),
	("cover_image", "Cover image", "Data", {}),
	("logo_image", "Logo", "Data", {}),
	("background_color", "Background colour", "Data", {"default": "#f6f7fb"}),
	("background_image", "Background image", "Data", {}),
	("theme_color", "Theme colour", "Data", {"default": "#001F54"}),
	("welcome_message", "Welcome message", "Small Text", {}),
	("confirmation_message", "Message after sending", "Small Text", {}),
	("collect_email", "Ask for email", "Check", {"default": "0"}),
	("collect_name", "Ask for name", "Check", {"default": "0"}),
	("folder", "Folder", "Link", {"options": "File", "read_only": 1}),
	("pdf_file", "PDF", "Data", {"read_only": 1}),
	("pdf_name", "PDF File", "Data", {"read_only": 1}),
	("submissions", "Responses", "Int", {"default": "0", "read_only": 1}),
]

SUBMISSION_FIELDS = [
	("form", "Form", "Link", {"options": FORM, "reqd": 1}),
	("form_title", "Form title", "Data", {"in_list_view": 1}),
	("submitted_by", "Submitted by", "Link", {"options": "User", "in_list_view": 1}),
	("submitter_name", "Name given", "Data", {}),
	("submitter_email", "Email given", "Data", {}),
	("source", "Source", "Data", {"default": "In the app", "in_list_view": 1}),
	("data_json", "Answers", "Long Text", {}),
	("attachment", "Attachment", "Data", {}),
	("pdf_file", "PDF", "Data", {}),
	("pdf_name", "PDF File", "Data", {}),
	("status", "Status", "Data", {"default": "Submitted", "in_list_view": 1}),
]


def _field_specs(specs):
	return [
		{
			"fieldname": name,
			"label": label,
			"fieldtype": fieldtype,
			"in_list_view": 0,
			**options,
		}
		for name, label, fieldtype, options in specs
	]


def _ensure_doctype() -> None:
	global _READY
	if _READY:
		return

	if not frappe.db.exists("DocType", FORM):
		frappe.get_doc(
			{
				"doctype": "DocType",
				"name": FORM,
				"module": "Suite Core",
				"custom": 1,
				"autoname": "hash",
				"naming_rule": "Random",
				"track_changes": 1,
				"sort_field": "modified",
				"sort_order": "DESC",
				"index_web_pages_for_search": 0,
				"fields": _field_specs(FORM_FIELDS),
				"permissions": [
					{"role": "System Manager", "read": 1, "write": 1, "create": 1, "delete": 1, "share": 1}
				],
			}
		).insert(ignore_permissions=True)
		frappe.db.commit()
	else:
		_add_missing_fields(FORM, FORM_FIELDS)

	if not frappe.db.exists("DocType", SUBMISSION):
		frappe.get_doc(
			{
				"doctype": "DocType",
				"name": SUBMISSION,
				"module": "Suite Core",
				"custom": 1,
				"autoname": "hash",
				"naming_rule": "Random",
				"track_changes": 1,
				"sort_field": "creation",
				"sort_order": "DESC",
				"index_web_pages_for_search": 0,
				"fields": _field_specs(SUBMISSION_FIELDS),
				"permissions": [
					{"role": "System Manager", "read": 1, "write": 1, "create": 1, "delete": 1, "share": 1}
				],
			}
		).insert(ignore_permissions=True)
		frappe.db.commit()
	else:
		_add_missing_fields(SUBMISSION, SUBMISSION_FIELDS)

	_READY = True


def _add_missing_fields(doctype, specs):
	"""An existing install gains new columns without losing its rows."""
	doc = frappe.get_doc("DocType", doctype)
	existing = {row.fieldname for row in doc.fields}
	changed = False
	for field in _field_specs(specs):
		if field["fieldname"] in existing:
			continue
		doc.append("fields", field)
		changed = True
	if changed:
		doc.save(ignore_permissions=True)
		frappe.db.commit()


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #

def _clean_fields(raw):
	"""Normalise a design sent by the builder into the list we store."""
	if isinstance(raw, str):
		try:
			raw = json.loads(raw or "[]")
		except ValueError:
			frappe.throw(_("Those fields were not sent correctly."), frappe.ValidationError)
	if not isinstance(raw, list):
		frappe.throw(_("Those fields were not sent correctly."), frappe.ValidationError)

	seen = set()
	clean = []
	page = 1
	for index, item in enumerate(raw):
		if not isinstance(item, dict):
			continue
		if item.get("new_page") and index > 0:
			page += 1
		fieldtype = str(item.get("type") or "text").strip()
		if fieldtype not in FIELD_TYPES:
			fieldtype = "text"
		label = str(item.get("label") or "").strip()
		if not label:
			label = FIELD_TYPES[fieldtype] if fieldtype in LAYOUT_TYPES else f"Field {index + 1}"
		key = str(item.get("key") or "").strip()
		if not key or key in seen:
			key = f"f{index + 1}"
		while key in seen:
			key = key + "_"
		seen.add(key)

		options = item.get("options") or []
		if isinstance(options, str):
			options = [row.strip() for row in options.split("\n")]
		options = [str(row).strip() for row in options if str(row).strip()][:60]

		row = {
			"key": key,
			"label": label[:200],
			"type": fieldtype,
			"required": 1
			if item.get("required") and fieldtype not in LAYOUT_TYPES
			else 0,
			"options": options,
			"help": str(item.get("help") or "").strip()[:300],
			"page": page,
		}

		if fieldtype == "image":
			row["image"] = str(item.get("image") or "").strip()[:500]
			row["caption"] = str(item.get("caption") or "").strip()[:300]
			row["width"] = "full" if item.get("width") != "half" else "half"
		if fieldtype == "scale":
			try:
				row["min"] = max(0, min(1, int(item.get("min", 1))))
				row["max"] = max(2, min(10, int(item.get("max", 5))))
			except (TypeError, ValueError):
				row["min"], row["max"] = 1, 5
			row["min_label"] = str(item.get("min_label") or "").strip()[:80]
			row["max_label"] = str(item.get("max_label") or "").strip()[:80]
		clean.append(row)
	return clean


def _form(name, permission="read"):
	_ensure_doctype()
	doc = frappe.get_doc(FORM, name)
	if permission == "write" and not _can_edit(doc):
		frappe.throw(_("You cannot change this form."), frappe.PermissionError)
	return doc


def _can_edit(doc):
	user = frappe.session.user
	return (
		user == doc.owner
		or user == "Administrator"
		or "System Manager" in frappe.get_roles(user)
	)


def _drop_file(name):
	"""Remove a File row and its bytes; missing files are not an error."""
	try:
		if name and frappe.db.exists("File", name):
			frappe.delete_doc("File", name, ignore_permissions=True, force=True)
			frappe.db.commit()
	except Exception:
		frappe.log_error(frappe.get_traceback(), "Office Form PDF cleanup")


def _current_pdf_name(doc):
	"""The PDF filed under the form's own title, from an older build."""
	try:
		return frappe.db.get_value(
			"File",
			{"folder": doc.folder, "file_name": f"{doc.title}.pdf", "is_folder": 0},
			"name",
		)
	except Exception:
		return None


def _form_folder():
	"""One Drive folder called 'Forms', created on first use."""
	from suite.drive.api.files import create_folder
	from suite.drive.utils import get_user_folder

	root = get_user_folder()
	existing = frappe.db.get_value(
		"File",
		{"folder": root.name, "file_name": FORM_FOLDER, "is_folder": 1},
		"name",
	)
	if existing:
		return existing
	folder = create_folder(FORM_FOLDER, root.name)
	frappe.db.commit()
	return folder.name if hasattr(folder, "name") else folder


def _upload_folder():
	"""Where public pictures and files are kept: 'Form uploads' in Drive."""
	from suite.drive.api.files import create_folder
	from suite.drive.utils import get_user_folder

	root = get_user_folder()
	existing = frappe.db.get_value(
		"File",
		{"folder": root.name, "file_name": UPLOAD_FOLDER, "is_folder": 1},
		"name",
	)
	if existing:
		return existing
	folder = create_folder(UPLOAD_FOLDER, root.name)
	frappe.db.commit()
	return folder.name if hasattr(folder, "name") else folder


def _run_as(owner, action):
	"""Do the work as the form's owner.

	A visitor has no account, so Drive has no folder for them and no permission
	o write into one. Uploads and answers belong to whoever owns the form.
	"""
	previous = frappe.session.user
	if previous != "Guest":
		return action()
	frappe.set_user(owner)
	try:
		return action()
	finally:
		frappe.set_user(previous)


def _slugify(value):
	text = re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")
	return (text or "form")[:60]


def _unique_slug(title):
	base = _slugify(title)
	candidate = base
	index = 2
	while frappe.db.exists(FORM, {"slug": candidate}):
		candidate = f"{base}-{index}"
		index += 1
	return candidate


def _store_blob(content, file_name, parent, mime="application/octet-stream"):
	"""Write bytes into a Drive folder as a real File."""
	from suite.drive.utils import create_drive_file, get_file_type, get_new_file_name, update_file_size
	from suite.drive.utils.files import FileManager

	manager = FileManager()
	file_name = get_new_file_name(file_name, parent)
	# Same filesystem as private/files: the storage layer moves with os.rename.
	tmp_dir = Path(frappe.get_site_path("private", "files", ".form-tmp"))
	tmp_dir.mkdir(parents=True, exist_ok=True)
	tmp_path = tmp_dir / file_name
	tmp_path.write_bytes(content)

	drive_file = None
	try:
		drive_file = create_drive_file(
			file_name,
			parent,
			get_file_type(mime),
			lambda file: "/" + str(manager.get_disk_path(file, 0)),
			mime,
			len(content),
		)
		manager.upload_file(tmp_path, drive_file, True)
	except Exception:
		tmp_path.unlink(missing_ok=True)
		try:
			if drive_file:
				frappe.delete_doc("File", drive_file.name, ignore_permissions=True, force=True)
		except Exception:
			pass
		raise
	tmp_path.unlink(missing_ok=True)
	try:
		update_file_size(parent, len(content))
	except Exception:
		pass
	drive_file.reload()
	frappe.db.commit()
	return drive_file


# --------------------------------------------------------------------------- #
# PDF layout
# --------------------------------------------------------------------------- #

def _local_image(url):
	"""Turn a /private/files/... URL into a path reportlab can read."""
	url = str(url or "").strip()
	if not url:
		return None
	for prefix in ("/private/files/", "/files/"):
		if url.startswith(prefix):
			path = frappe.get_site_path(
				"private" if prefix.startswith("/private") else "public",
				"files",
				url[len(prefix) :],
			)
			return path if os.path.exists(path) else None
	return None


def _pdf_bytes(title, description, fields, values=None, form=None):
	"""A4 form: text, pictures and real AcroForm fields."""
	try:
		from reportlab.lib.colors import HexColor
		from reportlab.lib.pagesizes import A4
		from reportlab.lib.units import mm
		from reportlab.lib.utils import ImageReader, simpleSplit
		from reportlab.pdfgen import canvas
	except ImportError:
		frappe.throw(
			_("The PDF tools are not installed on the server. Ask an administrator to rebuild the backend image."),
			frappe.ValidationError,
		)

	from io import BytesIO

	values = values or {}
	theme = str((form or {}).get("theme_color") if form else "") or "#001F54"
	try:
		accent = HexColor(theme)
	except Exception:
		accent = HexColor("#001F54")

	buffer = BytesIO()
	page_width, page_height = A4
	left = 18 * mm
	right = page_width - 18 * mm
	width = right - left
	top = page_height - 20 * mm
	bottom = 20 * mm

	pdf = canvas.Canvas(buffer, pagesize=A4)
	pdf.setTitle(title or "Form")

	ink = HexColor("#1f2937")
	soft = HexColor("#6b7280")
	line = HexColor("#d1d5db")

	def wrap(text, font, size, box=width):
		return simpleSplit(str(text or ""), font, size, box - 8)

	y = top

	def ensure(height):
		nonlocal y
		if y - height < bottom:
			pdf.showPage()
			y = top

	# Colour band, so a printed form is recognisable at a glance.
	pdf.setFillColor(accent)
	pdf.rect(0, page_height - 8 * mm, page_width, 8 * mm, fill=1, stroke=0)

	logo = _local_image((form or {}).get("logo_image") if form else "")
	if logo:
		try:
			pdf.drawImage(ImageReader(logo), left, y - 14 * mm, width=22 * mm, height=14 * mm, preserveAspectRatio=True, mask="auto")
			y -= 17 * mm
		except Exception:
			pass

	pdf.setFillColor(ink)
	pdf.setFont("Helvetica-Bold", 17)
	for row in wrap(title or "Form", "Helvetica-Bold", 17):
		ensure(9 * mm)
		pdf.drawString(left, y, row)
		y -= 7.5 * mm

	if description:
		pdf.setFont("Helvetica", 9.5)
		pdf.setFillColor(soft)
		for row in wrap(description, "Helvetica", 9.5):
			ensure(6 * mm)
			pdf.drawString(left, y, row)
			y -= 5 * mm
	y -= 3 * mm

	current_page = 1
	for field in fields:
		page_no = int(field.get("page") or 1)
		if page_no > current_page:
			pdf.setFont("Helvetica", 7)
			pdf.setFillColor(soft)
			pdf.drawString(left, 12 * mm, (title or "Form") + " · " + now_datetime().strftime("%d %b %Y"))
			pdf.drawRightString(right, 12 * mm, "Page %d" % pdf.getPageNumber())
			pdf.showPage()
			y = top
			# Colour band on every new page so printed multi-page forms match.
			pdf.setFillColor(accent)
			pdf.rect(0, page_height - 8 * mm, page_width, 8 * mm, fill=1, stroke=0)
			current_page = page_no
		fieldtype = field.get("type")
		label = field.get("label") or ""
		key = field.get("key") or ""
		value = values.get(key, "")
		help_text = field.get("help") or ""

		if fieldtype == "heading":
			ensure(14 * mm)
			y -= 4 * mm
			pdf.setFillColor(ink)
			pdf.setFont("Helvetica-Bold", 12)
			for row in wrap(label, "Helvetica-Bold", 12):
				ensure(7 * mm)
				pdf.drawString(left, y, row)
				y -= 6 * mm
			pdf.setStrokeColor(accent)
			pdf.line(left, y + 2 * mm, right, y + 2 * mm)
			y -= 3 * mm
			continue

		if fieldtype == "paragraph":
			pdf.setFillColor(soft)
			pdf.setFont("Helvetica", 9.5)
			for row in wrap(label, "Helvetica", 9.5):
				ensure(5.5 * mm)
				pdf.drawString(left, y, row)
				y -= 5 * mm
			y -= 2 * mm
			continue

		if fieldtype == "image":
			image = _local_image(field.get("image"))
			box_w = width if field.get("width") != "half" else width / 2
			if image:
				try:
					reader = ImageReader(image)
					img_w, img_h = reader.getSize()
					box_h = min(60 * mm, box_w * img_h / max(img_w, 1))
					ensure(box_h + 6 * mm)
					pdf.drawImage(reader, left, y - box_h, width=box_w, height=box_h, preserveAspectRatio=True, mask="auto")
					y -= box_h + 3 * mm
				except Exception:
					pass
			if field.get("caption"):
				pdf.setFillColor(soft)
				pdf.setFont("Helvetica-Oblique", 8)
				pdf.drawString(left, y, str(field.get("caption"))[:120])
				y -= 5 * mm
			y -= 2 * mm
			continue

		ensure(12 * mm)
		pdf.setFillColor(ink)
		pdf.setFont("Helvetica-Bold", 9)
		star = " *" if field.get("required") else ""
		pdf.drawString(left, y, label[:110] + star)
		y -= 5 * mm

		if help_text:
			pdf.setFillColor(soft)
			pdf.setFont("Helvetica-Oblique", 7.5)
			for row in wrap(help_text, "Helvetica-Oblique", 7.5, width * 0.8):
				ensure(4.5 * mm)
				pdf.drawString(left, y, row)
				y -= 4 * mm

		if fieldtype in ("radio", "checkboxes"):
			options = [str(row) for row in (field.get("options") or [])] or ["Option 1"]
			chosen = value if isinstance(value, list) else [value]
			chosen = [str(row).strip().lower() for row in chosen if str(row).strip()]
			for index, option in enumerate(options):
				ensure(7 * mm)
				if fieldtype == "radio":
					pdf.acroForm.radio(
						name=key or "radio",
						value=str(option),
						selected=str(option).strip().lower() in chosen,
						x=left,
						y=y - 1.4 * mm,
						size=3.6 * mm,
						borderColor=line,
						fillColor=HexColor("#ffffff"),
						textColor=accent,
						forceBorder=True,
					)
				else:
					pdf.acroForm.checkbox(
						name=f"{key}.{index}",
						tooltip=str(option),
						x=left,
						y=y - 1.4 * mm,
						size=3.6 * mm,
						checked=str(option).strip().lower() in chosen,
						borderColor=line,
						fillColor=HexColor("#ffffff"),
						forceBorder=True,
					)
				pdf.setFillColor(ink)
				pdf.setFont("Helvetica", 9)
				pdf.drawString(left + 6 * mm, y, str(option)[:90])
				y -= 6 * mm
			y -= 2 * mm
			continue

		if fieldtype == "scale":
			low = int(field.get("min", 1) or 1)
			high = int(field.get("max", 5) or 5)
			steps = list(range(low, high + 1))
			ensure(12 * mm)
			step_w = width / max(len(steps), 1)
			for i, step in enumerate(steps):
				x = left + i * step_w + step_w / 2 - 2 * mm
				pdf.acroForm.radio(
					name=key or "scale",
					value=str(step),
					selected=str(step) == str(value),
					x=x,
					y=y - 1.4 * mm,
					size=3.6 * mm,
					borderColor=line,
					fillColor=HexColor("#ffffff"),
					textColor=accent,
					forceBorder=True,
				)
				pdf.setFillColor(soft)
				pdf.setFont("Helvetica", 8)
				pdf.drawCentredString(x + 2 * mm, y - 6 * mm, str(step))
			y -= 11 * mm
			if field.get("min_label") or field.get("max_label"):
				pdf.setFont("Helvetica-Oblique", 7)
				pdf.setFillColor(soft)
				pdf.drawString(left, y, str(field.get("min_label") or "")[:60])
				pdf.drawRightString(right, y, str(field.get("max_label") or "")[:60])
				y -= 4 * mm
			continue

		if fieldtype == "checkbox":
			box = 4.5 * mm
			checked = bool(value) and str(value).lower() not in ("0", "false", "no", "")
			pdf.acroForm.checkbox(
				name=key or "check",
				tooltip=label,
				x=left,
				y=y - 2 * mm,
				size=box,
				checked=checked,
				borderColor=line,
				fillColor=HexColor("#ffffff"),
				forceBorder=True,
			)
			pdf.setFillColor(ink)
			pdf.setFont("Helvetica", 9)
			pdf.drawString(left + box + 3 * mm, y, "Yes")
			y -= 8 * mm
			continue

		height = 9 * mm
		if fieldtype == "textarea":
			height = 26 * mm
		elif fieldtype == "signature":
			height = 16 * mm
		elif fieldtype == "file":
			height = 12 * mm

		ensure(height + 4 * mm)
		fill = HexColor("#ffffff") if fieldtype != "file" else HexColor("#f9fafb")
		tooltip = _("Attach the file in the app") if fieldtype == "file" else label

		if fieldtype == "select":
			options = [str(row) for row in (field.get("options") or [])] or [" "]
			pdf.acroForm.choice(
				name=key or "choice",
				tooltip=tooltip,
				options=options,
				x=left,
				y=y - height + 4 * mm,
				width=width,
				height=height,
				borderColor=line,
				fillColor=fill,
				textColor=ink,
				borderWidth=0.7,
				forceBorder=True,
				value=str(value or options[0]),
			)
		else:
			flags = "multiline" if fieldtype == "textarea" else ""
			pdf.acroForm.textfield(
				name=key or "text",
				tooltip=tooltip,
				x=left,
				y=y - height + 4 * mm,
				width=width,
				height=height,
				borderColor=line,
				fillColor=fill,
				textColor=ink,
				borderWidth=0.7,
				forceBorder=True,
				value=str(value or ""),
				fontName="Helvetica",
				fontSize=9,
				fieldFlags=flags,
			)

		if fieldtype == "file":
			pdf.setFillColor(soft)
			pdf.setFont("Helvetica-Oblique", 7.5)
			pdf.drawString(
				left + 2 * mm,
				y - height + 7 * mm,
				_("File: %s") % (value or _("attach in the app")),
			)

		y -= height + 5 * mm

	pdf.setFont("Helvetica", 7)
	pdf.setFillColor(soft)
	pdf.drawString(left, 12 * mm, (title or "Form") + " · " + now_datetime().strftime("%d %b %Y"))
	pdf.drawRightString(right, 12 * mm, "Page %d" % pdf.getPageNumber())

	pdf.showPage()
	pdf.save()
	return buffer.getvalue()


def _settings(doc):
	return {
		"is_public": bool(doc.is_public),
		"slug": doc.slug or "",
		"cover_image": doc.cover_image or "",
		"logo_image": doc.logo_image or "",
		"background_color": doc.background_color or "#f6f7fb",
		"background_image": doc.background_image or "",
		"theme_color": doc.theme_color or "#001F54",
		"welcome_message": doc.welcome_message or "",
		"confirmation_message": doc.confirmation_message
		or _("Thank you — your answer has been saved."),
		"collect_email": bool(doc.collect_email),
		"collect_name": bool(doc.collect_name),
	}


# --------------------------------------------------------------------------- #
# API
# --------------------------------------------------------------------------- #

@frappe.whitelist()
def list_forms():
	"""Every form the caller may fill in, newest first."""
	_ensure_doctype()
	rows = frappe.get_all(
		FORM,
		filters={"published": 1},
		fields=[
			"name",
			"title",
			"description",
			"fields_json",
			"submissions",
			"modified",
			"owner",
			"pdf_file",
			"cover_image",
			"is_public",
			"slug",
		],
		order_by="modified desc",
		limit=200,
		ignore_permissions=True,
	)
	out = []
	for row in rows:
		try:
			count = len(json.loads(row.fields_json or "[]"))
		except ValueError:
			count = 0
		out.append(
			{
				"name": row.name,
				"title": row.title,
				"description": row.description or "",
				"field_count": count,
				"submissions": row.submissions or 0,
				"modified": row.modified,
				"pdf_file": row.pdf_file or "",
				"cover_image": _guest_image_url(row.cover_image or ""),
				"is_public": bool(row.is_public),
				"slug": row.slug or "",
				"can_edit": row.owner == frappe.session.user
				or frappe.session.user == "Administrator"
				or "System Manager" in frappe.get_roles(frappe.session.user),
				"owner_name": get_fullname(row.owner),
			}
		)
	return out


@frappe.whitelist()
def get_form(name):
	doc = _form(name)
	try:
		fields = json.loads(doc.fields_json or "[]")
	except ValueError:
		fields = []
	out = {
		"name": doc.name,
		"title": doc.title,
		"description": doc.description or "",
		"fields": fields,
		"published": bool(doc.published),
		"pdf_file": doc.pdf_file or "",
		"submissions": doc.submissions or 0,
		"can_edit": _can_edit(doc),
		"owner_name": get_fullname(doc.owner),
		"public_url": _public_url(doc),
	}
	out.update(_settings(doc))
	# The same pictures the public page shows are shown in the internal form
	# view. They live under /private/files, which Frappe only serves to someone
	# who may read the File row - so an employee filling in a form owned by
	# somebody else got a broken cover. Route them through public_image, which
	# allows a signed-in caller for any form picture.
	for key in ("cover_image", "logo_image", "background_image"):
		out[key] = _guest_image_url(out.get(key))
	for field in out["fields"]:
		if field.get("type") == "image":
			field["image"] = _guest_image_url(field.get("image"))
	return out


def _public_url(doc):
	slug = doc.slug or ""
	if not slug:
		return ""
	host = frappe.utils.get_url().rstrip("/")
	return f"{host}/f/{slug}"


@frappe.whitelist()
def save_form(name=None, title=None, description=None, fields=None, settings=None):
	"""Create or update a design. Returns the saved form plus its PDF URL."""
	_ensure_doctype()
	title = (title or "").strip()
	if not title:
		frappe.throw(_("Give the form a title."), frappe.ValidationError)
	clean = _clean_fields(fields)
	if not any(row["type"] not in LAYOUT_TYPES for row in clean):
		frappe.throw(_("Add at least one field people can fill in."), frappe.ValidationError)

	if isinstance(settings, str):
		try:
			settings = json.loads(settings or "{}")
		except ValueError:
			settings = {}
	settings = settings or {}

	if name:
		doc = _form(name, "write")
		if doc.title != title and not doc.slug:
			doc.slug = _unique_slug(title)
	else:
		doc = frappe.new_doc(FORM)
		doc.folder = _form_folder()
		doc.slug = _unique_slug(title)

	doc.title = title[:140]
	doc.description = (description or "").strip()[:2000]
	doc.fields_json = json.dumps(clean)
	doc.published = 1

	if "is_public" in settings:
		doc.is_public = 1 if settings.get("is_public") else 0
	for key in (
		"cover_image",
		"logo_image",
		"background_image",
		"background_color",
		"theme_color",
		"welcome_message",
		"confirmation_message",
	):
		if key in settings:
			setattr(doc, key, str(settings.get(key) or "")[:500])
	for key in ("collect_email", "collect_name"):
		if key in settings:
			setattr(doc, key, 1 if settings.get(key) else 0)

	if not doc.folder:
		doc.folder = _form_folder()
	if not doc.slug:
		doc.slug = _unique_slug(title)
	doc.save(ignore_permissions=True)
	frappe.db.commit()

	# A fresh copy of the fillable PDF every time the design changes.
	url, file_name = "", ""
	try:
		content = _pdf_bytes(
			doc.title,
			doc.description,
			clean,
			form={"theme_color": doc.theme_color, "logo_image": doc.logo_image},
		)
		old_pdf = doc.pdf_name or _current_pdf_name(doc)
		if old_pdf:
			_drop_file(old_pdf)
		stored = _store_blob(content, f"{doc.title}.pdf", doc.folder, "application/pdf")
		url, file_name = stored.file_url or "", stored.name
		doc.db_set({"pdf_file": url, "pdf_name": file_name}, update_modified=False)
		frappe.db.commit()
	except Exception:
		frappe.log_error(frappe.get_traceback(), "Office Form PDF")

	return {
		"name": doc.name,
		"title": doc.title,
		"pdf_file": url,
		"public_url": _public_url(doc),
		"fields": clean,
		"message": _("Form saved.") if url else _("Form saved, but the PDF could not be built."),
	}


@frappe.whitelist()
def delete_form(name):
	doc = _form(name, "write")
	frappe.delete_doc(FORM, doc.name, ignore_permissions=True, force=True)
	frappe.db.commit()
	return {"ok": True}


@frappe.whitelist()
def make_pdf(name):
	doc = _form(name, "write")
	try:
		fields = json.loads(doc.fields_json or "[]")
	except ValueError:
		fields = []
	doc.folder = doc.folder or _form_folder()
	content = _pdf_bytes(
		doc.title,
		doc.description,
		fields,
		form={"theme_color": doc.theme_color, "logo_image": doc.logo_image},
	)
	if doc.pdf_name:
		_drop_file(doc.pdf_name)
	stored = _store_blob(content, f"{doc.title}.pdf", doc.folder, "application/pdf")
	doc.db_set({"pdf_file": stored.file_url or "", "pdf_name": stored.name}, update_modified=False)
	frappe.db.commit()
	return {"pdf_file": stored.file_url or ""}


@frappe.whitelist()
def upload_image(name=None):
	"""Save a picture for a form (cover, logo or a picture element)."""
	_ensure_doctype()
	file = frappe.request.files.get("file")
	if not file:
		frappe.throw(_("No picture was sent."), frappe.ValidationError)
	content = file.stream.read()
	if len(content) > 10 * 1024 * 1024:
		frappe.throw(_("That picture is larger than 10 MB."), frappe.ValidationError)

	mime = file.mimetype or ""
	if not mime.startswith("image/"):
		frappe.throw(_("That is not a picture."), frappe.ValidationError)

	parent = _upload_folder()
	stored = _store_blob(content, file.filename or "picture.png", parent, mime)
	return {"file_url": stored.file_url or "", "name": stored.name}


@frappe.whitelist(allow_guest=True)
def public_form(slug):
	"""The design of a public form, for anyone with the link."""
	_ensure_doctype()
	doc = frappe.db.get_value(FORM, {"slug": slug, "is_public": 1}, "name")
	if not doc:
		frappe.throw(_("This form is not available."), frappe.DoesNotExistError)
	doc = frappe.get_doc(FORM, doc)
	try:
		fields = json.loads(doc.fields_json or "[]")
	except ValueError:
		fields = []
	out = {
		"name": doc.name,
		"title": doc.title,
		"description": doc.description or "",
		"fields": fields,
	}
	out.update(_settings(doc))
	out["confirmation_message"] = doc.confirmation_message or _(
		"Thank you — your answer has been saved."
	)
	# Pictures on a public page must load without an account.
	for key in ("cover_image", "logo_image", "background_image"):
		out[key] = _guest_image_url(out.get(key))
	for field in out["fields"]:
		if field.get("type") == "image":
			field["image"] = _guest_image_url(field.get("image"))
	return out


def _guest_image_url(url):
	"""A picture on a form loads through public_image, not /private/files.

	Files in Drive live under /private/files, which Frappe only serves to people
	who may read the File record. Neither a guest nor a colleague filling in
	somebody else's form may, so the same picture is handed out by
	`public_image` instead - public forms to anyone, all forms to a signed-in
	caller.
	"""
	try:
		from urllib.parse import quote
	except ImportError:  # pragma: no cover
		return url
	url = str(url or "").strip()
	if not url.startswith("/private/files/"):
		return url
	return "/api/method/suite.suite_core.api.office_forms.public_image?path=" + quote(
		url, safe=""
	)


def _is_form_asset(url, public_only=False):
	"""True only for a picture that some form actually shows.

	A guest may only reach pictures a *public* form shows. A signed-in user may
	reach any form's pictures: `list_forms` already hands every published form
	to them, so the decoration is not more private than the form itself.
	"""
	filters = {"is_public": 1} if public_only else {}
	rows = frappe.get_all(
		FORM,
		filters=filters,
		fields=["cover_image", "logo_image", "background_image", "fields_json"],
		limit=500,
		ignore_permissions=True,
	)
	for row in rows:
		if url in (row.cover_image, row.logo_image, row.background_image):
			return True
		if url in (row.fields_json or ""):
			return True
	return False


@frappe.whitelist(allow_guest=True)
def public_image(path=None):
	"""Serve a public form's pictures to anyone with the link."""
	_ensure_doctype()
	from urllib.parse import unquote

	url = unquote(str(path or "")).strip()
	if not url.startswith("/private/files/"):
		raise frappe.DoesNotExistError(_("That picture is not available."))

	root = os.path.realpath(frappe.get_site_path("private", "files"))
	full = os.path.realpath(os.path.join(root, url[len("/private/files/") :]))
	if not full.startswith(root + os.sep) or not os.path.isfile(full):
		raise frappe.DoesNotExistError(_("That picture is not available."))
	if not _is_form_asset(url, public_only=(frappe.session.user == "Guest")):
		raise frappe.DoesNotExistError(_("That picture is not available."))

	with open(full, "rb") as handle:
		content = handle.read()

	frappe.local.response.filename = os.path.basename(full)
	frappe.local.response.filecontent = content
	frappe.local.response.type = "download"
	frappe.local.response.display_content_as = "inline"


@frappe.whitelist(allow_guest=True)
def public_upload(slug, field=None):
	"""A picture or file attached to a public answer."""
	_ensure_doctype()
	if not frappe.db.exists(FORM, {"slug": slug, "is_public": 1}):
		frappe.throw(_("This form is not available."), frappe.DoesNotExistError)

	file = frappe.request.files.get("file")
	if not file:
		frappe.throw(_("No file was sent."), frappe.ValidationError)
	content = file.stream.read()
	if len(content) > 20 * 1024 * 1024:
		frappe.throw(_("That file is larger than 20 MB."), frappe.ValidationError)

	owner = frappe.db.get_value(FORM, {"slug": slug, "is_public": 1}, "owner")
	stored = _run_as(
		owner,
		lambda: _store_blob(
			content,
			file.filename or "upload",
			_upload_folder(),
			file.mimetype or "application/octet-stream",
		),
	)
	return {"file_url": stored.file_url or "", "name": stored.name}


def _validate_answers(fields, values, attachments=None):
	attachments = attachments or {}
	missing = []
	clean = {}
	for field in fields:
		key = field.get("key")
		value = values.get(key, "")
		if field.get("type") in LAYOUT_TYPES:
			continue
		if isinstance(value, str):
			value = value.strip()
		if field.get("type") == "file":
			if not value and attachments.get(key):
				value = attachments[key]
		if field.get("required") and not value:
			missing.append(field.get("label") or key)
		clean[key] = value
	if missing:
		frappe.throw(_("Please answer: {0}").format(", ".join(missing)), frappe.ValidationError)
	return clean


def _store_submission(doc, fields, values, attachment=None, email=None, name=None, source="In the app"):
	clean = _validate_answers(fields, values, {"attachment": attachment})
	guest = frappe.session.user == "Guest"

	def store():
		row = frappe.new_doc(SUBMISSION)
		row.form = doc.name
		row.form_title = doc.title
		row.submitted_by = None if guest else frappe.session.user
		row.submitter_name = (name or "")[:140]
		row.submitter_email = (email or "")[:140]
		row.source = source
		row.data_json = json.dumps(clean)
		row.attachment = attachment or ""
		row.status = "Submitted"
		row.insert(ignore_permissions=True)

		pdf_url = ""
		try:
			content = _pdf_bytes(
				doc.title,
				doc.description,
				fields,
				clean,
				form={"theme_color": doc.theme_color, "logo_image": doc.logo_image},
			)
			stored = _store_blob(
				content,
				f"{doc.title} - {now_datetime().strftime('%Y-%m-%d %H%M')}.pdf",
				doc.folder or _form_folder(),
				"application/pdf",
			)
			pdf_url = stored.file_url or ""
			row.db_set({"pdf_file": pdf_url, "pdf_name": stored.name}, update_modified=False)
		except Exception:
			frappe.log_error(frappe.get_traceback(), "Office Form submission PDF")

		frappe.db.set_value(FORM, doc.name, "submissions", (doc.submissions or 0) + 1)
		frappe.db.commit()
		return row.name, pdf_url

	row_name, pdf_url = _run_as(doc.owner, store)

	return {
		"ok": True,
		"name": row_name,
		"pdf_file": pdf_url,
		"message": doc.confirmation_message or _("Thank you — your answer has been saved."),
	}


@frappe.whitelist()
def submit_form(form, data=None, attachment=None):
	"""Store one response from someone signed in."""
	doc = _form(form)
	try:
		values = json.loads(data or "{}") if isinstance(data, str) else dict(data or {})
	except ValueError:
		frappe.throw(_("Those answers were not sent correctly."), frappe.ValidationError)
	try:
		fields = json.loads(doc.fields_json or "[]")
	except ValueError:
		fields = []
	return _store_submission(doc, fields, values, attachment=attachment)


@frappe.whitelist(allow_guest=True)
def public_submit(slug, data=None, attachment=None, email=None, name=None, website=None):
	"""Store one response from the public. `website` is a spam trap."""
	_ensure_doctype()
	if website:
		# A bot filled the hidden field. Pretend it worked.
		return {"ok": True, "message": _("Thank you — your answer has been saved.")}

	name_of_form = frappe.db.get_value(FORM, {"slug": slug, "is_public": 1}, "name")
	if not name_of_form:
		frappe.throw(_("This form is not available."), frappe.DoesNotExistError)
	doc = frappe.get_doc(FORM, name_of_form)
	try:
		fields = json.loads(doc.fields_json or "[]")
	except ValueError:
		fields = []
	try:
		values = json.loads(data or "{}") if isinstance(data, str) else dict(data or {})
	except ValueError:
		frappe.throw(_("Those answers were not sent correctly."), frappe.ValidationError)

	return _store_submission(
		doc,
		fields,
		values,
		attachment=attachment,
		email=email,
		name=name,
		source="Public link",
	)


@frappe.whitelist()
def list_submissions(form):
	doc = _form(form)
	rows = frappe.get_all(
		SUBMISSION,
		filters={"form": doc.name},
		fields=[
			"name",
			"submitted_by",
			"submitter_name",
			"submitter_email",
			"source",
			"creation",
			"attachment",
			"pdf_file",
			"data_json",
		],
		order_by="creation desc",
		limit=300,
		ignore_permissions=True,
	)
	out = []
	for row in rows:
		try:
			answers = json.loads(row.data_json or "{}")
		except ValueError:
			answers = {}
		out.append(
			{
				"name": row.name,
				"submitted_by": row.submitted_by,
				"submitted_by_name": get_fullname(row.submitted_by) if row.submitted_by else "",
				"submitter_name": row.submitter_name or "",
				"submitter_email": row.submitter_email or "",
				"source": row.source or "",
				"creation": row.creation,
				"attachment": row.attachment or "",
				"pdf_file": row.pdf_file or "",
				"answers": answers,
			}
		)
	return out


@frappe.whitelist()
def get_submission(name):
	_ensure_doctype()
	row = frappe.get_doc(SUBMISSION, name)
	try:
		answers = json.loads(row.data_json or "{}")
	except ValueError:
		answers = {}
	doc = frappe.get_doc(FORM, row.form)
	try:
		fields = json.loads(doc.fields_json or "[]")
	except ValueError:
		fields = []
	return {
		"name": row.name,
		"form": row.form,
		"form_title": row.form_title,
		"submitted_by": row.submitted_by,
		"submitted_by_name": get_fullname(row.submitted_by) if row.submitted_by else "",
		"submitter_name": row.submitter_name or "",
		"submitter_email": row.submitter_email or "",
		"source": row.source or "",
		"creation": row.creation,
		"attachment": row.attachment or "",
		"pdf_file": row.pdf_file or "",
		"fields": fields,
		"answers": answers,
	}
