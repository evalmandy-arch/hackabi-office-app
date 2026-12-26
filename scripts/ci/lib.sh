#!/usr/bin/env bash
# Shared helpers for the CI gates (sourced, never executed).
#
# Every check is a `step`: it runs, records PASS/FAIL with its exit code and
# duration, and returns, so the remaining independent checks still run. The
# gate's final `summary` prints the table and fails only at the end.

RESULTS_FILE=${RESULTS_FILE:-$(mktemp)}
: > "$RESULTS_FILE"

# Every gate log starts with the commit it tested.
print_commit() {
  echo "tested commit: $(git -C "${1:-.}" rev-parse HEAD 2>/dev/null || echo unknown)"
}

step() {
  local name=$1
  shift
  echo "::group::$name"
  local start=$SECONDS
  "$@"
  local rc=$?
  local duration=$((SECONDS - start))
  echo "::endgroup::"
  if [ $rc -eq 0 ]; then
    printf 'PASS\t%s\t%ss\n' "$name" "$duration" | tee -a "$RESULTS_FILE"
  else
    printf 'FAIL\t%s\t%ss\trc=%s\n' "$name" "$duration" "$rc" | tee -a "$RESULTS_FILE"
  fi
  return $rc
}

summary() {
  local rc=0
  echo "### Verification summary"
  echo ""
  echo "| check | result |"
  echo "| --- | --- |"
  while IFS=$'\t' read -r result name time extra; do
    echo "| $name | $result ${extra:+($extra)} $time |"
    [ "$result" = PASS ] || rc=1
  done < "$RESULTS_FILE"
  if [ $rc -eq 0 ]; then echo "overall: PASS"; else echo "overall: FAIL"; fi
  return $rc
}

require() {
  command -v "$1" >/dev/null 2>&1 || {
    echo "missing required command: $1" >&2
    return 1
  }
}
