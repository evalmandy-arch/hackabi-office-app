"""Image-build fixups that must sit outside the `suite` package.

Two things cannot be expressed as app code, so they are patched into the image
here:

1. `/templates/nginx/frappe.conf.template` - the frontend container rebuilds
   `/etc/nginx/conf.d/frappe.conf` from this template on every start, and it
   serves `/assets` straight from disk, so Cache-Control can only be attached
   in nginx. Vite names every bundle `<name>-<hash>.<ext>`; the name changes
   when the bytes change, so those files are immutable and should never be
   revalidated. Without this, opening an app revalidated ~100 files over the
   network every time.

2. `gameplan/www/g.html` - the Teams SPA page is a built artefact owned by
   Gameplan. Linking our stylesheet from it is the one place we can give Teams
   the suite's type without forking the app's build.

Run with the bench interpreter at image build time:

    /home/frappe/frappe-bench/env/bin/python image_setup.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

NGINX_CONF = Path("/etc/nginx/conf.d/frappe.conf")
# The frontend container rebuilds /etc/nginx/conf.d/frappe.conf from this
# template on every start (see nginx-entrypoint.sh), so the patch has to happen
# on the template at image build time, not on the generated file.
NGINX_TEMPLATE = Path("/templates/nginx/frappe.conf.template")
TEAMS_PAGE = Path(
    "/home/frappe/frappe-bench/apps/gameplan/gameplan/www/g.html"
)
TEAMS_CSS = "/assets/suite/brand/teams.css"

CACHE_LOCATION = """
	# Vite emits content-hashed names (index-6Z2CQHcD.js). A new build writes a
	# new name, so these files can be cached forever. This is what makes the
	# second and every later app open fast on a phone.
	location ~ "^/assets/(?:.+/)?[^/]+-[A-Za-z0-9_-]{8}\\.(?:js|css|woff2|png|svg|jpg|jpeg|webp)$" {
		try_files $uri =404;
		add_header Cache-Control "public, max-age=31536000, immutable";
		# add_header in a location drops the inherited server headers, so the
		# security block has to be repeated here.
		include /etc/nginx/snippets/security_headers.conf;
	}
"""


def patch_nginx() -> None:
    # Prefer the runtime template: that is what the frontend container renders
    # on every start. Fall back to the generated file so the script can also be
    # run on a live container.
    target = NGINX_TEMPLATE if NGINX_TEMPLATE.is_file() else Path(NGINX_CONF)
    if not target.is_file():
        raise SystemExit("nginx: neither the template nor frappe.conf exists")
    text = target.read_text(encoding="utf-8")
    if "max-age=31536000, immutable" in text:
        print(f"nginx: asset caching already present in {target}")
        return

    pattern = re.compile(
        r"[ \t]*location /assets \{[ \t\r\n]*try_files \$uri =404;[ \t\r\n]*\}",
        re.MULTILINE,
    )
    match = pattern.search(text)
    if not match:
        raise SystemExit(f"nginx: could not find the /assets location block in {target}")

    text = text[: match.end()] + "\n" + CACHE_LOCATION + text[match.end() :]
    target.write_text(text, encoding="utf-8")
    print(f"nginx: added immutable caching for content-hashed assets in {target}")


def patch_teams_page() -> None:
    if not TEAMS_PAGE.is_file():
        raise SystemExit(f"teams: {TEAMS_PAGE} is missing")
    html = TEAMS_PAGE.read_text(encoding="utf-8")
    if TEAMS_CSS in html:
        print("teams: stylesheet already linked")
        return
    if "<head>" not in html:
        raise SystemExit("teams: g.html has no <head>")
    link = f'    <link rel="stylesheet" href="{TEAMS_CSS}" />\n'
    html = html.replace("<head>", "<head>\n" + link, 1)
    TEAMS_PAGE.write_text(html, encoding="utf-8")
    print("teams: linked the suite stylesheet into /g")


if __name__ == "__main__":
    patch_nginx()
    patch_teams_page()
    sys.exit(0)
