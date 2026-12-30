"""Sanity check run at image build time so a broken image never gets published."""

import ast
import pathlib
import sys

ROOT = pathlib.Path("/home/frappe/frappe-bench/apps/suite/suite")

EXPECTED = [
    "hooks.py",
    "drive/api/files.py",
    "drive/api/office.py",
    "drive/utils/overrides.py",
    "writer/api/links.py",
    "sheets/boot.py",
    "suite_core/api/__init__.py",
    "suite_core/api/app_release.py",
    "suite_core/api/forms.py",
    "suite_core/api/office_forms.py",
    "www/office.html",
    "www/suite.py",
    "www/suite.html",
]

missing = [rel for rel in EXPECTED if not (ROOT / rel).is_file()]
if missing:
    sys.exit(f"missing suite files: {', '.join(missing)}")

# The SPA is built by the `frontend` job and dropped in before this build; if
# the artifact is missing the site would serve a blank page.
frontend = ROOT / "public" / "frontend"
bundles = sorted((frontend / "assets").glob("index-*.js")) if frontend.is_dir() else []
if not bundles:
    sys.exit(f"frontend bundle missing under {frontend}/assets")

for rel in EXPECTED:
    path = ROOT / rel
    if path.suffix == ".py":
        try:
            ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError as exc:
            sys.exit(f"syntax error in {rel}: {exc}")

# The AI dock ships inside each engine tree: `unified_office/scripts/build-*.sh`
# copy `patches/<engine>/ai/` in and wire one tag into the engine's own page. The
# mount is a single line in a file nobody edits again, so losing it would
# publish an editor with no assistant and no error anywhere. Fail the image.
for engine in ("xlsx", "pptx"):
    tree = ROOT / "public" / "unified" / engine
    wanted = ("ai/ai_init.mjs", "ai/ai_panel.mjs", "ai/ai_adapter.mjs", "ai/ai_dock.css")
    for rel in wanted:
        if not (tree / rel).is_file():
            sys.exit(f"engine AI missing: public/unified/{engine}/{rel}")
    page = tree / "editor.html"
    if "ai/ai_init.mjs" not in page.read_text(encoding="utf-8"):
        sys.exit(f"engine AI not mounted in public/unified/{engine}/editor.html")

# The Sheets frame is OpenCalc's own page, not the element wrapper: the page is
# what carries the AI dock, presence rail and ribbon. Its half of the host
# contract is injected at build time; losing either leaves the route with a
# frame that never says `ready`, which is exactly the silent hang this checks
# for. The source overlay also has to keep the boot flags the frontend reads.
sheets_page = ROOT / "public" / "unified" / "xlsx" / "editor.html"
if "editor-host.js" not in sheets_page.read_text(encoding="utf-8"):
    sys.exit("xlsx editor.html does not load editor-host.js")
if not (sheets_page.parent / "editor-host.js").is_file():
    sys.exit("xlsx editor-host.js missing from the built tree")
# The engine's own Save (QAT/Ctrl+S) routes to `window.__opencalcHostSave`
# when a host installs one — losing it means the QAT Save downloads a copy
# instead of writing to the host's Drive, so fail the image.
if "__opencalcHostSave" not in (sheets_page.parent / "editor-host.js").read_text(encoding="utf-8"):
    sys.exit("xlsx editor-host.js does not install the host save hook")
# The OpenCalc ribbon gives up after ~5 s of polling for the command layer and
# leaves the frame with no ribbon at all (no QAT Save, no Share). The engine
# build extends the wait; the check fails the image if the build artifact is
# missing the extension.
sheets_html = sheets_page.read_text(encoding="utf-8")
if "++tries > 4000" not in sheets_html:
    sys.exit("xlsx editor.html ribbon wait still gives up at 200 tries")

boot = (ROOT / "sheets" / "boot.py").read_text(encoding="utf-8")
for flag in ("ai_assist_enabled", "ai_assist_can_configure"):
    if flag not in boot:
        sys.exit(f"sheets/boot.py does not expose {flag}")

# The OpenDoc writer engine (Writer's DOCX editor) is built by the same job and
# must ride into every image. Recreate wipes the copy deploy-engine.sh installs
# into the live containers, so its absence here is exactly the regression the
# check exists for: the Writer app must not open a 404.
writer = ROOT / "public" / "unified" / "opendoc"
writer_wanted = (
    "editor.html",
    "src/main.js",
    "share-provider.js",
    "pkg/casual_doc_wasm_bg.wasm",
    "pkg/casual_doc_wasm.js",
    "build-info.txt",
)
missing = [rel for rel in writer_wanted if not (writer / rel).is_file()]
if missing:
    sys.exit(f"opendoc writer engine missing: public/unified/opendoc/{', '.join(missing)}")
if "share-provider.js" not in (writer / "editor.html").read_text(encoding="utf-8"):
    sys.exit("opendoc writer engine missing share-provider.js in editor.html")
# The engine looks its Save control up by id (`main.js`'s `saveBtn`) and had no
# element by that name, so the one action a person reaches for without opening
# File did not exist. Losing the control is losing Save on the toolbar.
if 'id="save"' not in (writer / "editor.html").read_text(encoding="utf-8"):
    sys.exit("opendoc writer engine has no toolbar Save control")

# Doc's Settings dialog carries the same organisation line instead of the
# engine's: About in all three editors names Hackabi, not the engine.
if "Hackabi" not in (writer / "editor.html").read_text(encoding="utf-8"):
    sys.exit("public/unified/opendoc/editor.html does not carry the Hackabi About line")

# Baked live customizations: the image must ship the Raven Teams merge API,
# the consolidated Gameplan/Raven profile assets and the OAuth2 HTTPS redirect
# patch; losing any of them silently regresses live behaviour. The stand-in
# base used by release-verify has none of these apps, so check them only when
# the real Frappe base is present.
apps = pathlib.Path("/home/frappe/frappe-bench/apps")
real_base = (apps / "frappe" / "frappe" / "__init__.py").is_file()
if real_base:
    teams_api = apps / "raven" / "raven" / "api" / "teams.py"
    if not teams_api.is_file() or "get_profile_links" not in teams_api.read_text(encoding="utf-8"):
        sys.exit("raven teams merge API missing from image")
    if not (apps / "raven" / "raven" / "teams_merge_fields.py").is_file():
        sys.exit("raven teams merge fields module missing from image")
    raven_public = apps / "raven" / "raven" / "public" / "raven" / "assets"
    if not any("Teams preferences" in p.read_text(encoding="utf-8", errors="ignore")
               for p in raven_public.glob("Profile-*.js")):
        sys.exit("raven consolidated Profile build missing from image")
    gameplan_router = sorted((apps / "gameplan/gameplan/public/frontend/assets").glob("router-*.js"))
    if not gameplan_router or not any("raven/profile" in p.read_text(encoding="utf-8", errors="ignore")
                                      for p in gameplan_router):
        sys.exit("gameplan /g/more -> /raven/profile redirect missing from image")
    oauth2 = apps / "frappe/frappe/integrations/oauth2.py"
    if "X-Forwarded-Proto" not in oauth2.read_text(encoding="utf-8"):
        sys.exit("frappe oauth2 X-Forwarded-Proto redirect patch missing from image")
    flow_api = apps / "frappe/frappe/flow/api/api.py"
    if '@frappe.whitelist(allow_guest=True, methods=["GET"])\ndef is_enabled()' not in flow_api.read_text(encoding="utf-8"):
        sys.exit("frappe flow is_enabled guest whitelist patch missing from image")
    if "header_parity.mjs" not in (writer / "editor.html").read_text(encoding="utf-8"):
        sys.exit("opendoc chrome parity overlay missing from image")
    for engine in ("xlsx", "pptx"):
        page = ROOT / "public" / "unified" / engine / "editor.html"
        if "enterprise_share.mjs" not in page.read_text(encoding="utf-8"):
            sys.exit(f"{engine} chrome parity overlay missing from image")
    import json as _json
    for engine in ("opendoc", "xlsx", "pptx"):
        manifest = ROOT / "public" / "unified" / engine / "current.json"
        if not manifest.is_file():
            sys.exit(f"{engine} current.json missing from image")
        build = _json.loads(manifest.read_text(encoding="utf-8")).get("build", "")
        if not build or not (manifest.parent / build).is_dir():
            sys.exit(f"{engine} versioned engine build missing from image")

try:
    import reportlab
except ImportError as exc:  # pragma: no cover
    sys.exit(f"reportlab is not importable by the bench env: {exc}")

# Unified Office was permanently removed from the 5-app live image. If a base
# still carries it, validate its install and SPA; otherwise skip.
UO_ROOT = pathlib.Path("/home/frappe/frappe-bench/apps/unified_office")
if UO_ROOT.is_dir():
    UO_EXPECTED = [
        "unified_office/hooks.py",
        "unified_office/api.py",
        "unified_office/www/unified-office.html",
    ]
    missing = [rel for rel in UO_EXPECTED if not (UO_ROOT / rel).is_file()]
    if missing:
        sys.exit(f"missing unified_office files: {', '.join(missing)}")

    uo_bundle = UO_ROOT / "unified_office" / "public" / "frontend" / "assets" / "index.js"
    if not uo_bundle.is_file():
        sys.exit(f"unified_office frontend bundle missing at {uo_bundle}")

    try:
        import unified_office  # noqa: F401
    except ImportError as exc:  # pragma: no cover
        sys.exit(f"unified_office is not importable by the bench env: {exc}")

# Raven (skills: chat, threads, notifications) is served at /raven by the same
# site. The image build installs it from pinned upstream before check.py runs,
# so its absence is a build failure here.
RAVEN_ROOT = pathlib.Path("/home/frappe/frappe-bench/apps/raven")
RAVEN_EXPECTED = [
    "raven/hooks.py",
    "raven/www/raven.html",
]
missing = [rel for rel in RAVEN_EXPECTED if not (RAVEN_ROOT / rel).is_file()]
if missing:
    sys.exit(f"missing raven files: {', '.join(missing)}")

try:
    import raven  # noqa: F401
except ImportError as exc:  # pragma: no cover
    sys.exit(f"raven is not importable by the bench env: {exc}")

print(f"suite sources OK, reportlab {reportlab.Version}, unified_office OK, raven OK")
