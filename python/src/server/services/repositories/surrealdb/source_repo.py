"""SurrealDB implementation of SourceRepository."""

from typing import Any

from ....config.logfire_config import get_logger
from .client import get_surreal_client

logger = get_logger(__name__)


def _strip_table_prefix(record_id: str) -> str:
    """Strip 'table:' prefix from SurrealDB record IDs."""
    if ":" in record_id:
        return record_id.split(":", 1)[1]
    return record_id


class SurrealSourceRepository:
    """SurrealDB-backed source repository."""

    async def create_source(self, source_data: dict[str, Any]) -> dict[str, Any]:
        """Create or upsert a source record using ON DUPLICATE KEY UPDATE."""
        client = await get_surreal_client()

        # Build the upsert query
        source_id = source_data.get("source_id")
        if not source_id:
            raise ValueError("source_id is required")

        result = await client.query(
            """
            INSERT INTO source {
                source_id: $source_id,
                title: $title,
                summary: $summary,
                source_url: $source_url,
                source_display_name: $source_display_name,
                total_word_count: $total_word_count,
                metadata: $metadata,
                created_at: time::now(),
                updated_at: time::now()
            }
            ON DUPLICATE KEY UPDATE
                title = $title,
                summary = $summary,
                source_url = $source_url,
                source_display_name = $source_display_name,
                total_word_count = $total_word_count,
                metadata = $metadata,
                updated_at = time::now()
            """,
            {
                "source_id": source_data.get("source_id"),
                "title": source_data.get("title"),
                "summary": source_data.get("summary"),
                "source_url": source_data.get("source_url"),
                "source_display_name": source_data.get("source_display_name"),
                "total_word_count": source_data.get("total_word_count", 0),
                "metadata": source_data.get("metadata", {}),
            },
        )

        if result and len(result) > 0 and result[0].get("result"):
            record = result[0]["result"][0]
            if "id" in record:
                record["id"] = _strip_table_prefix(str(record["id"]))
            return record

        raise ValueError("Failed to create source - database returned no data")

    async def get_source(self, source_id: str) -> dict[str, Any] | None:
        """Get a source by source_id."""
        client = await get_surreal_client()
        result = await client.query("SELECT * FROM source WHERE source_id = $source_id", {"source_id": source_id})

        if result and len(result) > 0 and result[0].get("result"):
            records = result[0]["result"]
            if records:
                record = records[0]
                if "id" in record:
                    record["id"] = _strip_table_prefix(str(record["id"]))
                return record
        return None

    async def list_sources(
        self,
        page: int = 1,
        per_page: int = 20,
        knowledge_type: str | None = None,
        search: str | None = None,
    ) -> dict[str, Any]:
        """List sources with pagination and filtering."""
        client = await get_surreal_client()

        # Build WHERE clause
        where_clauses = []
        params: dict[str, Any] = {}

        if knowledge_type:
            where_clauses.append("metadata.knowledge_type = $knowledge_type")
            params["knowledge_type"] = knowledge_type

        if search:
            search_lower = search.lower()
            where_clauses.append(
                "(string::lowercase(title) CONTAINS $search OR "
                "string::lowercase(summary) CONTAINS $search OR "
                "string::lowercase(source_id) CONTAINS $search)"
            )
            params["search"] = search_lower

        where_clause = " AND ".join(where_clauses) if where_clauses else "true"

        # Get total count
        count_result = await client.query(f"SELECT count() FROM source WHERE {where_clause} GROUP ALL", params)
        total = 0
        if count_result and len(count_result) > 0 and count_result[0].get("result"):
            count_data = count_result[0]["result"]
            if count_data and "count" in count_data[0]:
                total = count_data[0]["count"]

        # Get paginated data
        start_idx = (page - 1) * per_page
        params["limit"] = per_page
        params["start"] = start_idx

        data_result = await client.query(
            f"SELECT * FROM source WHERE {where_clause} ORDER BY source_id LIMIT $limit START $start", params
        )

        items = []
        if data_result and len(data_result) > 0 and data_result[0].get("result"):
            items = data_result[0]["result"]
            for item in items:
                if "id" in item:
                    item["id"] = _strip_table_prefix(str(item["id"]))

        return {
            "items": items,
            "total": total,
            "page": page,
            "per_page": per_page,
            "pages": (total + per_page - 1) // per_page if total > 0 else 0,
        }

    async def update_source(self, source_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        """Update a source record."""
        client = await get_surreal_client()

        # Build SET clause
        set_parts = []
        params = {"source_id": source_id}

        for key, value in updates.items():
            param_name = f"update_{key}"
            set_parts.append(f"{key} = ${param_name}")
            params[param_name] = value

        set_parts.append("updated_at = time::now()")
        set_clause = ", ".join(set_parts)

        result = await client.query(
            f"UPDATE source SET {set_clause} WHERE source_id = $source_id RETURN AFTER", params
        )

        if result and len(result) > 0 and result[0].get("result"):
            records = result[0]["result"]
            if records:
                record = records[0]
                if "id" in record:
                    record["id"] = _strip_table_prefix(str(record["id"]))
                return record

        raise ValueError(f"Source {source_id} not found or update failed")

    async def delete_source(self, source_id: str) -> bool:
        """Delete a source."""
        client = await get_surreal_client()

        # Delete related documents and code examples first
        await client.query("DELETE FROM document WHERE source_id = $source_id", {"source_id": source_id})
        await client.query("DELETE FROM code_example WHERE source_id = $source_id", {"source_id": source_id})

        # Delete the source
        result = await client.query("DELETE FROM source WHERE source_id = $source_id", {"source_id": source_id})

        if result and len(result) > 0 and result[0].get("result"):
            deleted = result[0]["result"]
            if deleted:
                logger.info(f"Deleted source {source_id} and all related data")
                return True

        logger.warning(f"No source found with ID {source_id}")
        return False

    async def get_all_sources(self) -> list[dict[str, Any]]:
        """Get all sources ordered by source_id."""
        client = await get_surreal_client()
        result = await client.query("SELECT * FROM source ORDER BY source_id")

        sources = []
        if result and len(result) > 0 and result[0].get("result"):
            sources = result[0]["result"]
            for source in sources:
                if "id" in source:
                    source["id"] = _strip_table_prefix(str(source["id"]))

        return sources
