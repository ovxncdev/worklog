#!/bin/sh
# Creates .env and .env.test with freshly generated random secrets.
#
# For CI runners and Linux/macOS. On Windows use scripts\New-EnvFiles.ps1,
# which does the same and can also add secrets missing from existing files.
#
# Never overwrites: a file that already exists is left exactly as it is.
# The secrets exist only on the machine that runs this; nothing is printed.
set -eu

root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
umask 077

secret() {
    # 32 random bytes as 64 hex characters, like New-EnvFiles.ps1.
    od -An -N32 -tx1 /dev/urandom | tr -d ' \n'
}

write_env() {
    target="$root/$1"
    database="$2"
    if [ -e "$target" ]; then
        echo "$1 kept (already exists)."
        return
    fi
    while IFS= read -r line || [ -n "$line" ]; do
        line=$(printf '%s' "$line" | tr -d '\r')
        case "$line" in
            POSTGRES_PASSWORD=* | REDIS_PASSWORD=* | JWT_SECRET=*)
                printf '%s=%s\n' "${line%%=*}" "$(secret)" ;;
            POSTGRES_DB=*)
                printf 'POSTGRES_DB=%s\n' "$database" ;;
            *)
                printf '%s\n' "$line" ;;
        esac
    done < "$root/.env.example" > "$target"
    echo "$1 created with new random secrets."
}

write_env .env worklog
write_env .env.test worklog_test
