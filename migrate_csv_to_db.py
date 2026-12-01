"""
Backwards-compatible entrypoint.

Actual script lives in `collection_tools/migrate_csv_to_db.py`.
"""

import argparse

from collection_tools.migrate_csv_to_db import main


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Migrate ManaBox CSV export to SQLite")
    parser.add_argument("-y", "--yes", action="store_true", help="Skip confirmation prompt")
    args = parser.parse_args()
    main(skip_confirm=args.yes)
