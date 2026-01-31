"""
Data migration tool: Supabase (PostgreSQL) -> SurrealDB.

Migrates all Archon data from Supabase to SurrealDB while preserving:
- All source metadata
- Document chunks with embeddings
- Code examples with embeddings
- Projects and tasks
- Settings/credentials

Usage:
    # Ensure both SUPABASE_* and SURREALDB_* env vars are set
    python -m src.server.services.migration.postgres_to_surreal
"""

import asyncio
import sys
from typing import Any

from ...config.logfire_config import get_logger
from ..client_manager import get_supabase_client
from ..repositories.surrealdb.client import close_surreal_client, get_surreal_client

logger = get_logger(__name__)


async def migrate_table(
    supabase_client,
    surreal_client,
    supabase_table: str,
    surreal_table: str,
    transform_fn=None,
    batch_size: int = 100,
) -> dict[str, Any]:
    """
    Migrate a single table from Supabase to SurrealDB.

    Returns dict with succeeded and failed records.
    """
    results = {"succeeded": [], "failed": []}
    total_migrated = 0
    offset = 0

    logger.info(f"Starting migration: {supabase_table} -> {surreal_table}")

    while True:
        try:
            response = (
                supabase_client.table(supabase_table)
                .select("*")
                .range(offset, offset + batch_size - 1)
                .execute()
            )

            if not response.data:
                break

            records = response.data

            for record in records:
                try:
                    # Apply transformation if provided
                    if transform_fn:
                        record = transform_fn(record)

                    # Remove PostgreSQL id - SurrealDB generates its own
                    record.pop("id", None)

                    # Create record in SurrealDB
                    result = await surreal_client.create(surreal_table, record)
                    results["succeeded"].append(result)
                    total_migrated += 1

                except Exception as e:
                    error_detail = {
                        "record": record.get("id", "unknown"),
                        "error": str(e),
                        "table": supabase_table,
                    }
                    results["failed"].append(error_detail)
                    logger.error(
                        f"Failed to migrate record from {supabase_table}: {e}",
                        exc_info=True,
                    )

            offset += batch_size
            logger.info(f"Migrated {total_migrated} records from {supabase_table}")

            if len(records) < batch_size:
                break

        except Exception as e:
            logger.error(
                f"Failed to fetch batch from {supabase_table} at offset {offset}: {e}",
                exc_info=True,
            )
            break

    logger.info(
        f"Completed {supabase_table}: {len(results['succeeded'])} succeeded, {len(results['failed'])} failed"
    )
    return results


def transform_document(record: dict[str, Any]) -> dict[str, Any]:
    """
    Transform a document record for SurrealDB.

    Consolidates 4 dimension-specific embedding columns into:
    - Single 'embedding' field
    - 'embedding_dimension' metadata field
    """
    embedding = None
    embedding_dim = None

    # Check each dimension column in priority order (largest to smallest)
    for dim in [3072, 1536, 1024, 768]:
        col = f"embedding_{dim}"
        if record.get(col):
            embedding = record.pop(col)
            embedding_dim = dim
            break

    # Remove all dimension-specific columns
    for dim in [768, 1024, 1536, 3072]:
        record.pop(f"embedding_{dim}", None)

    # Add consolidated embedding if found
    if embedding:
        record["embedding"] = embedding
        record["embedding_dimension"] = embedding_dim

    return record


def transform_code_example(record: dict[str, Any]) -> dict[str, Any]:
    """Transform a code example record for SurrealDB."""
    return transform_document(record)


def transform_source(record: dict[str, Any]) -> dict[str, Any]:
    """Transform a source record for SurrealDB."""
    # Ensure source_id is set (use existing id if source_id not present)
    if "source_id" not in record and "id" in record:
        record["source_id"] = record["id"]
    return record


async def run_migration():
    """Run the full migration from Supabase to SurrealDB."""
    logger.info("Starting Supabase -> SurrealDB migration...")

    try:
        supabase = get_supabase_client()
        surreal = await get_surreal_client()

        # Migration order matters: sources first, then dependent tables
        migrations = [
            ("archon_sources", "source", transform_source),
            ("archon_crawled_pages", "document", transform_document),
            ("archon_code_examples", "code_example", transform_code_example),
            ("archon_projects", "project", None),
            ("archon_tasks", "task", None),
            ("archon_settings", "setting", None),
        ]

        total_succeeded = 0
        total_failed = 0
        migration_summary = []

        for supabase_table, surreal_table, transform_fn in migrations:
            logger.info(f"Migrating {supabase_table} -> {surreal_table}...")

            results = await migrate_table(
                supabase, surreal, supabase_table, surreal_table, transform_fn
            )

            total_succeeded += len(results["succeeded"])
            total_failed += len(results["failed"])

            migration_summary.append(
                {
                    "table": supabase_table,
                    "succeeded": len(results["succeeded"]),
                    "failed": len(results["failed"]),
                }
            )

            # Log failures if any
            if results["failed"]:
                logger.warning(
                    f"{supabase_table} had {len(results['failed'])} failures"
                )
                for failure in results["failed"][:5]:  # Log first 5 failures
                    logger.warning(f"  - {failure}")

        # Summary
        logger.info("=" * 60)
        logger.info("MIGRATION SUMMARY")
        logger.info("=" * 60)
        for summary in migration_summary:
            logger.info(
                f"{summary['table']}: {summary['succeeded']} succeeded, {summary['failed']} failed"
            )
        logger.info("=" * 60)
        logger.info(
            f"TOTAL: {total_succeeded} records migrated, {total_failed} failures"
        )

        await close_surreal_client()

        if total_failed > 0:
            logger.warning(
                f"Migration completed with {total_failed} failures. Review logs for details."
            )
            sys.exit(1)
        else:
            logger.info("Migration completed successfully!")

    except Exception as e:
        logger.error(f"Migration failed: {e}", exc_info=True)
        await close_surreal_client()
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(run_migration())
