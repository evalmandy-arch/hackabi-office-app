"""Sanity check run at image build time so a broken image never gets published."""

import ast
import pathlib
import sys

ROOT = pathlib.Path("/home/frappe/frappe-bench/apps/suite/suite")

EXPECTED = [
    "hooks.py",
    "drive/api/files.py",
    "drive/api/office.py",
    "drive/api/rooms.py",
    "drive/utils/overrides.py",
    "writer/api/links.py",
    "suite_core/api/__init__.py",
    "suite_core/api/forms.py",
    "suite_core/api/office_forms.py",
    "www/office.html",
]

missing = [rel for rel in EXPECTED if not (ROOT / rel).is_file()]
if missing:
    sys.exit(f"missing suite files: {', '.join(missing)}")

for rel in EXPECTED:
    path = ROOT / rel
    if path.suffix == ".py":
        try:
            ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError as exc:
            sys.exit(f"syntax error in {rel}: {exc}")

try:
    import reportlab
except ImportError as exc:  # pragma: no cover
    sys.exit(f"reportlab is not importable by the bench env: {exc}")

print(f"suite sources OK, reportlab {reportlab.Version}")
