#!/usr/bin/env bash
# Build the stage images of a blueprint from this checkout and print their ids.
# Usage: docker/build.sh [blueprint-name]   (default: longitudinal-python)
# A blueprint lists its images as blueprints/<name>/images/<image>/{Dockerfile,tag}.
# The build context is a temporary folder holding the blueprint's programs/ and requirements-*.txt.
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
blueprint="${1:-longitudinal-python}"
dir="$here/blueprints/$blueprint"
[ -d "$dir/images" ] || { echo "no images/ folder in blueprints/$blueprint" >&2; exit 2; }
ctx="$(mktemp -d)"
trap 'rm -rf "$ctx"' EXIT
cp -r "$dir/programs" "$ctx/programs"
cp "$dir"/requirements-*.txt "$ctx/" 2>/dev/null || true
for image in "$dir"/images/*/; do
  tag="$(tr -d '[:space:]' < "$image/tag")"
  docker build -q -f "$image/Dockerfile" -t "$tag" "$ctx" >/dev/null
  printf '%s %s\n' "$tag" "$(docker image inspect --format '{{.Id}}' "$tag")"
done
