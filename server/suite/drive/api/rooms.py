"""Rooms: a shared Drive folder, its members, and its discussion.

A room is not a second file store. It is three real things wired together:

  * its files sit in one ordinary Drive folder, so Drive, the editors and the
    document server already understand them (and moving a file into another
    room is just a Drive move);
  * its members are the folder's Drive Permission rows, so joining a room means
    real access to the real files, and removing a member revokes that access;
  * its discussion is Comment rows on the Office Room record, so it appears in
    the normal activity trail as well.

The "Office Room" DocType is created at runtime as a Custom DocType the first
time it is needed. That keeps the room record out of the app image: the file
mounted at suite/drive/api/rooms.py is the whole feature, so a rebuild of the
image can never silently drop the rooms table or its schema.
"""

import frappe
from frappe import _
from frappe.utils import escape_html, get_fullname, now_datetime

from suite.drive.api.files import create_folder
from suite.drive.api.permissions import get_user_access_for_user, is_drive_admin, user_has_permission
from suite.drive.utils import get_user_folder

ROOM = "Office Room"
GENERAL_USER = "$GENERAL"
GROUP_PREFIX = "Group|"
MESSAGE_LIMIT = 5000

_READY = False


# --------------------------------------------------------------------------- #
# Schema
# --------------------------------------------------------------------------- #

def _ensure_doctype() -> None:
	"""Create the Office Room DocType once, on first use."""
	global _READY
	if _READY:
		return
	if not frappe.db.exists("DocType", ROOM):
		frappe.get_doc(
			{
				"doctype": "DocType",
				"name": ROOM,
				"module": "Suite Core",
				"custom": 1,
				"istable": 0,
				"editable_grid": 1,
				"autoname": "hash",
				"naming_rule": "Random",
				"track_changes": 1,
				"sort_field": "modified",
				"sort_order": "DESC",
				"index_web_pages_for_search": 0,
				"fields": [
					{
						"fieldname": "title",
						"label": "Title",
						"fieldtype": "Data",
						"reqd": 1,
						"in_list_view": 1,
						"length": 140,
					},
					{
						"fieldname": "description",
						"label": "Description",
						"fieldtype": "Small Text",
					},
					{
						"fieldname": "folder",
						"label": "Folder",
						"fieldtype": "Link",
						"options": "File",
						"read_only": 1,
					},
					{
						"fieldname": "archived",
						"label": "Archived",
						"fieldtype": "Check",
						"default": "0",
					},
				],
				# The API below enforces membership itself. Desk access is for
				# administrators only, so nobody can bypass the room rules by
				# writing rows straight through the generic REST endpoints.
				"permissions": [
					{
						"role": "System Manager",
						"read": 1,
						"write": 1,
						"create": 1,
						"delete": 1,
						"share": 1,
					}
				],
			}
		).insert(ignore_permissions=True)
		frappe.db.commit()
	_READY = True


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #

def _folder_of(room):
	folder = frappe.get_cached_doc("File", room.folder)
	return folder


def _room(room: str, permission: str = "read"):
	"""The room, but only if the caller may do `permission` on its folder."""
	_ensure_doctype()
	name = (room or "").strip()
	if not name:
		frappe.throw("Which room?", frappe.ValidationError)
	doc = frappe.get_doc(ROOM, name)
	if not doc.folder:
		frappe.throw("This room lost its folder.", frappe.ValidationError)
	folder = _folder_of(doc)
	if not user_has_permission(folder, permission):
		frappe.throw(
			_("You are not a member of this room."),
			frappe.PermissionError,
		)
	return doc


def _is_owner(doc, user: str | None = None) -> bool:
	user = user or frappe.session.user
	return doc.owner == user or is_drive_admin(user)


def _user_info(user: str) -> dict:
	info = (
		frappe.db.get_value(
			"User", user, ["name", "full_name", "user_image", "enabled"], as_dict=True
		)
		or {}
	)
	return {
		"user": user,
		"full_name": info.get("full_name") or user,
		"user_image": info.get("user_image") or "",
		"enabled": info.get("enabled", 1),
	}


def _members(doc) -> list[dict]:
	"""Who is in the room: the owner, then everybody the folder is shared with."""
	members = {}
	owner = _user_info(doc.owner)
	owner.update({"is_owner": True, "can_edit": True})
	members[doc.owner] = owner

	rows = frappe.get_all(
		"Drive Permission",
		filters={
			"entity": doc.folder,
			"deny": 0,
			"user": ["not in", ["", GENERAL_USER]],
		},
		fields=["user", "read", "write", "upload"],
		ignore_permissions=True,
	)
	for row in rows:
		if row.user in members or row.user.startswith(GROUP_PREFIX):
			continue
		info = _user_info(row.user)
		if not info["enabled"]:
			continue
		info.update({"is_owner": False, "can_edit": bool(row.write or row.upload)})
		members[row.user] = info
	return list(members.values())


def _message(comment) -> dict:
	info = _user_info(comment.owner)
	return {
		"name": comment.name,
		"content": comment.content or "",
		"user": comment.owner,
		"full_name": info["full_name"],
		"user_image": info["user_image"],
		"time": comment.creation,
		"is_me": comment.owner == frappe.session.user,
	}


def _counts(rooms) -> tuple[dict, dict, dict]:
	"""File / message / member totals per room, in three queries.

	Counted in Python rather than with SQL aggregate functions: frappe.get_all
	rejects raw functions in `fields`, and a room list is small enough that the
	extra rows cost nothing.
	"""
	folders = [r.folder for r in rooms if r.folder]
	names = [r.name for r in rooms]
	files, messages, shares = {}, {}, {}

	def bump(bucket, key, when=None):
		entry = bucket.setdefault(key, {"total": 0, "last": ""})
		entry["total"] += 1
		if when and str(when) > entry["last"]:
			entry["last"] = str(when)

	if folders:
		for row in frappe.get_all(
			"File",
			filters={"folder": ["in", folders], "is_folder": 0},
			fields=["folder", "modified"],
			limit=0,
			ignore_permissions=True,
		):
			bump(files, row.folder, row.modified)

		for row in frappe.get_all(
			"Drive Permission",
			filters={
				"entity": ["in", folders],
				"deny": 0,
				"user": ["not in", ["", GENERAL_USER]],
			},
			fields=["entity"],
			limit=0,
			ignore_permissions=True,
		):
			bump(shares, row.entity)

	if names:
		for row in frappe.get_all(
			"Comment",
			filters={
				"reference_doctype": ROOM,
				"reference_name": ["in", names],
				"comment_type": "Comment",
			},
			fields=["reference_name", "creation"],
			limit=0,
			ignore_permissions=True,
		):
			bump(messages, row.reference_name, row.creation)

	return files, messages, shares


def _room_row(doc, files, messages, shares) -> dict:
	file_info = files.get(doc.folder, {})
	message_info = messages.get(doc.name, {})
	last = max(
		str(doc.modified or ""),
		str(file_info.get("last") or ""),
		str(message_info.get("last") or ""),
	)
	return {
		"name": doc.name,
		"title": doc.title,
		"description": doc.description or "",
		"folder": doc.folder,
		"owner": doc.owner,
		"is_owner": _is_owner(doc),
		"created": doc.creation,
		"modified": doc.modified,
		"activity": last,
		"files": file_info.get("total", 0),
		"messages": message_info.get("total", 0),
		# Owner + explicit shares on the folder.
		"members": shares.get(doc.folder, {}).get("total", 0) + 1,
	}


# --------------------------------------------------------------------------- #
# Rooms
# --------------------------------------------------------------------------- #

@frappe.whitelist()
def list_rooms() -> list[dict]:
	"""Rooms this user can open, most recently active first."""
	_ensure_doctype()
	docs = frappe.get_all(
		ROOM,
		filters={"archived": 0},
		fields=["name", "title", "description", "folder", "owner", "creation", "modified"],
		order_by="modified desc",
		limit=200,
		ignore_permissions=True,
	)

	allowed = []
	for doc in docs:
		if not doc.folder:
			continue
		try:
			folder = frappe.get_cached_doc("File", doc.folder)
		except frappe.DoesNotExistError:
			continue
		try:
			if user_has_permission(folder, "read"):
				allowed.append(doc)
		except Exception:  # noqa: BLE001 - one broken folder must not hide the rest
			continue

	files, messages, shares = _counts(allowed)
	rows = [_room_row(doc, files, messages, shares) for doc in allowed]
	rows.sort(key=lambda row: str(row.get("activity") or ""), reverse=True)
	return rows


@frappe.whitelist()
def create_room(title: str, description: str = "") -> dict:
	"""A new room: a Drive folder the caller owns, plus its record."""
	_ensure_doctype()
	title = (title or "").strip()[:140]
	if not title:
		frappe.throw(_("Give the room a name."), frappe.ValidationError)

	parent = get_user_folder()
	parent_name = parent.get("name") if isinstance(parent, dict) else parent.name
	folder = create_folder(title, parent=parent_name)

	doc = frappe.get_doc(
		{
			"doctype": ROOM,
			"title": title,
			"description": (description or "").strip()[:1000],
			"folder": folder.name,
		}
	).insert(ignore_permissions=True)

	# The commit is deliberate: creating a folder writes bytes through the
	# storage layer, and a later failure in the same request must not leave the
	# folder on disk with no room pointing at it.
	frappe.db.commit()
	return _room_row(doc, {}, {}, {})


@frappe.whitelist()
def get_room(room: str) -> dict:
	doc = _room(room)
	files, messages, shares = _counts([doc])
	row = _room_row(doc, files, messages, shares)
	row.update(
		{
			"members_list": _members(doc),
			"can_share": bool(_is_owner(doc) or user_has_permission(_folder_of(doc), "share")),
			"archived": bool(doc.archived),
		}
	)
	return row


@frappe.whitelist()
def room_files(room: str) -> list[dict]:
	"""Files in the room's folder, newest first."""
	doc = _room(room)
	rows = frappe.get_all(
		"File",
		filters={"folder": doc.folder, "is_folder": 0},
		fields=[
			"name",
			"file_name",
			"file_size",
			"modified",
			"owner",
			"mime_type",
			"file_type",
			"file_url",
			"status",
		],
		order_by="modified desc",
		limit=300,
		ignore_permissions=True,
	)
	out = []
	for row in rows:
		if (row.file_name or "").startswith("."):
			continue
		if row.status == "Trashed":
			continue
		info = _user_info(row.owner)
		out.append(
			{
				"name": row.name,
				"file_name": row.file_name,
				"file_size": row.file_size or 0,
				"modified": row.modified,
				"owner": row.owner,
				"owner_name": info["full_name"],
				"mime_type": row.mime_type or "",
				"file_type": row.file_type or "",
				"file_url": row.file_url or "",
			}
		)
	return out


@frappe.whitelist()
def rename_room(room: str, title: str) -> dict:
	doc = _room(room, "write")
	if not _is_owner(doc):
		frappe.throw(_("Only the room's owner can rename it."), frappe.PermissionError)
	title = (title or "").strip()[:140]
	if not title:
		frappe.throw(_("Give the room a name."), frappe.ValidationError)
	frappe.db.set_value(ROOM, doc.name, "title", title)
	frappe.db.commit()
	return {"name": doc.name, "title": title}


@frappe.whitelist()
def set_description(room: str, description: str = "") -> dict:
	doc = _room(room, "write")
	if not _is_owner(doc):
		frappe.throw(_("Only the room's owner can change this."), frappe.PermissionError)
	text = (description or "").strip()[:1000]
	frappe.db.set_value(ROOM, doc.name, "description", text)
	frappe.db.commit()
	return {"name": doc.name, "description": text}


@frappe.whitelist()
def close_room(room: str) -> dict:
	"""Archive a room: it disappears from Rooms, its folder stays in Drive."""
	doc = _room(room, "write")
	if not _is_owner(doc):
		frappe.throw(_("Only the room's owner can close it."), frappe.PermissionError)
	frappe.db.set_value(ROOM, doc.name, "archived", 1)
	frappe.db.commit()
	return {"name": doc.name, "archived": True}


# --------------------------------------------------------------------------- #
# Members
# --------------------------------------------------------------------------- #

@frappe.whitelist()
def search_users(txt: str = "") -> list[dict]:
	"""People who can be added to a room."""
	txt = (txt or "").strip()
	filters = {"enabled": 1, "name": ["not in", ["", "Guest", "Administrator"]]}
	or_filters = {}
	if txt:
		or_filters = {
			"full_name": ["like", f"%{txt}%"],
			"name": ["like", f"%{txt}%"],
		}
	rows = frappe.get_all(
		"User",
		filters=filters,
		or_filters=or_filters or None,
		fields=["name", "full_name", "user_image"],
		order_by="full_name asc",
		limit=20,
		ignore_permissions=True,
	)
	return [_user_info(row.name) for row in rows]


@frappe.whitelist()
def add_member(room: str, email: str) -> dict:
	doc = _room(room, "share")
	if not _is_owner(doc) and not user_has_permission(_folder_of(doc), "share"):
		frappe.throw(_("You cannot add people to this room."), frappe.PermissionError)

	email = (email or "").strip().lower()
	if not email:
		frappe.throw(_("Who should be added?"), frappe.ValidationError)

	user = frappe.db.get_value("User", email, "name")
	if not user:
		user = frappe.db.get_value("User", {"email": email}, "name")
	if not user:
		frappe.throw(_("No user has that email address."), frappe.ValidationError)
	if not frappe.db.get_value("User", user, "enabled"):
		frappe.throw(_("That account is disabled."), frappe.ValidationError)

	if user == doc.owner:
		return {"added": False, "user": user}
	if frappe.db.exists("Drive Permission", {"entity": doc.folder, "user": user, "deny": 0}):
		return {"added": False, "user": user}

	frappe.get_doc(
		{
			"doctype": "Drive Permission",
			"entity": doc.folder,
			"user": user,
			"read": 1,
			"comment": 1,
			"write": 1,
			"upload": 1,
			"share": 1,
		}
	).insert(ignore_permissions=True)
	frappe.db.commit()
	return {"added": True, "user": user}


@frappe.whitelist()
def remove_member(room: str, email: str) -> dict:
	doc = _room(room, "share")
	if not _is_owner(doc) and not user_has_permission(_folder_of(doc), "share"):
		frappe.throw(_("You cannot remove people from this room."), frappe.PermissionError)

	email = (email or "").strip().lower()
	if email == doc.owner:
		frappe.throw(_("The owner cannot be removed. Close the room instead."), frappe.ValidationError)

	rows = frappe.get_all(
		"Drive Permission",
		filters={"entity": doc.folder, "user": email},
		pluck="name",
		ignore_permissions=True,
	)
	for name in rows:
		frappe.delete_doc("Drive Permission", name, ignore_permissions=True, force=True)
	frappe.db.commit()
	return {"removed": len(rows), "user": email}


# --------------------------------------------------------------------------- #
# Discussion
# --------------------------------------------------------------------------- #

@frappe.whitelist()
def room_messages(room: str, limit: int = 200) -> list[dict]:
	doc = _room(room)
	rows = frappe.get_all(
		"Comment",
		filters={
			"reference_doctype": ROOM,
			"reference_name": doc.name,
			"comment_type": "Comment",
		},
		fields=["name", "content", "owner", "creation"],
		order_by="creation asc",
		limit=min(int(limit or 200), 500),
		ignore_permissions=True,
	)
	return [_message(row) for row in rows]


@frappe.whitelist()
def post_message(room: str, content: str) -> dict:
	doc = _room(room, "comment")
	text = (content or "").strip()
	if not text:
		frappe.throw(_("Write something first."), frappe.ValidationError)
	text = text[:MESSAGE_LIMIT]

	# Stored as escaped text with line breaks: the discussion is rendered as
	# HTML in more than one place, and nobody should be able to inject markup by
	# typing it into a message.
	safe = escape_html(text).replace("\n", "<br>")
	comment = frappe.get_doc(
		{
			"doctype": "Comment",
			"comment_type": "Comment",
			"reference_doctype": ROOM,
			"reference_name": doc.name,
			"content": safe,
			"comment_email": frappe.session.user,
			"comment_by": get_fullname(frappe.session.user),
		}
	).insert(ignore_permissions=True)

	# Move the room to the top of everybody's list: a message is activity.
	frappe.db.set_value(ROOM, doc.name, "modified", now_datetime(), update_modified=False)
	frappe.db.commit()
	return _message(comment)


# --------------------------------------------------------------------------- #
# One small extra the Rooms screen needs: "may I open this file?"
# --------------------------------------------------------------------------- #

@frappe.whitelist()
def room_file_access(room: str) -> dict:
	"""What the room's viewer may do, so the buttons match the permissions."""
	doc = _room(room)
	access = get_user_access_for_user(_folder_of(doc), frappe.session.user)
	return {
		"room": doc.name,
		"read": bool(access.get("read")),
		"write": bool(access.get("write")),
		"upload": bool(access.get("upload")),
		"share": bool(access.get("share")),
	}
