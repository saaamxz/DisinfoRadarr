import argparse
import json
import sqlite3
from pathlib import Path


def main():
    from .environment import load_environment

    try:
        load_environment()
    except (OSError, UnicodeError, ValueError) as exc:
        raise SystemExit(f"Could not load .env: {exc}") from exc
    parser = argparse.ArgumentParser(description="DisinfoRadar local research server")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument(
        "--db", type=Path, help="SQLite database path (overrides DISINFORADAR_DB)"
    )
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--check",
        action="store_true",
        help="Verify dashboard assets and SQLite readiness without starting a server",
    )
    modes.add_argument(
        "--backup",
        type=Path,
        metavar="NEW_FILE",
        help="Save a consistent workspace database backup without starting a server",
    )
    modes.add_argument(
        "--restore",
        type=Path,
        metavar="BACKUP",
        help="Restore a workspace backup into a new --db path; existing files are never overwritten",
    )
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Port must be between 1 and 65535")
    if args.backup or args.restore:
        from .backup import create_backup, restore_backup
        from .runtime import default_database

        if args.restore and args.db is None:
            parser.error(
                "Restoring requires --db NEW_DATABASE; the destination must not already exist"
            )
        try:
            result = (
                restore_backup(args.restore, args.db)
                if args.restore
                else create_backup(args.db or default_database(), args.backup)
            )
            print(
                json.dumps(
                    {"status": "restored" if args.restore else "backed_up", **result},
                    indent=2,
                )
            )
        except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
            parser.exit(1, f"Workspace recovery failed: {exc}\n")
        return
    if args.check:
        from . import __version__
        from .runtime import asset_root, default_database
        from .storage import Store

        try:
            root = asset_root()
            store = Store(args.db or default_database())
            with store.connect() as db:
                result = db.execute("PRAGMA quick_check").fetchone()[0]
            if result != "ok":
                raise RuntimeError(f"SQLite integrity check returned: {result}")
            print(
                json.dumps(
                    {
                        "status": "ready",
                        "version": __version__,
                        "assets": str(root),
                        "database": str(store.path.resolve()),
                        "sqlite": result,
                    },
                    indent=2,
                )
            )
        except (OSError, RuntimeError, sqlite3.Error) as exc:
            parser.exit(1, f"Startup check failed: {exc}\n")
        return
    import uvicorn

    from .api import create_app

    uvicorn.run(create_app(args.db), host="127.0.0.1", port=args.port, workers=1)


if __name__ == "__main__":
    main()
