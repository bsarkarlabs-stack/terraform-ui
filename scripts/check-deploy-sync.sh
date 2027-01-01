#!/usr/bin/env bash
# Post-deploy check: the api and the validator must see the same validation folder.
# Prints only the two host sources (no secrets). Exit 0 only when they match.
set -u
PROJECT="${1:-sbe-aarav-live}"
api_src=$(docker inspect "${PROJECT}-api-1" --format '{{range .Mounts}}{{if eq .Destination "/var/lib/sbe/work"}}{{.Source}}{{end}}{{end}}' 2>/dev/null)
val_src=$(docker inspect "${PROJECT}-validator-1" --format '{{range .Mounts}}{{if eq .Destination "/jobs"}}{{.Source}}{{end}}{{end}}' 2>/dev/null)
if [ -z "$api_src" ] || [ -z "$val_src" ]; then
  echo "deploy-sync: INCOMPLETE (api or validator container missing)"; exit 2
fi
api_jobs="${api_src}/_validation"
if [ "${api_jobs//\\//}" = "${val_src//\\//}" ]; then
  echo "deploy-sync: OK (both use $api_jobs)"; exit 0
fi
echo "deploy-sync: FAIL"; echo "  api jobs:       $api_jobs"; echo "  validator jobs: $val_src"; exit 1
