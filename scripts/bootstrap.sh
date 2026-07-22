#!/usr/bin/env bash
# Clones the AdoptAI service repos side-by-side with this one, under the
# shared workspace root (adoptAI/BE, adoptAI/FE, ...). Safe to rerun —
# already-cloned repos are skipped.
set -euo pipefail

ORG="AI-Rookie-AdoptAI"
WORKSPACE_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

REPOS=(
  "AdoptAI-BE:BE"
  "AdoptAI-FE:FE"
  "AdoptAI-STT:STT"
  "AdoptAI-VISION:VISION"
)

for entry in "${REPOS[@]}"; do
  repo="${entry%%:*}"
  dir="${entry##*:}"
  target="$WORKSPACE_ROOT/$dir"

  if [ -d "$target/.git" ]; then
    echo "skip: $dir (already cloned)"
    continue
  fi

  echo "clone: $repo -> $dir"
  git clone "https://github.com/$ORG/$repo" "$target"
done
