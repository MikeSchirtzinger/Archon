"""
Base Search Strategy

Implements the foundational vector similarity search that all other strategies build upon.
This is the core semantic search functionality.
"""

from typing import Any

from ...config.logfire_config import get_logger, safe_span
from ..repositories.factory import Repositories, get_repositories

logger = get_logger(__name__)

# Fixed similarity threshold for vector results
SIMILARITY_THRESHOLD = 0.05


class BaseSearchStrategy:
    """Base strategy implementing fundamental vector similarity search"""

    def __init__(self, repos: Repositories | None = None):
        """Initialize with repositories container"""
        self._repos = repos

    @property
    def repos(self) -> Repositories:
        """Lazy-load repositories."""
        if self._repos is None:
            self._repos = get_repositories()
        return self._repos

    async def vector_search(
        self,
        query_embedding: list[float],
        match_count: int,
        filter_metadata: dict | None = None,
        table_rpc: str = "match_archon_crawled_pages",
    ) -> list[dict[str, Any]]:
        """
        Perform basic vector similarity search.

        This is the foundational semantic search that all strategies use.

        Args:
            query_embedding: The embedding vector for the query
            match_count: Number of results to return
            filter_metadata: Optional metadata filters
            table_rpc: The RPC function to call (match_archon_crawled_pages or match_archon_code_examples)

        Returns:
            List of matching documents with similarity scores
        """
        with safe_span("base_vector_search", table=table_rpc, match_count=match_count) as span:
            try:
                # Determine which repository method to use based on table_rpc
                is_code_search = table_rpc == "match_archon_code_examples"

                # Extract source filter if present
                source_filter = None
                metadata_filter = None

                if filter_metadata:
                    if "source" in filter_metadata:
                        source_filter = filter_metadata["source"]
                    else:
                        metadata_filter = filter_metadata

                # Execute search using repository
                if is_code_search:
                    results = await self.repos.vector_search.search_code_examples(
                        query_embedding=query_embedding,
                        match_count=match_count,
                        filter_metadata=metadata_filter,
                        source_filter=source_filter,
                    )
                else:
                    results = await self.repos.vector_search.search_documents(
                        query_embedding=query_embedding,
                        match_count=match_count,
                        filter_metadata=metadata_filter,
                        source_filter=source_filter,
                    )

                # Filter by similarity threshold
                filtered_results = []
                for result in results:
                    similarity = float(result.get("similarity", 0.0))
                    if similarity >= SIMILARITY_THRESHOLD:
                        filtered_results.append(result)

                span.set_attribute("results_found", len(filtered_results))
                span.set_attribute(
                    "results_filtered",
                    len(results) - len(filtered_results),
                )

                return filtered_results

            except Exception as e:
                logger.error(f"Vector search failed: {e}")
                span.set_attribute("error", str(e))
                return []
