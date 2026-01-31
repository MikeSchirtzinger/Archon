"""Supabase implementation of DocumentRepository."""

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


class SupabaseDocumentRepository:
    """Supabase-backed document repository wrapping archon_crawled_pages table operations."""

    def __init__(self):
        self._client = None

    @property
    def client(self):
        if self._client is None:
            self._client = get_supabase_client()
        return self._client

    async def store_documents(
        self,
        documents: list[dict[str, Any]],
    ) -> dict[str, int]:
        """
        Store document chunks with embeddings.

        Each document dict should contain at minimum: url, chunk_number, content, source_id.
        If 'embedding' key is present, it will be mapped to the correct dimension-specific column.
        If a dimension-specific column (e.g. 'embedding_1536') is already set, it is used as-is.
        """
        if not documents:
            return {"chunks_stored": 0}

        # Map generic 'embedding' field to dimension-specific column for each document
        prepared = []
        for doc in documents:
            record = dict(doc)
            embedding = record.pop("embedding", None)
            if embedding is not None:
                col = _get_embedding_column(embedding)
                record[col] = embedding
            prepared.append(record)

        self.client.table("archon_crawled_pages").insert(prepared).execute()
        return {"chunks_stored": len(prepared)}

    async def delete_documents_by_urls(self, urls: list[str]) -> int:
        """Delete all document chunks for the given URLs."""
        if not urls:
            return 0

        response = (
            self.client.table("archon_crawled_pages")
            .delete()
            .in_("url", urls)
            .execute()
        )
        deleted = len(response.data) if response.data else 0
        return deleted

    async def get_documents_by_source(
        self, source_id: str, limit: int | None = None
    ) -> list[dict[str, Any]]:
        """Get document chunks by source_id."""
        query = (
            self.client.from_("archon_crawled_pages")
            .select("*")
            .eq("source_id", source_id)
        )
        if limit is not None:
            query = query.limit(limit)

        response = query.execute()
        return response.data if response.data else []

    async def count_documents_by_source(self, source_id: str) -> int:
        """Count document chunks for a source."""
        result = (
            self.client.table("archon_crawled_pages")
            .select("*", count="exact")
            .eq("source_id", source_id)
            .execute()
        )
        return result.count if result.count else 0

    async def get_first_url_for_source(self, source_id: str) -> str | None:
        """Get the first URL associated with a source."""
        response = (
            self.client.from_("archon_crawled_pages")
            .select("url")
            .eq("source_id", source_id)
            .limit(1)
            .execute()
        )
        if response.data:
            url: str | None = response.data[0].get("url")
            return url
        return None
