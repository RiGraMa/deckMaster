#!/bin/sh
set -e

mkdir -p "$(dirname "$COLLECTION_DB")" "$COMMANDERS_DIR"

needs_migration=0

if [ ! -f "$COLLECTION_CSV" ]; then
  echo "Note: $COLLECTION_CSV not found — place your ManaBox export there to enable collection tracking."
elif [ ! -f "$COLLECTION_DB" ] || [ ! -s "$COLLECTION_DB" ]; then
  # Missing or empty DB file
  needs_migration=1
else
  # DB exists but may be invalid (no cards table)
  if ! python -c "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); ok=c.execute(\"SELECT 1 FROM sqlite_master WHERE type='table' AND name='cards'\").fetchone(); c.close(); raise SystemExit(0 if ok else 1)" "$COLLECTION_DB"; then
    needs_migration=1
  fi
fi

if [ "$needs_migration" -eq 1 ]; then
  echo "Migrating $COLLECTION_CSV -> $COLLECTION_DB"
  python migrate_csv_to_db.py --yes
fi

exec "$@"
