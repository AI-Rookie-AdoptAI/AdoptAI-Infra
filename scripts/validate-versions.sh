#!/usr/bin/env bash
set -euo pipefail

versions_file="${1:-deploy/versions.env}"
if [[ ! -f "$versions_file" ]]; then
  echo "versions file not found: $versions_file" >&2
  exit 1
fi

set -a
# shellcheck disable=SC1090
source "$versions_file"
set +a

missing=()
invalid=()
for name in FE_TAG BE_TAG STT_TAG VISION_TAG; do
  value="${!name:-}"
  if [[ -z "$value" ]]; then
    missing+=("$name")
  elif [[ ! "$value" =~ ^[0-9a-f]{40}$ ]]; then
    invalid+=("$name")
  fi
done

if (( ${#missing[@]} > 0 )); then
  echo "missing image tags in $versions_file: ${missing[*]}" >&2
  exit 1
fi

if (( ${#invalid[@]} > 0 )); then
  echo "invalid image tags in $versions_file (expected full git shas): ${invalid[*]}" >&2
  exit 1
fi
