#!/usr/bin/env bash
# Runs git pull --rebase on every AdoptAI repo (BE/FE/STT/VISION + infra itself).
# Safe to rerun — repos that haven't been cloned yet are skipped.
set -euo pipefail

INFRA_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORKSPACE_ROOT="$(cd "$INFRA_ROOT/.." && pwd)"

DIRS=(
  "$WORKSPACE_ROOT/be"
  "$WORKSPACE_ROOT/fe"
  "$WORKSPACE_ROOT/STT"
  "$WORKSPACE_ROOT/VISION"
  "$INFRA_ROOT"
)

for dir in "${DIRS[@]}"; do
  name="$(basename "$dir")"
  if [ ! -d "$dir/.git" ]; then
    echo "skip: $name (not cloned)"
    continue
  fi
  echo "sync: $name"
  git -C "$dir" pull --rebase
done
