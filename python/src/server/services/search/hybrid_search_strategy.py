"""
Hybrid Search Strategy

Implements hybrid search combining vector similarity search with full-text search
using PostgreSQL's ts_vector for improved recall and precision in document and
code example retrieval.

Strategy combines:
1. Vector/semantic search for conceptual matches
2. Full-text search using ts_vector for efficient keyword matching
3. Returns union of both result sets for maximum coverage
"""

from typing import Any

from ...config.logfire_config import get_logger, safe_span
from ..embeddings.embedding_service import create_embedding
from ..repositories.factory import Repositories, get_repositories

logger = get_logger(__name__)


class HybridSearchStrategy:
    """Strategy class implementing hybrid search combining vector and full-text search"""

    def __init__(self, repos: Repositories | None = None, base_strategy=None):
        self._repos = repos
        self.base_strategy = base_strategy

    @property
    def repos(self) -> Repositories:
        """Lazy-load repositories."""
        if self._repos is None:
            self._repos = get_repositories()
        return self._repos

    async def search_documents_hybrid(
        self,
        query: str,
        query_embedding: list[float],
        match_count: int,
        filter_metadata: dict | None = None,
    ) -> list[dict[str, Any]]:
        """
        Perform hybrid search on archon_crawled_pages table using the PostgreSQL
        hybrid search function that combines vector and full-text search.

        Args:
            query: Original search query text
            query_embedding: Pre-computed query embedding
            match_count: Number of results to return
            filter_metadata: Optional metadata filter dict

        Returns:
            List of matching documents from both vector and text search
        """
        with safe_span("hybrid_search_documents") as span:
            try:
                # Prepare filter and source parameters
                filter_json = filter_metadata.copy() if filter_metadata else {}
                source_filter = filter_json.pop("source", None) if "source" in filter_json else None

                # Use repository for hybrid search
                results = await self.repos.vector_search.search_documents_hybrid(
                    query=query,
                    query_embedding=query_embedding,
                    match_count=match_count,
                    filter_metadata=filter_json if filter_json else None,
                    source_filter=source_filter,
                )

                span.set_attribute("results_count", len(results))

                # Log match type distribution for debugging
                match_types = {}
                for r in results:
                    mt = r.get("match_type", "unknown")
                    match_types[mt] = match_types.get(mt, 0) + 1

                logger.debug(
                    f"Hybrid search returned {len(results)} results. "
                    f"Match types: {match_types}"
                )

                return results

            except Exception as e:
                logger.error(f"Hybrid document search failed: {e}")
                span.set_attribute("error", str(e))
                return []

    async def search_code_examples_hybrid(
        self,
        query: str,
        match_count: int,
        filter_metadata: dict | None = None,
        source_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """
        Perform hybrid search on archon_code_examples table using the PostgreSQL
        hybrid search function that combines vector and full-text search.

        Args:
            query: Search query text
            match_count: Number of results to return
            filter_metadata: Optional metadata filter dict
            source_id: Optional source ID to filter results

        Returns:
            List of matching code examples from both vector and text search
        """
        with safe_span("hybrid_search_code_examples") as span:
            try:
                # Create query embedding
                query_embedding = await create_embedding(query)

                if not query_embedding:
                    logger.error("Failed to create embedding for code example query")
                    return []

                # Prepare filter and source parameters
                filter_json = filter_metadata.copy() if filter_metadata else {}
                # Use source_id parameter if provided, otherwise check filter_metadata
                final_source_filter = source_id
                if not final_source_filter and "source" in filter_json:
                    final_source_filter = filter_json.pop("source")

                # Use repository for hybrid code search
                results = await self.repos.vector_search.search_code_examples_hybrid(
                    query=query,
                    query_embedding=query_embedding,
                    match_count=match_count,
                    filter_metadata=filter_json if filter_json else None,
                    source_filter=final_source_filter,
                )

                span.set_attribute("results_count", len(results))

                # Log match type distribution for debugging
                match_types = {}
                for r in results:
                    mt = r.get("match_type", "unknown")
                    match_types[mt] = match_types.get(mt, 0) + 1

                logger.debug(
                    f"Hybrid code search returned {len(results)} results. "
                    f"Match types: {match_types}"
                )

                return results

            except Exception as e:
                logger.error(f"Hybrid code example search failed: {e}")
                span.set_attribute("error", str(e))
                return []
