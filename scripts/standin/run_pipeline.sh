#!/bin/bash
# TEST ONLY. Builds the T0.1 Dockerfile against a clearly labelled stand-in
# base, times cold vs warm `make release`-equivalent image builds, verifies the
# image with bench version + a throwaway site in a scratch container, and
# compares file-tree hashes with SOURCE_DATE_EPOCH. Never touches live.
set -uo pipefail
ROOT=/tmp/ho-img-build
LOG=/tmp/ho-img-pipeline.log
exec > >(tee -a "$LOG") 2>&1
echo "== stand-in image pipeline $(date -u +%Y-%m-%dT%H:%M:%SZ) =="

BENCH=office-backend-1
mkdir -p "$ROOT/server/suite/public" "$ROOT/server/unified_office/unified_office/public"

echo "== copy build inputs (read-only from live container) =="
# The app sources come from the repo tarball already extracted at /tmp/ho-img-src.
cp -a /tmp/ho-img-src/server/. "$ROOT/server/"
sudo -n docker cp "$BENCH:/home/frappe/frappe-bench/apps/suite/suite/public/frontend" "$ROOT/server/suite/public/frontend"
sudo -n docker cp "$BENCH:/home/frappe/frappe-bench/apps/suite/suite/public/unified" "$ROOT/server/suite/public/unified"
sudo -n docker cp "$BENCH:/home/frappe/frappe-bench/apps/suite/suite/www/suite.html" "$ROOT/server/suite/www/suite.html"
sudo -n docker cp "$BENCH:/home/frappe/frappe-bench/apps/unified_office/unified_office/public/frontend" "$ROOT/server/unified_office/unified_office/public/frontend"
echo "assets copied"

echo "== build TEST-ONLY stand-in base =="
sudo -n docker build -t ho-standin-base:test "$ROOT/scripts/standin" || { echo "FAIL stand-in build"; exit 1; }

echo "== cold image build (SOURCE_DATE_EPOCH=0) =="
rm -rf /tmp/ho-img-cache
start=$(date +%s)
DOCKER_BUILDKIT=1 sudo -n docker build \
  --build-arg BASE_IMAGE=ho-standin-base:test \
  --build-arg SOURCE_DATE_EPOCH=0 \
  --cache-from type=local,src=/tmp/ho-img-cache \
  --cache-to type=local,dest=/tmp/ho-img-cache-new,mode=max \
  -t ho-app:cold "$ROOT/server" > /tmp/ho-img-cold.log 2>&1
rc=$?; cold=$(( $(date +%s) - start ))
echo "cold: exit=$rc seconds=$cold"
tail -5 /tmp/ho-img-cold.log
[ $rc -eq 0 ] || exit 1

echo "== warm image build =="
start=$(date +%s)
DOCKER_BUILDKIT=1 sudo -n docker build \
  --build-arg BASE_IMAGE=ho-standin-base:test \
  --build-arg SOURCE_DATE_EPOCH=0 \
  --cache-from type=local,src=/tmp/ho-img-cache-new \
  -t ho-app:warm "$ROOT/server" > /tmp/ho-img-warm.log 2>&1
rc=$?; warm=$(( $(date +%s) - start ))
echo "warm: exit=$rc seconds=$warm"
tail -5 /tmp/ho-img-warm.log
[ $rc -eq 0 ] || exit 1
python3 - "$cold" "$warm" <<'PY'
import sys
cold, warm = int(sys.argv[1]), int(sys.argv[2])
ratio = warm / cold if cold else 0
print(f"warm/cold = {ratio:.2%} (target < 30%)", "PASS" if ratio < 0.30 else "FAIL")
PY

echo "== verify image: bench version =="
sudo -n docker run --rm --entrypoint bench ho-app:cold version

echo "== throwaway site in scratch container (never live) =="
sudo -n docker rm -f ho-scratch >/dev/null 2>&1 || true
sudo -n docker run -d --name ho-scratch --entrypoint sleep ho-app:cold infinity >/dev/null
sudo -n docker exec ho-scratch bench new-site t0test.internal --db-host scratch --admin-password test
sudo -n docker exec ho-scratch bench --site t0test.internal list-apps
sudo -n docker exec -d ho-scratch bench start
sleep 3
sudo -n docker exec ho-scratch python3 -c \
  'import urllib.request; print("site HTTP", urllib.request.urlopen("http://127.0.0.1:8000", timeout=5).status)'
sudo -n docker rm -f ho-scratch >/dev/null

echo "== file-tree hashes with SOURCE_DATE_EPOCH=0 =="
hash_tree() {
  sudo -n docker run --rm --entrypoint bash "$1" -c \
    'cd /home/frappe/frappe-bench && bench version && find /home/frappe/frappe-bench /etc/home-office-image-versions.txt -type f -print0 | sort -z | xargs -0 sha256sum' \
    > "$2"
}
hash_tree ho-app:cold /tmp/ho-img-tree-cold.txt
hash_tree ho-app:warm /tmp/ho-img-tree-warm.txt
if diff -u /tmp/ho-img-tree-cold.txt /tmp/ho-img-tree-warm.txt; then
  echo "PASS: image file trees identical"
else
  echo "FAIL: image file trees differ"
fi
echo "== done =="
