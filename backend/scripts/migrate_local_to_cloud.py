"""CLI utility for migrating local JSON data into authenticated Supabase cloud storage."""

import argparse
import json
from pathlib import Path
import sys

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.auth import bind_request_auth_context, reset_request_auth_context
from app.core.config import get_settings
from app.repositories.container import create_supabase_repositories
from app.services.migration_service import LocalToCloudMigrator


def main() -> int:
    parser = argparse.ArgumentParser(description="Migrate Voxa local JSON data to Supabase")
    parser.add_argument(
        "--local-path",
        default=str(BACKEND_ROOT / "data" / "dev_store.json"),
        help="Path to local JSON store",
    )
    parser.add_argument(
        "--source-user-id",
        default="local-user",
        help="Owner ID inside local JSON store",
    )
    parser.add_argument(
        "--target-user-id",
        required=True,
        help="Authenticated Supabase user UUID receiving migrated records",
    )
    parser.add_argument(
        "--access-token",
        required=True,
        help="Verified Supabase user JWT so PostgreSQL RLS validates ownership",
    )
    args = parser.parse_args()

    settings = get_settings()
    settings.storage_backend = "supabase"
    settings.supabase_auth_required = True
    target_repos = create_supabase_repositories(settings)

    tokens = bind_request_auth_context(args.target_user_id, args.access_token)
    try:
        migrator = LocalToCloudMigrator(
            local_store_path=Path(args.local_path),
            target_repos=target_repos,
        )
        summary = migrator.migrate_user(
            source_user_id=args.source_user_id,
            target_user_id=args.target_user_id,
        )
        print(json.dumps(summary, indent=2))
        return 0
    finally:
        reset_request_auth_context(tokens)


if __name__ == "__main__":
    raise SystemExit(main())
