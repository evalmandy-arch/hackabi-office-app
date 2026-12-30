#!/usr/bin/env python3
"""Merge Home Office custom hook entries into upstream frappe/suite v0.1.0 hooks.py.

Reads our fork's hooks.py (from origin/main) and the upstream hooks.py in this
worktree, combines list/dict hooks, and writes the merged result. Prepending our
website_route_rules keeps Home Office routes (Teams/Chat/Sign/Booking/Assistant)
authoritative. Never overwrites upstream-only hooks.
"""
import ast
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UP = ROOT / "server/suite/hooks.py"
OURS = subprocess.check_output(
    ["git", "show", "origin/main:server/suite/hooks.py"],
    cwd=ROOT,
    text=True,
    encoding="utf-8",
    errors="replace",
)


def parse(src):
    tree = ast.parse(src)
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            try:
                out[node.targets[0].id] = ast.literal_eval(node.value)
            except (ValueError, TypeError):
                pass
    return out


def fmt(value, indent=0):
    pad = " " * indent
    if isinstance(value, list):
        if not value:
            return "[]"
        return "[\n" + "".join(f"{pad}    {fmt(x, indent+4)},\n" for x in value) + pad + "]"
    if isinstance(value, dict):
        if not value:
            return "{}"
        return "{\n" + "".join(
            f"{pad}    {fmt(k, indent+4)}: {fmt(v, indent+4)},\n" for k, v in value.items()
        ) + pad + "}"
    return repr(value)


o, u = parse(OURS), parse(UP.read_text(encoding="utf-8"))
merged = dict(u)
for key, oval in o.items():
    uval = merged.get(key)
    if isinstance(oval, list) and isinstance(uval, list):
        if key == "website_route_rules":
            merged[key] = oval + [x for x in uval if x not in oval]
        else:
            merged[key] = uval + [x for x in oval if x not in uval]
    elif isinstance(oval, dict) and isinstance(uval, dict):
        d = dict(uval)
        for k, v in oval.items():
            if k not in d:
                d[k] = v
            elif isinstance(v, list) and isinstance(d[k], list):
                d[k] = d[k] + [x for x in v if x not in d[k]]
            elif isinstance(v, dict) and isinstance(d[k], dict):
                d[k] = {**v, **d[k]}
        merged[key] = d
    elif key not in merged:
        merged[key] = oval

UP.write_text(
    "# Merged upstream frappe/suite v0.1.0 + Home Office customizations.\n"
    + "from . import __version__ as app_version\n\n"
    + "\n".join(f"{k} = {fmt(v)}" for k, v in merged.items()) + "\n",
    encoding="utf-8",
)
print("merged", len(merged), "hooks into", UP)
