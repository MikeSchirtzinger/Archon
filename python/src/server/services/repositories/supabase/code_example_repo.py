"""Supabase implementation of CodeExampleRepository."""

from typing import Any

from ....config.logfire_config import get_logger
from ...client_manager import get_supabase_client

logger = get_logger(__name__)

# Mapping from embedding dimension to Supabase column name
EMBEDDING_COLUMN_MAP = {
    768: "embedding_768",
    1024: "embedding_1024",
    1536: "embedding_1536",
    3072: "embedding_3072",
}


def _get_embedding_column(embedding: list[float]) -> str:
    """Map embedding dimension to Supabase column name."""
    dim = len(embedding)
    if dim not in EMBEDDING_COLUMN_MAP:
        logger.warning(f"Unsupported embedding dimension {dim}, using embedding_1536")
        return "embedding_1536"
    return EMBEDDING_COLUMN_MAP[dim]


class SupabaseCodeExampleRepository:
    """Supabase-backed code example repository wrapping archon_code_examples table operations."""

    def __init__(self):
        self._client = None

    @property
    def client(self):
        if self._client is None:
            self._client = get_supabase_client()
        return self._client

    async def store_code_examples(
        self,
        code_examples: list[dict[str, Any]],
    ) -> dict[str, int]:
        """
        Store code examples with embeddings.

        Each example dict should contain: url, chunk_number, content, summary, source_id.
        If 'embedding' key is present, it will be mapped to the correct dimension-specific column.
        If a dimension-specific column is already set, it is used as-is.
        """
        if not code_examples:
            return {"examples_stored": 0}

        # Map generic 'embedding' field to dimension-specific column
        prepared = []
        for example in code_examples:
            record = dict(example)
            embedding = record.pop("embedding", None)
            if embedding is not None:
                col = _get_embedding_column(embedding)
                record[col] = embedding
            prepared.append(record)

        self.client.table("archon_code_examples").insert(prepared).execute()
        return {"examples_stored": len(prepared)}

    async def delete_code_examples_by_urls(self, urls: list[str]) -> int:
        """Delete code examples by URLs."""
        if not urls:
            return 0

        total_deleted = 0
        for url in urls:
            response = (
                self.client.table("archon_code_examples")
                .delete()
                .eq("url", url)
                .execute()
            )
            total_deleted += len(response.data) if response.data else 0
        return total_deleted

    async def get_code_examples_by_source(self, source_id: str) -> list[dict[str, Any]]:
        """Get code examples by source_id."""
        response = (
            self.client.from_("archon_code_examples")
            .select("id, content, summary, metadata")
            .eq("source_id", source_id)
            .execute()
        )
        return response.data if response.data else []

    async def count_code_examples_by_source(self, source_id: str) -> int:
        """Count code examples for a source."""
        result = (
            self.client.from_("archon_code_examples")
            .select("id", count="exact", head=True)
            .eq("source_id", source_id)
            .execute()
        )
        return result.count if hasattr(result, "count") and result.count else 0
