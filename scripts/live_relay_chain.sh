#!/usr/bin/env bash
set -euo pipefail
python3 /opt/home-office/scripts/live_relay_chain.py "$1" "${2:-}"
