import frappe

def get_context(context):
    if frappe.session.user == "Guest":
        frappe.local.flags.redirect_location = "/login?redirect-to=/unified-office"
        raise frappe.Redirect
    context.no_cache = 1
    context.title = "Unified Office"
    return context
