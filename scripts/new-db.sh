#!/usr/bin/env bash
# Create a fresh store database on the Indian chart of accounts and install everything.
#   scripts/new-db.sh <database> [admin-password]
set -euo pipefail
DB="${1:?usage: scripts/new-db.sh <database> [admin-password]}"
PASS="${2:-admin}"
cd "$(dirname "$0")/.."
docker compose up -d db
docker compose run --rm odoo odoo db -c /etc/odoo/odoo.conf init "$DB" \
    --country IN --language en_IN --username admin --password "$PASS"
docker compose run --rm odoo odoo -c /etc/odoo/odoo.conf -d "$DB" -i tally_store --stop-after-init
echo "Database $DB is ready. Start Odoo with: docker compose up -d   then open http://localhost:8069"
