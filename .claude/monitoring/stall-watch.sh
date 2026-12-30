#!/usr/bin/env bash
# Prints one line when a watched file has not changed for STALL seconds, and again only after it resumes and stalls.
# Usage: stall-watch.sh <watchlist>   (lines: "<label>|<assigned epoch>|<file or folder>[|more]"; a folder counts its newest file; edit the list while running; "#" comments)
STALL="${STALL:-300}"
declare -A flagged
while true; do
  now=$(date +%s)
  while IFS='|' read -r label assigned paths; do
    [[ -z "$label" || "$label" == \#* ]] && continue
    newest=$(IFS='|'; find $paths -type f -not -path '*/node_modules/*' -not -path '*/.next/*' -not -path '*/__pycache__/*' -printf '%T@\n' 2>/dev/null | sort -n | tail -1)
    [[ -z "$newest" ]] && continue
    newest=${newest%.*}
    # The clock starts no earlier than this task's own assignment time.
    (( newest < assigned )) && newest=$assigned
    age=$(( now - newest ))
    if (( age >= STALL )); then
      [[ -z "${flagged[$label]}" ]] && echo "STALL $label: no file progress for ${age}s"
      flagged[$label]=1
    else
      flagged[$label]=
    fi
  done < "$1"
  sleep 60
done
