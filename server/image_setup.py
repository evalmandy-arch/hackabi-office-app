"""Image-build fixups that must sit outside the `suite` package.

Two things cannot be expressed as app code, so they are patched into the image
here:

1. `/etc/nginx/conf.d/frappe.conf` - the frontend container serves `/assets`
   straight from disk, so Cache-Control can only be attached in nginx. Vite
   names every bundle `<name>-<hash>.<ext>`; the name changes when the bytes
   change, so those files are immutable and should never be revalidated. Without
   this, opening an app revalidated ~100 files over the network every time.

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
    text = NGINX_CONF.read_text(encoding="utf-8")
    if "max-age=31536000, immutable" in text:
        print("nginx: asset caching already present")
        return

    pattern = re.compile(
        r"[ \t]*location /assets \{[ \t\r\n]*try_files \$uri =404;[ \t\r\n]*\}",
        re.MULTILINE,
    )
    match = pattern.search(text)
    if not match:
        raise SystemExit("nginx: could not find the /assets location block")

    text = text[: match.end()] + "\n" + CACHE_LOCATION + text[match.end() :]
    NGINX_CONF.write_text(text, encoding="utf-8")
    print("nginx: added immutable caching for content-hashed assets")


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
    if not NGINX_CONF.is_file():
        raise SystemExit(f"nginx: {NGINX_CONF} is missing")
    patch_nginx()
    patch_teams_page()
    sys.exit(0)
