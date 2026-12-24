#!/usr/bin/env bash
# Run the add-ons' automated tests in a throw-away database.
#   scripts/test.sh            (all the add-ons)
set -euo pipefail
cd "$(dirname "$0")/.."
DB="tally_test_$(date +%s)"
docker compose up -d db
docker compose run --rm odoo odoo db -c /etc/odoo/odoo.conf init "$DB" --country IN
docker compose run --rm odoo odoo -c /etc/odoo/odoo.conf -d "$DB" -i tally_store \
    --test-tags /phone_trade,/tally_mode,/tally_store,/tally_backup,/stock_delta --stop-after-init --log-level=test
docker compose exec -T db dropdb -U odoo "$DB"
