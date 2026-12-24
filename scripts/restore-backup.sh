#!/usr/bin/env bash
# Restore a backup .zip (downloaded from R2) into a new database.
#   scripts/restore-backup.sh <new-database> <path/to/YYYYMMDD.zip>
# The restored copy has its backup schedule switched off, so it never uploads over the live backups.
set -euo pipefail
DB="${1:?usage: scripts/restore-backup.sh <new-database> <backup.zip>}"
ZIP="${2:?usage: scripts/restore-backup.sh <new-database> <backup.zip>}"
cd "$(dirname "$0")/.."
DIR="$(cd "$(dirname "$ZIP")" && pwd)"
FILE="$(basename "$ZIP")"
docker compose up -d db >/dev/null
docker compose run --rm -T -v "$DIR":/restore:ro odoo odoo db -c /etc/odoo/odoo.conf load "$DB" "/restore/$FILE"
docker compose exec -T db psql -U odoo "$DB" -c \
  "UPDATE ir_cron SET active = false WHERE id IN (SELECT res_id FROM ir_model_data WHERE module = 'tally_backup' AND name = 'ir_cron_tally_backup');"
echo "Restored into $DB. Its daily backup is switched off; switch it on only if this copy becomes the live database."
