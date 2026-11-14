app_name = "unified_office"
app_title = "Unified Office"
app_publisher = "Unified Office Contributors"
app_description = "Unified workspace integration layer for Frappe Suite"
app_email = "engineering@example.invalid"
app_license = "MIT"

website_route_rules = [
    {"from_route": "/unified-office", "to_route": "unified-office"},
    {"from_route": "/unified-office/<path:app_path>", "to_route": "unified-office"},
]

# Keep app-specific assets below this app's public directory. Do not replace
# Frappe Suite assets or modify upstream app routes globally.
