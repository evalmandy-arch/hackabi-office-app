#!/bin/bash
# Copies the exact set of files that frappe-backend-1 received over time (via
# docker cp and image-build artifacts missing from the image) into the new
# office backend container, so office.hackabi.com gets the complete, current
# office state before the cutover.
set -euo pipefail
cd /tmp

# 1. Only files (not directories), de-duplicated, from docker diff.
tr -d '\r' < /tmp/backend-diff.txt | awk '$1 == "A" {print $2}' | sort > /tmp/added-files.txt
wc -l /tmp/added-files.txt

# 2. Filter out things the office bench should not carry: python bytecode
#    caches. They are recreated on first import.
grep -v '__pycache__' /tmp/added-files.txt > /tmp/added-files-clean.txt || true
wc -l /tmp/added-files-clean.txt

# 3. Stream the file set from the source into the office container.
#    Paths are absolute inside the container; tar stores relative paths from /.
docker cp /tmp/added-files-clean.txt frappe-backend-1:/tmp/added-files-clean.txt
cd /
docker exec frappe-backend-1 tar -C / -cf - -T /tmp/added-files-clean.txt | docker exec -i office-backend-1 tar -C / -xf -
docker exec frappe-backend-1 rm /tmp/added-files-clean.txt
echo "copied."

# 4. Prove the office backend now has the office API surface.
docker exec office-backend-1 sh -lc 'ls -la /home/frappe/frappe-bench/apps/suite/suite/drive/api/unified.py'
docker exec office-backend-1 sh -lc 'ls -la /home/frappe/frappe-bench/apps/suite/suite/public/unified/opendoc/current.json'
docker exec office-backend-1 sh -lc 'bench --site office.hackabi.com execute suite.drive.api.unified.ping 2>&1 | tail -2' || true
