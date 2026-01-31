"""Supabase implementation of VectorSearchRepository."""

from typing import Any

from ....config.logfire_config import get_logger
from ...client_manager import get_supabase_client

logger = get_logger(__name__)

# Fixed similarity threshold for vector results
SIMILARITY_THRESHOLD = 0.05


class SupabaseVectorSearchRepository:
    """Supabase-backed vector search repository wrapping RPC function calls."""

    def __init__(self):
        self._client = None

    @property
    def client(self):
        if self._client is None:
            self._client = get_supabase_client()
        return self._client

    async def search_documents(
        self,
        query_embedding: list[float],
        match_count: int = 10,
        filter_metadata: dict[str, Any] | None = None,
        source_filter: str | None = None,
    ) -> list[dict[str, Any]]:
        """Vector similarity search on documents via match_archon_crawled_pages RPC."""
        rpc_params: dict[str, Any] = {
            "query_embedding": query_embedding,
            "match_count": match_count,
        }

        if filter_metadata and "source" in filter_metadata:
            rpc_params["source_filter"] = filter_metadata["source"]
            rpc_params["filter"] = {k: v for k, v in filter_metadata.items() if k != "source"}
        elif filter_metadata:
            rpc_params["filter"] = filter_metadata
        else:
            rpc_params["filter"] = {}

        if source_filter:
            rpc_params["source_filter"] = source_filter

        response = self.client.rpc("match_archon_crawled_pages", rpc_params).execute()

        results = []
        if response.data:
            for row in response.data:
                similarity = float(row.get("similarity", 0.0))
                if similarity >= SIMILARITY_THRESHOLD:
                    results.append(row)

        return results

    async def search_documents_hybrid(
        self,
        query: str,
        query_embedding: list[float],
        match_count: int = 10,
        filter_metadata: dict[str, Any] | None = None,
        source_filter: str | None = None,
    ) -> list[dict[str, Any]]:
        """Hybrid search combining vector + full-text on documents."""
        filter_json = dict(filter_metadata) if filter_metadata else {}

        # Extract source filter from metadata if not provided directly
        effective_source_filter = source_filter
        if not effective_source_filter and "source" in filter_json:
            effective_source_filter = filter_json.pop("source")

        response = self.client.rpc(
            "hybrid_search_archon_crawled_pages",
            {
                "query_embedding": query_embedding,
                "query_text": query,
                "match_count": match_count,
                "filter": filter_json,
                "source_filter": effective_source_filter,
            },
        ).execute()

        if not response.data:
            return []

        results = []
        for row in response.data:
            results.append({
                "id": row["id"],
                "url": row["url"],
                "chunk_number": row["chunk_number"],
                "content": row["content"],
                "metadata": row["metadata"],
                "source_id": row["source_id"],
                "similarity": row["similarity"],
                "match_type": row["match_type"],
            })

        return results

    async def search_code_examples(
        self,
        query_embedding: list[float],
        match_count: int = 10,
        filter_metadata: dict[str, Any] | None = None,
        source_filter: str | None = None,
    ) -> list[dict[str, Any]]:
        """Vector similarity search on code examples via match_archon_code_examples RPC."""
        rpc_params: dict[str, Any] = {
            "query_embedding": query_embedding,
            "match_count": match_count,
        }

        if filter_metadata and "source" in filter_metadata:
            rpc_params["source_filter"] = filter_metadata["source"]
            rpc_params["filter"] = {k: v for k, v in filter_metadata.items() if k != "source"}
        elif filter_metadata:
            rpc_params["filter"] = filter_metadata
        else:
            rpc_params["filter"] = {}

        if source_filter:
            rpc_params["source_filter"] = source_filter

        response = self.client.rpc("match_archon_code_examples", rpc_params).execute()

        results = []
        if response.data:
            for row in response.data:
                similarity = float(row.get("similarity", 0.0))
                if similarity >= SIMILARITY_THRESHOLD:
                    results.append(row)

        return results

    async def search_code_examples_hybrid(
        self,
        query: str,
        query_embedding: list[float],
        match_count: int = 10,
        filter_metadata: dict[str, Any] | None = None,
        source_filter: str | None = None,
    ) -> list[dict[str, Any]]:
        """Hybrid search on code examples."""
        filter_json = dict(filter_metadata) if filter_metadata else {}

        # Extract source filter from metadata if not provided directly
        effective_source_filter = source_filter
        if not effective_source_filter and "source" in filter_json:
            effective_source_filter = filter_json.pop("source")

        response = self.client.rpc(
            "hybrid_search_archon_code_examples",
            {
                "query_embedding": query_embedding,
                "query_text": query,
                "match_count": match_count,
                "filter": filter_json,
                "source_filter": effective_source_filter,
            },
        ).execute()

        if not response.data:
            return []

        results = []
        for row in response.data:
            results.append({
                "id": row["id"],
                "url": row["url"],
                "chunk_number": row["chunk_number"],
                "content": row["content"],
                "summary": row.get("summary", ""),
                "metadata": row["metadata"],
                "source_id": row["source_id"],
                "similarity": row["similarity"],
                "match_type": row["match_type"],
            })

        return results
