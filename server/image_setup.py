"""Image-build fixups that must sit outside the `suite` package.

Three things cannot be expressed as app code, so they are patched into the image
here:

1. `/templates/nginx/frappe.conf.template` - the frontend container rebuilds
   `/etc/nginx/conf.d/frappe.conf` from this template on every start, and it
   serves `/assets` straight from disk, so Cache-Control can only be attached
   in nginx. Vite names every bundle `<name>-<hash>.<ext>`; the name changes
   when the bytes change, so those files are immutable and should never be
   revalidated. Without this, opening an app revalidated ~100 files over the
   network every time.

   The same template carries two things for the WASM engines. WebAssembly is
   ~9 MB for OpenCalc and ~28 MB for OpenDoc, and nginx's stock `gzip_types`
   has no entry for `application/wasm`, so those trees are compressed here.
   It also *removes* the ONLYOFFICE routes an older image installed: the
   Suite edits Office files with its own engines now, so the document
   server's asset proxy and bearer-header exemption are deleted rather than
   left to shadow app routes.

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
		gzip_static on;
	}
"""

# Engine builds are stored under their own content-derived id
# (`/assets/suite/unified/<engine>/<build>/...`). Without an immutable cache
# policy every editor open re-fetched the engine's ~28 MB WebAssembly payload.
# The build scripts now ship a precompressed `*.wasm.gz` beside the wasm;
# `gzip_static` serves that file instead of compressing 28 MB on every request.
# These blocks go BEFORE the generic `*.mjs` block: regex locations are tried in
# order, and the engine's `.mjs` modules need both the JS MIME type and caching.
ENGINE_CACHE_LOCATION = """
	# Engine ES modules: same build-id cache, correct JavaScript MIME type.
	location ~ "^/assets/suite/unified/[^/]+/[0-9a-f]{6,64}/.+\\.mjs$" {
		types { }
		default_type application/javascript;
		try_files $uri =404;
		add_header Cache-Control "public, max-age=31536000, immutable";
		include /etc/nginx/snippets/security_headers.conf;
		gzip_static on;
	}

	# Everything else in a versioned engine build (wasm, css, js, svg, fonts).
	# `current.json` has no build-id segment and is deliberately NOT matched:
	# it is how a page discovers the newest build.
	location ~ "^/assets/suite/unified/[^/]+/[0-9a-f]{6,64}/" {
		try_files $uri =404;
		add_header Cache-Control "public, max-age=31536000, immutable";
		include /etc/nginx/snippets/security_headers.conf;
		gzip_static on;
	}

"""

# The host nginx terminates TLS and forwards every path (including /collab)
# to 127.0.0.1:8080 with WebSocket upgrade. This stack nginx location mirrors
# /socket.io and strips the /collab prefix before proxying to the relay service.
COLLAB_LOCATION = """
	location /collab {
		proxy_http_version 1.1;
		proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
		proxy_set_header X-Forwarded-Proto $proxy_x_forwarded_proto;
		proxy_set_header Upgrade $http_upgrade;
		proxy_set_header Connection "upgrade";
		proxy_set_header X-Frappe-Site-Name $host;
		proxy_set_header Origin $proxy_x_forwarded_proto://$host;
		proxy_set_header Host $host;
		rewrite ^/collab/?(.*)$ /$1 break;
		# Resolve via Docker's embedded DNS at request time so nginx starts even
		# when the relay container is still coming up or restarting.
		resolver 127.0.0.11 valid=10s ipv6=off;
		set $relay_upstream "opendoc-share:8100";
		proxy_pass http://$relay_upstream;
		proxy_read_timeout 300s;
	}
"""

def _drop_locations(text: str, contains: str) -> tuple[str, int]:
    """Remove every `location` block whose body mentions `contains`.

    Braces are counted so nested blocks cannot truncate the removal, and the
    block is taken from its `location` keyword to its matching `}`. The old
    ONLYOFFICE patches are removed by this the first time the new image runs
    against a container that still carries them.
    """
    out: list[str] = []
    index = 0
    removed = 0
    pattern = re.compile(r"(?m)^[ \t]*location\b[^\n{]*\{")
    while True:
        match = pattern.search(text, index)
        if not match:
            out.append(text[index:])
            break
        depth = 0
        end = match.end() - 1
        while end < len(text):
            char = text[end]
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    break
            end += 1
        block = text[match.start() : end + 1]
        if contains in block:
            out.append(text[index : match.start()])
            index = end + 1
            if text[index : index + 1] == "\n":
                index += 1
            removed += 1
        else:
            out.append(text[index : match.end()])
            index = match.end()
    return "".join(out), removed


def strip_onlyoffice(text: str) -> tuple[str, bool]:
    """Delete the document-server routes an older image installed.

    Two surfaces existed: a bearer-header exemption for the server's callback
    endpoints, and a proxy for the editor's own assets and socket. Neither
    belongs on a site whose Office files are edited by the owned engines.
    """
    changed = False
    text, count = re.subn(
        r"[ \t]*# >>> suite: document-server editor routes.*?"
        r"# <<< suite: document-server editor routes[^\n]*\n?",
        "",
        text,
        flags=re.DOTALL,
    )
    if count:
        changed = True
        print(f"nginx: removed the marked document-server route block")
    text, count = _drop_locations(text, "proxy_pass http://onlyoffice")
    if count:
        changed = True
        print(f"nginx: removed {count} document-server route block(s)")
    text, count = _drop_locations(
        text, "suite\\.drive\\.api\\.office\\.(source|builder_script|callback)"
    )
    if count:
        changed = True
        print(f"nginx: removed the ONLYOFFICE auth exemption")
    return text, changed




def patch_nginx() -> None:
    # Prefer the runtime template: that is what the frontend container renders
    # on every start. Fall back to the generated file so the script can also be
    # run on a live container.
    target = NGINX_TEMPLATE if NGINX_TEMPLATE.is_file() else Path(NGINX_CONF)
    if not target.is_file():
        raise SystemExit("nginx: neither the template nor frappe.conf exists")
    text = target.read_text(encoding="utf-8")
    changed = False

    # Guard on a marker unique to CACHE_LOCATION: engine build caching also
    # uses `max-age=31536000, immutable` and `gzip_static on`, so broad guards
    # would silently skip one of the two blocks.
    if "# Vite emits content-hashed names" in text:
        print(f"nginx: asset caching already present in {target}")
    else:
        pattern = re.compile(
            r"[ \t]*location /assets \{[ \t\r\n]*try_files \$uri =404;[ \t\r\n]*\}",
            re.MULTILINE,
        )
        match = pattern.search(text)
        if not match:
            raise SystemExit(f"nginx: could not find the /assets location block in {target}")

        text = text[: match.end()] + "\n" + CACHE_LOCATION + text[match.end() :]
        changed = True
        print(f"nginx: added immutable caching for content-hashed assets in {target}")

    # The engines' ES modules are `.mjs`, which the image's mime.types resolves
    # to application/octet-stream, and module loading refuses anything that is
    # not JavaScript. Empty `types` clears that mapping for this location only,
    # and default_type supplies the right one.
    if "types { }" in text and "mjs" in text:
        print(f"nginx: .mjs module MIME type already present in {target}")
    else:
        anchor = "\tlocation /assets {"
        if anchor not in text:
            raise SystemExit(f"nginx: could not find the /assets assets block in {target}")
        block = (
            "\t# The OpenDoc engine is ES modules named *.mjs; the stock\n"
            "\t# mime.types answers them with application/octet-stream, which\n"
            "\t# module loading rejects.\n"
            "\tlocation ~* \\.mjs$ {\n"
            "\t\ttypes { }\n"
            "\t\tdefault_type application/javascript;\n"
            "\t\ttry_files $uri =404;\n"
            "\t}\n\n"
        )
        text = text.replace(anchor, block + anchor, 1)
        changed = True
        print(f"nginx: routed *.mjs to application/javascript in {target}")

    # Engine builds are immutable and carry a precompressed wasm. Add these
    # BEFORE the generic *.mjs location so regex order gives engine modules the
    # caching/MIME rules above instead of the image's bare JS rule.
    if "# Engine ES modules: same build-id cache" in text:
        print(f"nginx: engine build caching already present in {target}")
    else:
        anchor = "\tlocation ~* \\.mjs$ {"
        if anchor not in text:
            raise SystemExit(f"nginx: could not find the *.mjs location in {target}")
        text = text.replace(anchor, ENGINE_CACHE_LOCATION + anchor, 1)
        changed = True
        print(f"nginx: added immutable caching and precompressed wasm for engine builds in {target}")

    if "location /collab {" in text:
        print(f"nginx: /collab relay route already present in {target}")
    else:
        anchor = "\tlocation /socket.io {"
        if anchor not in text:
            anchor = "\tlocation / {"
        if anchor in text:
            text = text.replace(anchor, COLLAB_LOCATION + anchor, 1)
            changed = True
            print(f"nginx: added /collab WebSocket route with prefix stripping in {target}")
        else:
            print(f"nginx: no /socket.io or / location in {target} (stand-in base); skipping /collab route")

    text, stripped = strip_onlyoffice(text)
    if stripped:
        changed = True
    else:
        print(f"nginx: no document-server routes in {target}")

    # The engines are WebAssembly: ~9 MB for OpenCalc, ~28 MB for OpenDoc, and
    # nginx's stock `gzip_types` has no entry for `application/wasm`, so every
    # cold open shipped all of it uncompressed. That is the difference between
    # a few seconds and a minute on a phone.
    gzip_block = re.search(r"gzip_types[^;]*;", text)
    if not gzip_block:
        print(f"nginx: no gzip_types block in {target}, nothing to add for wasm")
    elif "application/wasm" in gzip_block.group(0):
        print(f"nginx: wasm compression already present in {target}")
    else:
        block = gzip_block.group(0)
        if "text/x-component;" not in block:
            raise SystemExit(f"nginx: unexpected gzip_types block in {target}")
        text = text.replace(
            block,
            block.replace("text/x-component;", "text/x-component\n\t\tapplication/wasm;"),
            1,
        )
        changed = True
        print(f"nginx: added application/wasm to gzip_types in {target}")

    if changed:
        target.write_text(text, encoding="utf-8")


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
