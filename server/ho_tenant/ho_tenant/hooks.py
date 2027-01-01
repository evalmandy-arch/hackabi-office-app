app_name = "ho_tenant"
app_title = "Home Office Tenant"
app_publisher = "Hackabi"
app_description = "Tenant runtime configuration, entitlements and quota hooks."
app_email = ""
app_license = "proprietary"

# OIDC userinfo claims (stable `sub`, explicit `email_verified`). Frappe's
# documented override hook: the core method is replaced, never patched.
override_whitelisted_methods = {
    "frappe.integrations.oauth2.openid_profile": "ho_tenant.oauth.openid_profile",
}

# Provisioning defaults: public self-signup off for business tenants.
after_install = "ho_tenant.setup.after_install"
# After any sync, keep Flow's guest chat off (Flow may re-create a public agent).
after_migrate = "ho_tenant.setup.enforce_flow_guest_access_off"

# Flow tools that let the editor launcher identify, read and edit the open
# document (and find/read Drive Office files). Synced by frappe.flow after migrate.
flow_tools = [
    "ho_tenant.flow_editor.read_open_document",
    "ho_tenant.flow_editor.edit_open_document",
    "ho_tenant.flow_editor.list_documents",
    "ho_tenant.flow_editor.read_document",
]

# The free/busy feed is cached for at most five minutes, but a just-created
# event must be visible immediately: invalidate the participant's cache.
doc_events = {
    "Event": {
        "after_insert": "ho_tenant.calendar.on_event_change",
        "on_update": "ho_tenant.calendar.on_event_change",
        "on_trash": "ho_tenant.calendar.on_event_change",
    },
    # Flow's own model sync rewrites frappe/Flow's tools and instructions; keep
    # Home Office editor tools attached whenever an admin adds or edits a model.
    "Flow Model": {
        "after_insert": "ho_tenant.flow_editor.ensure_flow_editor_tools_on_model_change",
        "on_update": "ho_tenant.flow_editor.ensure_flow_editor_tools_on_model_change",
    },
}
