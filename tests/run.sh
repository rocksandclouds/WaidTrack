#!/usr/bin/env bash
# Alle Tests, je Datei ein eigener Prozess (jeder Test hat seine eigene Datenbank)
set -uo pipefail
cd "$(dirname "$0")/.."
out="$(mktemp -d)"
trap 'rm -rf "$out"' EXIT
pids=()
for f in tests/test_*.py; do
  .venv/bin/pytest -q --basetemp="$out/$(basename "$f" .py)" -p no:cacheprovider "$f" >"$out/$(basename "$f").log" 2>&1 &
  pids+=($!)
done
status=0
for p in "${pids[@]}"; do wait "$p" || status=1; done
cat "$out"/*.log
exit $status
