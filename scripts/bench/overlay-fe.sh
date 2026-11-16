#!/bin/bash
# Copies the engine assets that frappe-frontend-1 carries in its writable
# layer into office-frontend-1, so /assets/suite/unified/* resolves in the
# office bench exactly as in the desk bench.
set -euo pipefail
cd /tmp

tr -d '\r' < /tmp/frontend-diff.txt | awk '$1 == "A" { print $2 }' | grep '/unified/' > /tmp/fe-unified.txt
wc -l /tmp/fe-unified.txt
docker cp /tmp/fe-unified.txt frappe-frontend-1:/tmp/fe-unified.txt
docker exec frappe-frontend-1 tar -C / -cf - -T /tmp/fe-unified.txt 2>/tmp/fe-tar.log | docker exec -i office-frontend-1 tar -C / -xf -
docker exec frappe-frontend-1 rm /tmp/fe-unified.txt
docker exec office-frontend-1 sh -lc 'ls -la /home/frappe/frappe-bench/apps/suite/suite/public/unified/opendoc/current.json; cat /home/frappe/frappe-bench/apps/suite/suite/public/unified/opendoc/current.json'
