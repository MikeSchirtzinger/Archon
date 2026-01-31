"""
API routes for database migration tracking and management.
"""

from datetime import datetime

import logfire
from fastapi import APIRouter, Header, HTTPException, Response
from pydantic import BaseModel

from ..config.version import ARCHON_VERSION
from ..services.migration.postgres_to_surreal import run_migration
from ..services.migration.surreal_setup import main as setup_surreal_schema
from ..services.migration_service import migration_service
from ..services.repositories.surrealdb.client import get_surreal_client
from ..utils.etag_utils import check_etag, generate_etag


# Response models
class MigrationRecord(BaseModel):
    """Represents an applied migration."""

    version: str
    migration_name: str
    applied_at: datetime
    checksum: str | None = None


class PendingMigration(BaseModel):
    """Represents a pending migration."""

    version: str
    name: str
    sql_content: str
    file_path: str
    checksum: str | None = None


class MigrationStatusResponse(BaseModel):
    """Complete migration status response."""

    pending_migrations: list[PendingMigration]
    applied_migrations: list[MigrationRecord]
    has_pending: bool
    bootstrap_required: bool
    current_version: str
    pending_count: int
    applied_count: int


class MigrationHistoryResponse(BaseModel):
    """Migration history response."""

    migrations: list[MigrationRecord]
    total_count: int
    current_version: str


class SurrealMigrationStatusResponse(BaseModel):
    """SurrealDB migration status response."""

    schema_exists: bool
    table_counts: dict[str, int]
    surrealdb_healthy: bool
    ready_for_migration: bool
    error: str | None = None


# Create router
router = APIRouter(prefix="/api/migrations", tags=["migrations"])


@router.get("/status", response_model=MigrationStatusResponse)
async def get_migration_status(
    response: Response, if_none_match: str | None = Header(None)
):
    """
    Get current migration status including pending and applied migrations.

    Returns comprehensive migration status with:
    - List of pending migrations with SQL content
    - List of applied migrations
    - Bootstrap flag if migrations table doesn't exist
    - Current version information
    """
    try:
        # Get migration status from service
        status = await migration_service.get_migration_status()

        # Generate ETag for response
        etag = generate_etag(status)

        # Check if client has current data
        if check_etag(if_none_match, etag):
            # Client has current data, return 304
            response.status_code = 304
            response.headers["ETag"] = f'"{etag}"'
            response.headers["Cache-Control"] = "no-cache, must-revalidate"
            return Response(status_code=304)
        else:
            # Client needs new data
            response.headers["ETag"] = f'"{etag}"'
            response.headers["Cache-Control"] = "no-cache, must-revalidate"
            return MigrationStatusResponse(**status)

    except Exception as e:
        logfire.error(f"Error getting migration status: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to get migration status: {str(e)}") from e


@router.get("/history", response_model=MigrationHistoryResponse)
async def get_migration_history(response: Response, if_none_match: str | None = Header(None)):
    """
    Get history of applied migrations.

    Returns list of all applied migrations sorted by date.
    """
    try:
        # Get applied migrations from service
        applied = await migration_service.get_applied_migrations()

        # Format response
        history = {
            "migrations": [
                MigrationRecord(
                    version=m.version,
                    migration_name=m.migration_name,
                    applied_at=m.applied_at,
                    checksum=m.checksum,
                )
                for m in applied
            ],
            "total_count": len(applied),
            "current_version": ARCHON_VERSION,
        }

        # Generate ETag for response
        etag = generate_etag(history)

        # Check if client has current data
        if check_etag(if_none_match, etag):
            # Client has current data, return 304
            response.status_code = 304
            response.headers["ETag"] = f'"{etag}"'
            response.headers["Cache-Control"] = "no-cache, must-revalidate"
            return Response(status_code=304)
        else:
            # Client needs new data
            response.headers["ETag"] = f'"{etag}"'
            response.headers["Cache-Control"] = "no-cache, must-revalidate"
            return MigrationHistoryResponse(**history)

    except Exception as e:
        logfire.error(f"Error getting migration history: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to get migration history: {str(e)}") from e


@router.get("/pending", response_model=list[PendingMigration])
async def get_pending_migrations():
    """
    Get list of pending migrations only.

    Returns simplified list of migrations that need to be applied.
    """
    try:
        # Get pending migrations from service
        pending = await migration_service.get_pending_migrations()

        # Format response
        return [
            PendingMigration(
                version=m.version,
                name=m.name,
                sql_content=m.sql_content,
                file_path=m.file_path,
                checksum=m.checksum,
            )
            for m in pending
        ]

    except Exception as e:
        logfire.error(f"Error getting pending migrations: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to get pending migrations: {str(e)}") from e


@router.post("/surreal/setup-schema")
async def setup_surreal_schema_endpoint():
    """
    Set up SurrealDB schema (creates tables and indices).

    This is idempotent - can be run multiple times safely.
    """
    try:
        logfire.info("Starting SurrealDB schema setup via API...")
        await setup_surreal_schema()
        return {"status": "success", "message": "SurrealDB schema setup complete"}

    except Exception as e:
        logfire.error(f"Error setting up SurrealDB schema: {e}", exc_info=True)
        raise HTTPException(
            status_code=500, detail=f"Failed to set up SurrealDB schema: {str(e)}"
        ) from e


@router.post("/surreal/migrate-data")
async def migrate_supabase_to_surreal_endpoint():
    """
    Migrate all data from Supabase to SurrealDB.

    This migrates:
    - Sources
    - Documents with consolidated embeddings
    - Code examples with consolidated embeddings
    - Projects and tasks
    - Settings

    This is idempotent - duplicate records will be skipped.
    """
    try:
        logfire.info("Starting Supabase -> SurrealDB data migration via API...")
        await run_migration()
        return {"status": "success", "message": "Data migration complete"}

    except Exception as e:
        logfire.error(f"Error migrating data to SurrealDB: {e}", exc_info=True)
        raise HTTPException(
            status_code=500, detail=f"Failed to migrate data to SurrealDB: {str(e)}"
        ) from e


@router.get("/surreal/status", response_model=SurrealMigrationStatusResponse)
async def get_surreal_migration_status():
    """
    Get current SurrealDB migration status and record counts.

    Returns:
    - Whether schema exists
    - Record counts for each table
    - Health status
    - Whether ready for data migration
    """
    try:
        client = await get_surreal_client()

        # Check database info
        db_info = await client.query("INFO FOR DB")
        schema_exists = bool(db_info)

        # Get table counts
        tables = ["source", "document", "code_example", "project", "task", "setting"]
        table_counts = {}

        for table in tables:
            try:
                result = await client.query(f"SELECT count() FROM {table} GROUP ALL")
                count = result[0].get("count", 0) if result else 0
                table_counts[table] = count
            except Exception:
                table_counts[table] = 0

        return SurrealMigrationStatusResponse(
            schema_exists=schema_exists,
            table_counts=table_counts,
            surrealdb_healthy=True,
            ready_for_migration=schema_exists,
        )

    except Exception as e:
        logfire.error(f"Error getting SurrealDB migration status: {e}", exc_info=True)
        return SurrealMigrationStatusResponse(
            schema_exists=False,
            table_counts={},
            surrealdb_healthy=False,
            ready_for_migration=False,
            error=str(e),
        )
