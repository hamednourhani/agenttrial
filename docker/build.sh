#!/usr/bin/env bash
# Build every stage image from this checkout and print their ids.
# Usage: docker/build.sh [blueprint-name]   (default: longitudinal-python)
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
blueprint="${1:-longitudinal-python}"
ctx="$(mktemp -d)"
trap 'rm -rf "$ctx"' EXIT
(cd "$here" && uv build --wheel --out-dir "$ctx/dist" >/dev/null)
cp -r "$here/blueprints/$blueprint/programs" "$ctx/programs"
for image in agent checks; do
  docker build -q -f "$here/docker/$image/Dockerfile" -t "agenttrial-stage-$image:dev" "$ctx" >/dev/null
  printf '%s %s\n' "agenttrial-stage-$image:dev" "$(docker image inspect --format '{{.Id}}' "agenttrial-stage-$image:dev")"
done
