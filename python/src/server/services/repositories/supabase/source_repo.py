"""Supabase implementation of SourceRepository."""

from typing import Any

from ....config.logfire_config import get_logger
from ...client_manager import get_supabase_client

logger = get_logger(__name__)


class SupabaseSourceRepository:
    """Supabase-backed source repository wrapping archon_sources table operations."""

    def __init__(self):
        self._client = None

    @property
    def client(self):
        if self._client is None:
            self._client = get_supabase_client()
        return self._client

    async def create_source(self, source_data: dict[str, Any]) -> dict[str, Any]:
        """Create or upsert a source record."""
        response = self.client.table("archon_sources").upsert(source_data).execute()
        if response.data:
            return dict(response.data[0])
        raise ValueError("Failed to create source - database returned no data")

    async def get_source(self, source_id: str) -> dict[str, Any] | None:
        """Get a source by source_id."""
        response = (
            self.client.from_("archon_sources")
            .select("*")
            .eq("source_id", source_id)
            .execute()
        )
        return response.data[0] if response.data else None

    async def list_sources(
        self,
        page: int = 1,
        per_page: int = 20,
        knowledge_type: str | None = None,
        search: str | None = None,
    ) -> dict[str, Any]:
        """List sources with pagination and filtering."""
        # Build the data query
        query = self.client.from_("archon_sources").select("*")

        if knowledge_type:
            query = query.contains("metadata", {"knowledge_type": knowledge_type})

        if search:
            search_pattern = f"%{search}%"
            query = query.or_(
                f"title.ilike.{search_pattern},summary.ilike.{search_pattern},source_id.ilike.{search_pattern}"
            )

        # Get total count with same filters
        count_query = self.client.from_("archon_sources").select("*", count="exact", head=True)
        if knowledge_type:
            count_query = count_query.contains("metadata", {"knowledge_type": knowledge_type})
        if search:
            search_pattern = f"%{search}%"
            count_query = count_query.or_(
                f"title.ilike.{search_pattern},summary.ilike.{search_pattern},source_id.ilike.{search_pattern}"
            )

        count_result = count_query.execute()
        total = count_result.count if hasattr(count_result, "count") and count_result.count else 0

        # Apply pagination
        start_idx = (page - 1) * per_page
        query = query.range(start_idx, start_idx + per_page - 1)

        result = query.execute()
        items = result.data if result.data else []

        return {
            "items": items,
            "total": total,
            "page": page,
            "per_page": per_page,
            "pages": (total + per_page - 1) // per_page if total > 0 else 0,
        }

    async def update_source(self, source_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        """Update a source record."""
        response = (
            self.client.table("archon_sources")
            .update(updates)
            .eq("source_id", source_id)
            .execute()
        )
        if response.data:
            return dict(response.data[0])
        raise ValueError(f"Source {source_id} not found or update failed")

    async def delete_source(self, source_id: str) -> bool:
        """Delete a source (CASCADE handles related records)."""
        response = (
            self.client.table("archon_sources")
            .delete()
            .eq("source_id", source_id)
            .execute()
        )
        deleted = len(response.data) if response.data else 0
        if deleted > 0:
            logger.info(f"Deleted source {source_id} and all related data via CASCADE")
            return True
        logger.warning(f"No source found with ID {source_id}")
        return False

    async def get_all_sources(self) -> list[dict[str, Any]]:
        """Get all sources ordered by source_id."""
        response = (
            self.client.from_("archon_sources")
            .select("*")
            .order("source_id")
            .execute()
        )
        return response.data if response.data else []
