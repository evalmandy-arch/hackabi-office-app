"""Idempotent Custom Fields for merging Gameplan (Teams) into Raven (Chat).

All fields are Frappe Custom Fields, so no upstream Raven DocType JSON is
modified and the merge can be rolled back by deleting these Custom Field rows.
"""

import frappe

FIELDS = [
    # Raven Workspace == Team
    ("Raven Workspace", "gameplan_ref", "Data", "Gameplan Team Ref", None, {"read_only": 1}),
    # Raven Channel == Project / Discussion space
    ("Raven Channel", "is_project", "Check", "Is Project", None, {}),
    ("Raven Channel", "project_status", "Select", "Project Status", "Planning\nActive\nOn Hold\nCompleted", {}),
    ("Raven Channel", "project_due_date", "Date", "Project Due Date", None, {}),
    ("Raven Channel", "project_lead", "Link", "Project Lead", "User", {}),
    ("Raven Channel", "project_color", "Data", "Project Color", None, {}),
    ("Raven Channel", "gameplan_ref", "Data", "Gameplan Project Ref", None, {"read_only": 1}),
    # Raven Message == Task / Discussion / Page
    ("Raven Message", "is_task", "Check", "Is Task", None, {}),
    ("Raven Message", "task_description", "Long Text", "Task Description", None, {}),
    ("Raven Message", "task_status", "Select", "Task Status", "Open\nIn Progress\nDone", {}),
    ("Raven Message", "task_assignee", "Link", "Task Assignee", "User", {}),
    ("Raven Message", "task_due_date", "Date", "Task Due Date", None, {}),
    ("Raven Message", "task_priority", "Select", "Task Priority", "Low\nMedium\nHigh\nUrgent", {}),
    ("Raven Message", "is_discussion", "Check", "Is Discussion", None, {}),
    ("Raven Message", "is_page", "Check", "Is Page", None, {}),
    ("Raven Message", "is_bookmarked", "Check", "Bookmarked", None, {}),
    ("Raven Message", "ho_tags", "Small Text", "Tags", None, {}),
    ("Raven Message", "gameplan_ref", "Data", "Gameplan Ref", None, {"read_only": 1}),
]


def run():
    created = []
    for dt, fieldname, fieldtype, label, options, extra in FIELDS:
        name = f"{dt}-{fieldname}"
        if frappe.db.exists("Custom Field", name):
            continue
        doc = frappe.new_doc("Custom Field")
        doc.dt = dt
        doc.fieldname = fieldname
        doc.fieldtype = fieldtype
        doc.label = label
        doc.options = options
        doc.insert(ignore_permissions=True)
        for k, v in extra.items():
            frappe.db.set_value("Custom Field", name, k, v)
        created.append(name)
    frappe.db.commit()
    print("created custom fields:", created)
    return created
