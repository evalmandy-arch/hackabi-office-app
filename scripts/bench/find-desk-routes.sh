#!/bin/bash
set -euo pipefail
for NAME in $(docker ps --format '{{.Names}}'); do
  labels=$(docker inspect "$NAME" --format '{{json .Config.Labels}}')
  if echo "$labels" | grep -q 'desk.hackabi.com'; then
    echo "== $NAME =="
    echo "$labels" | tr ',' '\n' | grep -E 'rule|priority|service' | grep -iE 'desk|front|http|office-api|suite-start' | sed 's/^{"//; s/}$//'
  fi
done
