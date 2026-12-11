#!/bin/sh
# Fails if any file listed in scripts/obsolete-files.txt exists.
# Used by the CI pipelines; safe to run anywhere (it only reads).
set -eu

root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
manifest="$root/scripts/obsolete-files.txt"
found=0

while IFS= read -r line || [ -n "$line" ]; do
    # Drop a trailing carriage return (Windows checkouts), skip blanks and comments.
    path=$(printf '%s' "$line" | tr -d '\r')
    case "$path" in
        '' | '#'*) continue ;;
    esac
    if [ -e "$root/$path" ]; then
        echo "obsolete file present: $path"
        found=$((found + 1))
    fi
done < "$manifest"

if [ "$found" -gt 0 ]; then
    echo "$found obsolete file(s) found. Delete them (scripts/Remove-ObsoleteFiles.ps1)."
    exit 1
fi
echo "No obsolete files."
