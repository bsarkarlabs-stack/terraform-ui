#!/usr/bin/env bash
# Prints one line when a watched file has not changed for STALL seconds, and again only after it resumes and stalls.
# Usage: stall-watch.sh <watchlist>   (lines: "<label>|<path>"; edit the list while running; "#" comments)
STALL="${STALL:-300}"
declare -A flagged
while true; do
  now=$(date +%s)
  while IFS='|' read -r label path; do
    [[ -z "$label" || "$label" == \#* || ! -e "$path" ]] && continue
    age=$(( now - $(stat -L -c %Y "$path") ))
    if (( age >= STALL )); then
      [[ -z "${flagged[$label]}" ]] && echo "STALL $label: no progress for ${age}s ($path)"
      flagged[$label]=1
    else
      flagged[$label]=
    fi
  done < "$1"
  sleep 60
done
