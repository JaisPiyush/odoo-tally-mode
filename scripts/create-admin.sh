#!/usr/bin/env bash
# Create (or reset) the store's first administrator without any email.
#   scripts/create-admin.sh <database> <login> ["Full Name"]
# The password is asked for twice and is never shown or kept in shell history.
set -euo pipefail
DB="${1:?usage: scripts/create-admin.sh <database> <login> [\"Full Name\"]}"
LOGIN="${2:?usage: scripts/create-admin.sh <database> <login> [\"Full Name\"]}"
NAME="${3:-$LOGIN}"
cd "$(dirname "$0")/.."

read -rsp "Password for $LOGIN: " PASS1; echo
read -rsp "Repeat the password: " PASS2; echo
if [ "$PASS1" != "$PASS2" ]; then echo "The passwords don't match." >&2; exit 1; fi
if [ "${#PASS1}" -lt 8 ]; then echo "Use at least 8 characters." >&2; exit 1; fi

docker compose up -d db >/dev/null
TALLY_ADMIN_LOGIN="$LOGIN" TALLY_ADMIN_NAME="$NAME" TALLY_ADMIN_PASSWORD="$PASS1" \
docker compose run --rm -T \
    -e TALLY_ADMIN_LOGIN -e TALLY_ADMIN_NAME -e TALLY_ADMIN_PASSWORD \
    odoo odoo shell -c /etc/odoo/odoo.conf -d "$DB" --no-http --log-level=warn \
    < scripts/create_admin.py
