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
# copy `patches/<engine>/ai/` in and wire one tag into the engine's own page.
# The mount is a single line in a file nobody edits again, so losing it would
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
boot = (ROOT / "sheets" / "boot.py").read_text(encoding="utf-8")
for flag in ("ai_assist_enabled", "ai_assist_can_configure"):
    if flag not in boot:
        sys.exit(f"sheets/boot.py does not expose {flag}")

# The shell renders those boot values into `window.frappe.boot`, which is where
# the Sheets client reads them. Losing the shim does not error anywhere - the
# gate is simply `undefined`, so the collaboration socket is never opened and
# the app silently stays single-user. Fail the image instead.
shell = (ROOT / "www" / "suite.html").read_text(encoding="utf-8")
for marker in ("window.frappe", "collab_v2", "collab_ws_url", "ai_assist_can_configure"):
    if marker not in shell:
        sys.exit(f"www/suite.html does not render {marker} into window.frappe.boot")
# The session id the collaboration socket authenticates with belongs to
# /sheets; the template only emits what the page's boot payload carries, and
# the payload only carries it there.
suite_page = (ROOT / "www" / "suite.py").read_text(encoding="utf-8")
if 'startswith("/sheets")' not in suite_page or "context.boot.sid" not in suite_page:
    sys.exit("www/suite.py does not scope the collaboration sid to /sheets")
if "_extend_boot_for_shell" not in suite_page:
    sys.exit("www/suite.py does not extend the shell boot with the sheets flags")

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

try:
    import reportlab
except ImportError as exc:  # pragma: no cover
    sys.exit(f"reportlab is not importable by the bench env: {exc}")

# Unified Office ships in the same image but on its own site. Check that the
# editable install resolves and that its SPA came across with the artifact.
UO_ROOT = pathlib.Path("/home/frappe/frappe-bench/apps/unified_office")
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
