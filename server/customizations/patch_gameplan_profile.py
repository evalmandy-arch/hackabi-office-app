import glob, os, re

BASE = os.path.join(os.environ.get("BENCH_DIR", "/home/frappe/frappe-bench"), "apps/gameplan")

# 1) Source patches (for future rebuilds)
p = f"{BASE}/frontend/src/router.ts"
s = open(p, encoding="utf-8").read()
if "raven/profile" not in s:
    needle = "path: '/more',\n    name: 'More',"
    if needle in s:
        s = s.replace(needle, needle + "\n    beforeEnter: () => { window.location.replace('/raven/profile') },", 1)
        open(p, "w", encoding="utf-8").write(s)
        print("router.ts: /more redirects to consolidated Raven Profile")

p = f"{BASE}/frontend/src/utils/useTheme.ts"
s = open(p, encoding="utf-8").read()
if "raven-theme" not in s:
    s = s.replace("localStorage.setItem('theme', theme)",
                  "localStorage.setItem('theme', theme)\n  localStorage.setItem('raven-theme', theme)", 1)
    open(p, "w", encoding="utf-8").write(s)
    print("useTheme.ts: syncs raven-theme")

# 2) Built asset patches (active SPA on the VPS)
assets = f"{BASE}/gameplan/public/frontend/assets"
for p in glob.glob(f"{assets}/router-*.js"):
    s = open(p, encoding="utf-8").read()
    needle = "{path:`/more`,name:`More`,component:"
    if "raven/profile" not in s and needle in s:
        s = s.replace(needle, "{path:`/more`,name:`More`,beforeEnter(){window.location.replace('/raven/profile')},component:", 1)
        open(p, "w", encoding="utf-8").write(s)
        print(os.path.basename(p) + ": /more -> /raven/profile")

for p in glob.glob(f"{assets}/index-*.js"):
    s = open(p, encoding="utf-8").read()
    needle = "localStorage.setItem(`theme`,e)"
    if "raven-theme" not in s and needle in s:
        s = s.replace(needle, "localStorage.setItem(`theme`,e),localStorage.setItem(`raven-theme`,e)", 1)
        open(p, "w", encoding="utf-8").write(s)
        print(os.path.basename(p) + ": theme sync")

p = f"{BASE}/gameplan/www/g.html"
s = open(p, encoding="utf-8").read()
needle = "localStorage.getItem('theme')"
if "raven-theme" not in s and needle in s:
    s = s.replace(needle, "(localStorage.getItem('raven-theme') || localStorage.getItem('theme'))", 1)
    open(p, "w", encoding="utf-8").write(s)
    print("g.html: theme fallback")
