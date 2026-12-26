#!/usr/bin/env bash
# Forced command for the read-only backup SSH key.
# Allows only listing and streaming stored encrypted archives; no writes, no shell.
set -euo pipefail
BASE=/var/backups/home-office
# OpenSSH forced commands pass the client's command in SSH_ORIGINAL_COMMAND.
read -r -a argv <<< "${SSH_ORIGINAL_COMMAND:-}"
cmd=${argv[0]:-}
case "$cmd" in
  list)
    find "$BASE/daily" "$BASE/weekly" -maxdepth 1 -type f -name 'home-office-*.age' -printf '%p %s\n' | sort
    ;;
  get)
    name=${argv[1]:-}
    [[ "$name" =~ ^home-office-[0-9]{8}T[0-9]{6}Z\.age$ ]] || { echo "bad archive name" >&2; exit 2; }
    for sub in daily weekly; do
      if [ -f "$BASE/$sub/$name" ]; then
        cat "$BASE/$sub/$name"
        exit 0
      fi
    done
    echo "archive not found" >&2
    exit 3
    ;;
  *)
    echo "read-only: list | get <home-office-*.age>" >&2
    exit 2
    ;;
esac
