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
