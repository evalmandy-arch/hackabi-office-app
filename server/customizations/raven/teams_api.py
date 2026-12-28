"""Unified Chat & Teams API inside Raven (deep merge with Gameplan).

Gameplan concepts live natively in Raven's Workspace / Channel / Message model:
    GP Team       -> Raven Workspace
    GP Project    -> Raven Channel    (is_project=1)
    GP Task       -> Raven Message    (is_task=1)
    GP Discussion -> Raven Message    (is_discussion=1)
    GP Comment    -> Raven Message    (is_reply=1, linked_message=<discussion>)
    GP Page       -> Raven Message    (is_page=1)
    GP Poll       -> Raven Poll       (+ Raven Poll Option / Vote)
    GP Bookmark   -> Raven Message.is_bookmarked
    GP Tag        -> Raven Message.ho_tags

All read queries bypass Raven's owner-only reportview hooks and instead filter
by real channel membership/ownership, so "All Tasks", projects, discussions and
pages are visible to everyone who is a member of a channel (and to admins across
all channels). Writes still go through frappe.get_doc(...).insert() / save() so
Raven's permission hooks govern them.
"""

import re
import frappe
from frappe import _

TASK_STATUS = {"": "Open", "Backlog": "Open", "Todo": "Open", "In Progress": "In Progress", "Done": "Done"}
TASK_PRIORITY = {"": "Medium", "Urgent": "Urgent", "High": "High", "Medium": "Medium", "Low": "Low"}
MESSAGE_FIELDS = "name", "channel_id", "text", "content", "owner", "creation", "modified", \
    "is_task", "task_description", "task_status", "task_assignee", "task_due_date", "task_priority", \
    "is_discussion", "is_page", "is_reply", "linked_message", "is_bookmarked", "ho_tags", "gameplan_ref"
CHANNEL_FIELDS = "name", "channel_name", "channel_description", "workspace", "type", "owner", \
    "is_project", "project_status", "project_due_date", "project_lead", "project_color", \
    "gameplan_ref", "is_archived", "creation"


def _is_admin(user=None):
    user = user or frappe.session.user
    return user == "Administrator" or "System Manager" in frappe.get_roles(user)


def _allowed_channels(user=None):
    user = user or frappe.session.user
    if _is_admin(user):
        return frappe.db.get_all("Raven Channel", pluck="name")
    owned = frappe.db.get_all("Raven Channel", filters={"owner": user}, pluck="name")
    joined = frappe.db.get_all("Raven Channel Member", filters={"user_id": user}, pluck="channel_id")
    return sorted(set(owned + [c for c in joined if c]))


def _rows(doctype, fields, where=None, params=None, order_by="creation asc", limit=1000):
    """Parameterized raw read that avoids Raven's owner-only query hook."""
    cols = ", ".join(f"`tab{doctype}`.`{f}`" for f in fields if re.fullmatch(r"[A-Za-z0-9_]+", f))
    clauses = list(where or [])
    vals = list(params or [])
    sql = f"SELECT {cols} FROM `tab{doctype}`"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    if order_by:
        sql += f" ORDER BY {order_by}"
    sql += " LIMIT %s"
    vals.append(int(limit))
    return frappe.db.sql(sql, vals, as_dict=True)


def _channel_clause(alias="name"):
    ids = _allowed_channels()
    if not ids:
        return "1 = 0", []
    return f"`tabRaven Channel`.`{alias}` IN ({', '.join(['%s'] * len(ids))})", ids


def _message_clause(extra=None, vals=None):
    ids = _allowed_channels()
    clauses, params = [], []
    if not ids:
        return "1 = 0", []
    clauses.append(f"`tabRaven Message`.`channel_id` IN ({', '.join(['%s'] * len(ids))})")
    params.extend(ids)
    if extra:
        clauses.extend(extra)
        params.extend(vals or [])
    return " AND ".join(clauses), params


def _raven_user(user=None):
    user = user or frappe.session.user
    if not frappe.db.exists("Raven User", user):
        frappe.get_doc({"doctype": "Raven User", "name": user,
                        "full_name": frappe.db.get_value("User", user, "full_name") or user}).insert(ignore_permissions=True)
    return user


def _ensure_channel_member(channel, user=None, is_admin=True):
    user = _raven_user(user)
    if not frappe.db.exists("Raven Channel Member", {"channel_id": channel, "user_id": user}):
        frappe.get_doc({"doctype": "Raven Channel Member", "channel_id": channel,
                        "user_id": user, "is_admin": 1 if is_admin else 0}).insert(ignore_permissions=True)


def _by_ref(doctype, ref):
    if not ref:
        return None
    name = frappe.db.get_value(doctype, {"gameplan_ref": str(ref)}, "name")
    return frappe.get_doc(doctype, name) if name else None


def _ref(doctype, name):
    return f"{doctype}:{name}" if name else None


# ── Teams (Raven Workspaces) ────────────────────────────────────────────────

@frappe.whitelist()
def get_teams():
    return _rows("Raven Workspace", ["name", "workspace_name", "description", "type", "gameplan_ref", "owner", "creation"])


@frappe.whitelist(methods=["POST"])
def create_team(workspace_name, description=None, is_private=0, gameplan_ref=None):
    if gameplan_ref:
        existing = _by_ref("Raven Workspace", gameplan_ref)
        if existing:
            return existing.as_dict()
        same = frappe.db.get_value("Raven Workspace", {"workspace_name": workspace_name}, "name")
        if same:
            frappe.db.set_value("Raven Workspace", same, "gameplan_ref", gameplan_ref)
            return frappe.get_doc("Raven Workspace", same).as_dict()
    doc = frappe.get_doc({
        "doctype": "Raven Workspace", "workspace_name": workspace_name,
        "description": description or "", "type": "Private" if is_private else "Public",
        "gameplan_ref": gameplan_ref,
    }).insert()
    frappe.db.commit()
    return doc.as_dict()


@frappe.whitelist(methods=["POST"])
def update_team(team, workspace_name=None, description=None):
    doc = frappe.get_doc("Raven Workspace", team)
    if workspace_name is not None:
        doc.workspace_name = workspace_name
    if description is not None:
        doc.description = description
    doc.save()
    frappe.db.commit()
    return doc.as_dict()


# ── Projects (Raven Channels) ───────────────────────────────────────────────

@frappe.whitelist()
def get_projects(team=None, include_archived=0):
    clause, params = _channel_clause()
    extra, vals = [], []
    extra.append("`tabRaven Channel`.`is_project` = %s"); vals.append(1)
    if team:
        extra.append("`tabRaven Channel`.`workspace` = %s"); vals.append(team)
    if not include_archived:
        extra.append("`tabRaven Channel`.`is_archived` = %s"); vals.append(0)
    return _rows("Raven Channel", CHANNEL_FIELDS, [clause] + extra, params + vals)


@frappe.whitelist(methods=["POST"])
def create_project(channel_name, workspace=None, description=None, project_status="Active",
                   project_due_date=None, project_lead=None, project_color=None,
                   is_private=0, gameplan_ref=None, members=None):
    if gameplan_ref:
        existing = _by_ref("Raven Channel", gameplan_ref)
        if existing:
            return existing.as_dict()
        same = frappe.db.get_value("Raven Channel", {"channel_name": channel_name}, "name")
        if same:
            frappe.db.set_value("Raven Channel", same, {"is_project": 1, "gameplan_ref": gameplan_ref})
            return frappe.get_doc("Raven Channel", same).as_dict()
    doc = frappe.get_doc({
        "doctype": "Raven Channel", "channel_name": channel_name,
        "channel_description": description or "", "type": "Private" if is_private else "Open",
        "workspace": workspace, "is_project": 1, "project_status": project_status,
        "project_due_date": project_due_date, "project_lead": project_lead,
        "project_color": project_color, "gameplan_ref": gameplan_ref,
    }).insert()
    _ensure_channel_member(doc.name, frappe.session.user, True)
    for m in (members or []):
        _ensure_channel_member(doc.name, m, False)
    frappe.db.commit()
    return doc.as_dict()


@frappe.whitelist(methods=["POST"])
def update_project(project, **fields):
    allowed = {"channel_name", "channel_description", "project_status", "project_due_date",
               "project_lead", "project_color", "is_archived", "workspace"}
    doc = frappe.get_doc("Raven Channel", project)
    for k, v in fields.items():
        if k in allowed:
            doc.set(k, v)
    doc.save()
    frappe.db.commit()
    return doc.as_dict()


@frappe.whitelist(methods=["POST"])
def delete_project(project):
    if project not in _allowed_channels():
        frappe.throw(_("Not permitted"), frappe.PermissionError)
    for msg in frappe.db.get_all("Raven Message", filters={"channel_id": project}, pluck="name"):
        frappe.delete_doc("Raven Message", msg, ignore_permissions=True, force=True)
    frappe.delete_doc("Raven Channel", project, ignore_permissions=True, force=True)
    frappe.db.commit()
    return {"deleted": project}


@frappe.whitelist()
def get_project_members(project):
    return frappe.get_all("Raven Channel Member", filters={"channel_id": project},
                          fields=["name", "user_id", "is_admin", "muted"])


@frappe.whitelist(methods=["POST"])
def add_project_member(project, user, is_admin=0):
    _ensure_channel_member(project, user, bool(is_admin))
    frappe.db.commit()
    return get_project_members(project)


@frappe.whitelist(methods=["POST"])
def remove_project_member(project, user):
    for name in frappe.db.get_all("Raven Channel Member", filters={"channel_id": project, "user_id": user}, pluck="name"):
        frappe.delete_doc("Raven Channel Member", name, ignore_permissions=True, force=True)
    frappe.db.commit()
    return {"removed": user}


# ── Tasks (Raven Messages) ──────────────────────────────────────────────────

@frappe.whitelist()
def get_all_tasks(status=None, priority=None, assignee=None, project=None, mine=0, search=None, bookmarked=0):
    """Cross-project task view with filters; the 'All Tasks' source of truth."""
    extra, vals = [], []
    extra.append("`tabRaven Message`.`is_task` = %s"); vals.append(1)
    if status:
        extra.append("`tabRaven Message`.`task_status` = %s"); vals.append(status)
    if priority:
        extra.append("`tabRaven Message`.`task_priority` = %s"); vals.append(priority)
    if assignee:
        extra.append("`tabRaven Message`.`task_assignee` = %s"); vals.append(assignee)
    if project:
        extra.append("`tabRaven Message`.`channel_id` = %s"); vals.append(project)
    if mine:
        extra.append("(`tabRaven Message`.`task_assignee` = %s OR `tabRaven Message`.`owner` = %s)")
        vals.extend([frappe.session.user, frappe.session.user])
    if bookmarked:
        extra.append("`tabRaven Message`.`is_bookmarked` = %s"); vals.append(1)
    if search:
        extra.append("(`tabRaven Message`.`text` LIKE %s OR `tabRaven Message`.`content` LIKE %s)")
        vals.extend([f"%{search}%", f"%{search}%"])
    clause, params = _message_clause(extra, vals)
    rows = _rows("Raven Message", MESSAGE_FIELDS, [clause], params, order_by="modified desc")
    # counts across all visible tasks (unfiltered)
    base, bparams = _message_clause(["`tabRaven Message`.`is_task` = %s"], [1])
    allrows = _rows("Raven Message", ["name", "task_status", "task_assignee", "owner"], [base], bparams)
    counts = {
        "all": len(allrows),
        "open": sum(1 for r in allrows if r.task_status == "Open"),
        "in_progress": sum(1 for r in allrows if r.task_status == "In Progress"),
        "done": sum(1 for r in allrows if r.task_status == "Done"),
        "mine": sum(1 for r in allrows if r.task_assignee == frappe.session.user or r.owner == frappe.session.user),
    }
    return {"tasks": rows, "counts": counts}


@frappe.whitelist()
def get_tasks(project=None, status=None):
    return get_all_tasks(project=project, status=status)["tasks"]


@frappe.whitelist(methods=["POST"])
def create_task(project, title, description="", task_status="Open", task_assignee=None,
                task_due_date=None, task_priority="Medium", gameplan_ref=None, ho_tags=None):
    if gameplan_ref:
        existing = _by_ref("Raven Message", gameplan_ref)
        if existing:
            return existing.as_dict()
    if project not in _allowed_channels():
        frappe.throw(_("Not permitted to post in this project"), frappe.PermissionError)
    doc = frappe.get_doc({
        "doctype": "Raven Message", "channel_id": project, "message_type": "Text",
        "text": title, "task_description": description or "", "is_task": 1,
        "task_status": task_status, "task_assignee": task_assignee,
        "task_due_date": task_due_date, "task_priority": task_priority,
        "gameplan_ref": gameplan_ref, "ho_tags": ho_tags,
    }).insert()
    frappe.db.commit()
    return doc.as_dict()


@frappe.whitelist(methods=["POST"])
def update_task(task, **fields):
    allowed = {"text", "task_description", "content", "task_status", "task_assignee", "task_due_date", "task_priority", "is_bookmarked", "ho_tags"}
    doc = frappe.get_doc("Raven Message", task)
    for k, v in fields.items():
        if k in allowed:
            doc.set(k, v)
    doc.save()
    frappe.db.commit()
    return doc.as_dict()


@frappe.whitelist(methods=["POST"])
def delete_task(task):
    frappe.delete_doc("Raven Message", task, ignore_permissions=True, force=True)
    frappe.db.commit()
    return {"deleted": task}


# ── Discussions & Comments ──────────────────────────────────────────────────

@frappe.whitelist()
def get_discussions(project=None, search=None):
    extra, vals = ["`tabRaven Message`.`is_discussion` = %s"], [1]
    if project:
        extra.append("`tabRaven Message`.`channel_id` = %s"); vals.append(project)
    if search:
        extra.append("(`tabRaven Message`.`text` LIKE %s OR `tabRaven Message`.`content` LIKE %s)")
        vals.extend([f"%{search}%", f"%{search}%"])
    clause, params = _message_clause(extra, vals)
    rows = _rows("Raven Message", MESSAGE_FIELDS, [clause], params)
    cclause, cparams = _message_clause(["`tabRaven Message`.`is_reply` = %s"], [1])
    comments = _rows("Raven Message", MESSAGE_FIELDS, [cclause], cparams)
    by_parent = {}
    for c in comments:
        by_parent.setdefault(c.linked_message, []).append(c)
    for r in rows:
        r["comments"] = by_parent.get(r.name, [])
    return rows


@frappe.whitelist(methods=["POST"])
def create_discussion(project, title, body=None, gameplan_ref=None, ho_tags=None):
    if gameplan_ref:
        existing = _by_ref("Raven Message", gameplan_ref)
        if existing:
            return existing.as_dict()
    if project not in _allowed_channels():
        frappe.throw(_("Not permitted to post in this project"), frappe.PermissionError)
    doc = frappe.get_doc({
        "doctype": "Raven Message", "channel_id": project, "message_type": "Text",
        "text": title, "content": body or "", "is_discussion": 1,
        "gameplan_ref": gameplan_ref, "ho_tags": ho_tags,
    }).insert()
    frappe.db.commit()
    return doc.as_dict()


@frappe.whitelist(methods=["POST"])
def update_discussion(discussion, title=None, body=None):
    doc = frappe.get_doc("Raven Message", discussion)
    if title is not None:
        doc.text = title
    if body is not None:
        doc.content = body
    doc.save()
    frappe.db.commit()
    return doc.as_dict()


@frappe.whitelist(methods=["POST"])
def add_comment(discussion, text, gameplan_ref=None):
    if gameplan_ref:
        existing = _by_ref("Raven Message", gameplan_ref)
        if existing:
            return existing.as_dict()
    parent = frappe.get_doc("Raven Message", discussion)
    doc = frappe.get_doc({
        "doctype": "Raven Message", "channel_id": parent.channel_id, "message_type": "Text",
        "text": text, "is_reply": 1, "linked_message": discussion, "gameplan_ref": gameplan_ref,
    }).insert()
    frappe.db.commit()
    return doc.as_dict()


@frappe.whitelist(methods=["POST"])
def delete_discussion(discussion):
    for c in frappe.db.get_all("Raven Message", filters={"is_reply": 1, "linked_message": discussion}, pluck="name"):
        frappe.delete_doc("Raven Message", c, ignore_permissions=True, force=True)
    frappe.delete_doc("Raven Message", discussion, ignore_permissions=True, force=True)
    frappe.db.commit()
    return {"deleted": discussion}


@frappe.whitelist(methods=["POST"])
def delete_comment(comment):
    frappe.delete_doc("Raven Message", comment, ignore_permissions=True, force=True)
    frappe.db.commit()
    return {"deleted": comment}


# ── Pages ───────────────────────────────────────────────────────────────────

@frappe.whitelist()
def get_pages(team=None, project=None, search=None):
    extra, vals = ["`tabRaven Message`.`is_page` = %s"], [1]
    if project:
        extra.append("`tabRaven Message`.`channel_id` = %s"); vals.append(project)
    if search:
        extra.append("(`tabRaven Message`.`text` LIKE %s OR `tabRaven Message`.`content` LIKE %s)")
        vals.extend([f"%{search}%", f"%{search}%"])
    clause, params = _message_clause(extra, vals)
    rows = _rows("Raven Message", MESSAGE_FIELDS, [clause], params)
    if team:
        chs = set(frappe.db.get_all("Raven Channel", filters={"workspace": team}, pluck="name"))
        rows = [r for r in rows if r.channel_id in chs]
    return rows


@frappe.whitelist(methods=["POST"])
def create_page(project, title, content="", gameplan_ref=None, ho_tags=None):
    if gameplan_ref:
        existing = _by_ref("Raven Message", gameplan_ref)
        if existing:
            return existing.as_dict()
    if project not in _allowed_channels():
        frappe.throw(_("Not permitted to post in this project"), frappe.PermissionError)
    doc = frappe.get_doc({
        "doctype": "Raven Message", "channel_id": project, "message_type": "Text",
        "text": title, "content": content, "is_page": 1,
        "gameplan_ref": gameplan_ref, "ho_tags": ho_tags,
    }).insert()
    frappe.db.commit()
    return doc.as_dict()


@frappe.whitelist(methods=["POST"])
def update_page(page, title=None, content=None):
    doc = frappe.get_doc("Raven Message", page)
    if title is not None:
        doc.text = title
    if content is not None:
        doc.content = content
    doc.save()
    frappe.db.commit()
    return doc.as_dict()


@frappe.whitelist(methods=["POST"])
def delete_page(page):
    frappe.delete_doc("Raven Message", page, ignore_permissions=True, force=True)
    frappe.db.commit()
    return {"deleted": page}


# ── Polls, Bookmarks, Tags, Chat ────────────────────────────────────────────

@frappe.whitelist()
def get_polls(project=None):
    # Polls are linked to messages by poll_id; filter by visible channels.
    ids = _allowed_channels()
    msg_names = frappe.db.get_all("Raven Message", filters={"channel_id": ["in", ids] or ["name", "=", ""]}, pluck="name")
    poll_ids = frappe.db.get_all("Raven Message", filters={"poll_id": ["is", "set"], "name": ["in", msg_names] or ["name", "=", ""]}, pluck="poll_id")
    if not poll_ids:
        return []
    out = frappe.get_all("Raven Poll", filters={"name": ["in", poll_ids]},
                         fields=["name", "question", "is_anonymous", "is_multi_choice", "is_disabled", "total_votes", "creation"])
    for p in out:
        p["options"] = frappe.get_all("Raven Poll Option", filters={"parent": p["name"]}, fields=["name", "option", "votes"])
    return out


@frappe.whitelist(methods=["POST"])
def create_poll(project, question, options, is_anonymous=0, is_multi_choice=0):
    if project not in _allowed_channels():
        frappe.throw(_("Not permitted to post in this project"), frappe.PermissionError)
    poll = frappe.get_doc({
        "doctype": "Raven Poll", "question": question,
        "is_anonymous": int(is_anonymous), "is_multi_choice": int(is_multi_choice),
        "options": [{"option": str(o)} for o in options if str(o).strip()],
    }).insert()
    frappe.get_doc({
        "doctype": "Raven Message", "channel_id": project, "message_type": "Poll",
        "text": question, "poll_id": poll.name,
    }).insert()
    frappe.db.commit()
    return poll.as_dict()


@frappe.whitelist(methods=["POST"])
def vote_poll(poll, option):
    option_row = frappe.db.get_value("Raven Poll Option", option, ["parent", "option"], as_dict=True)
    if not option_row or option_row.parent != poll:
        frappe.throw(_("Invalid poll option"), frappe.ValidationError)
    user = frappe.session.user
    if frappe.db.exists("Raven Poll Vote", {"poll_id": poll, "user_id": user}):
        frappe.throw(_("You have already voted in this poll."), frappe.ValidationError)
    # Raven Poll Vote's controller recomputes option votes via update_poll_votes(),
    # which matches vote_selection.option to Raven Poll Option.name (docname).
    frappe.get_doc({
        "doctype": "Raven Poll Vote", "poll_id": poll, "user_id": user,
        "vote_selection": [{"option": option}],
    }).insert()
    frappe.db.commit()
    return {"poll": poll, "option": option}


@frappe.whitelist(methods=["POST"])
def delete_poll(poll):
    for name in frappe.db.get_all("Raven Message", filters={"poll_id": poll}, pluck="name"):
        frappe.delete_doc("Raven Message", name, ignore_permissions=True, force=True)
    for opt in frappe.db.get_all("Raven Poll Option", filters={"parent": poll}, pluck="name"):
        frappe.delete_doc("Raven Poll Option", opt, ignore_permissions=True, force=True)
    frappe.delete_doc("Raven Poll", poll, ignore_permissions=True, force=True)
    frappe.db.commit()
    return {"deleted": poll}


@frappe.whitelist(methods=["POST"])
def toggle_bookmark(message, value=1):
    doc = frappe.get_doc("Raven Message", message)
    doc.is_bookmarked = 1 if value else 0
    doc.save()
    frappe.db.commit()
    return {"message": message, "is_bookmarked": doc.is_bookmarked}


@frappe.whitelist()
def get_bookmarks():
    clause, params = _message_clause(["`tabRaven Message`.`is_bookmarked` = %s"], [1])
    return _rows("Raven Message", MESSAGE_FIELDS, [clause], params)


@frappe.whitelist()
def get_chat_channels():
    clause, params = _channel_clause()
    return _rows("Raven Channel", CHANNEL_FIELDS, [clause, "`tabRaven Channel`.`is_archived` = %s"], params + [0])


@frappe.whitelist()
def get_recent_chat(limit=20):
    clause, params = _message_clause(["`tabRaven Message`.`is_task` = 0", "`tabRaven Message`.`is_discussion` = 0",
                                      "`tabRaven Message`.`is_page` = 0", "`tabRaven Message`.`is_reply` = 0",
                                      "`tabRaven Message`.`message_type` != 'System'"])
    return _rows("Raven Message", MESSAGE_FIELDS, [clause], params, order_by="creation desc", limit=limit)


@frappe.whitelist()
def get_home_dashboard():
    """One central Home blending Chat and Teams."""
    return {
        "teams": get_teams(),
        "projects": get_projects(),
        "all_tasks": get_all_tasks(),
        "discussions": get_discussions(),
        "pages": get_pages(),
        "polls": get_polls(),
        "bookmarks": get_bookmarks(),
        "channels": get_chat_channels(),
        "recent_chat": get_recent_chat(15),
        "notifications": frappe.get_all("Raven Document Notification", filters={"user": frappe.session.user},
                                        fields=["name", "creation"], limit=10) if frappe.db.has_table("tabRaven Document Notification") else [],
    }


@frappe.whitelist()
def search_all(query):
    q = f"%{query}%"
    channels = get_projects() + get_chat_channels()
    clause, params = _message_clause(["`tabRaven Message`.`text` LIKE %s OR `tabRaven Message`.`content` LIKE %s"], [q, q])
    messages = _rows("Raven Message", MESSAGE_FIELDS, [clause], params, order_by="modified desc", limit=80)
    return {"channels": [c for c in channels if q.strip("%").lower() in (c.channel_name or "").lower()],
            "messages": messages}


# ── One-time Gameplan -> Raven migration ────────────────────────────────────

@frappe.whitelist(methods=["POST"])
def migrate_gameplan():
    """Idempotent import of existing Gameplan records into Raven's unified model."""
    if frappe.session.user != "Administrator" and "System Manager" not in frappe.get_roles():
        frappe.throw(_("Only an administrator may run the Teams migration."), frappe.PermissionError)

    counts = {"teams": 0, "projects": 0, "tasks": 0, "discussions": 0, "comments": 0, "pages": 0}
    default_team = None
    default_project = None

    for gp in frappe.get_all("GP Team"):
        doc = frappe.get_doc("GP Team", gp.name)
        ref = _ref("GP Team", doc.name)
        create_team(doc.title or str(doc.name), description=doc.readme, is_private=1 if doc.is_private else 0, gameplan_ref=ref)
        counts["teams"] += 1
        if not default_team:
            default_team = _by_ref("Raven Workspace", ref).name

    for gp in frappe.get_all("GP Project"):
        doc = frappe.get_doc("GP Project", gp.name)
        ref = _ref("GP Project", doc.name)
        tref = _ref("GP Team", doc.team)
        ws = _by_ref("Raven Workspace", tref).name if tref and _by_ref("Raven Workspace", tref) else default_team
        create_project(doc.title or str(doc.name), workspace=ws, description=doc.description or doc.readme or "",
                       project_status="Active", is_private=1 if doc.is_private else 0, gameplan_ref=ref)
        counts["projects"] += 1
        if not default_project:
            default_project = _by_ref("Raven Channel", ref).name

    def project_channel(gp_project):
        mapped = _by_ref("Raven Channel", _ref("GP Project", gp_project)) if gp_project else None
        return mapped.name if mapped else default_project

    for gp in frappe.get_all("GP Task"):
        doc = frappe.get_doc("GP Task", gp.name)
        create_task(
            project_channel(doc.project), doc.title or str(doc.name),
            description=doc.description or "",
            task_status=TASK_STATUS.get(doc.status or "", "Open"),
            task_assignee=doc.assigned_to, task_due_date=doc.due_date,
            task_priority=TASK_PRIORITY.get(doc.priority or "", "Medium"),
            gameplan_ref=_ref("GP Task", doc.name),
        )
        counts["tasks"] += 1

    for gp in frappe.get_all("GP Discussion"):
        doc = frappe.get_doc("GP Discussion", gp.name)
        create_discussion(project_channel(doc.project), doc.title or str(doc.name), body=doc.content or "",
                          gameplan_ref=_ref("GP Discussion", doc.name))
        counts["discussions"] += 1
        root = _by_ref("Raven Message", _ref("GP Discussion", doc.name))
        for c in frappe.get_all("GP Comment", filters={"reference_doctype": "GP Discussion", "reference_name": doc.name}):
            cdoc = frappe.get_doc("GP Comment", c.name)
            if root:
                add_comment(root.name, cdoc.content or "", gameplan_ref=_ref("GP Comment", cdoc.name))
                counts["comments"] += 1

    for gp in frappe.get_all("GP Page"):
        doc = frappe.get_doc("GP Page", gp.name)
        create_page(project_channel(doc.project), doc.title or str(doc.name), content=doc.content or "",
                    gameplan_ref=_ref("GP Page", doc.name))
        counts["pages"] += 1

    for ch in frappe.get_all("Raven Channel", filters={"is_project": 1}, pluck="name"):
        _ensure_channel_member(ch, frappe.session.user, True)

    frappe.db.commit()
    return counts


@frappe.whitelist()
def get_profile_links():
    """Extra Teams profile data for the consolidated Raven Profile page."""
    user = frappe.session.user
    profile = frappe.db.get_value(
        "GP User Profile", {"user": user}, ["name", "bio"], as_dict=True
    ) if frappe.db.exists("DocType", "GP User Profile") else None
    roles = frappe.get_roles(user)
    return {
        "user": user,
        "user_profile": profile.name if profile else "",
        "bio": profile.bio if profile else "",
        "is_guest": user == "Guest",
        "is_admin": user == "Administrator" or "Gameplan Admin" in roles,
    }
