"""SurrealDB implementation of VectorSearchRepository."""

from typing import Any

from ....config.logfire_config import get_logger
from .client import get_surreal_client

logger = get_logger(__name__)

# Fixed similarity threshold for vector results
SIMILARITY_THRESHOLD = 0.05


def _strip_table_prefix(record_id: str) -> str:
    """Strip 'table:' prefix from SurrealDB record IDs."""
    if ":" in record_id:
        return record_id.split(":", 1)[1]
    return record_id


class SurrealVectorSearchRepository:
    """SurrealDB-backed vector search repository using cosine similarity."""

    async def search_documents(
        self,
        query_embedding: list[float],
        match_count: int = 10,
        filter_metadata: dict[str, Any] | None = None,
        source_filter: str | None = None,
    ) -> list[dict[str, Any]]:
        """Vector similarity search on documents."""
        client = await get_surreal_client()

        # Build WHERE clause
        where_clauses = ["embedding IS NOT NONE"]
        params: dict[str, Any] = {"embedding": query_embedding, "limit": match_count}

        if source_filter:
            where_clauses.append("source_id = $source_filter")
            params["source_filter"] = source_filter
        elif filter_metadata and "source" in filter_metadata:
            where_clauses.append("source_id = $source_filter")
            params["source_filter"] = filter_metadata["source"]

        # Additional metadata filters
        if filter_metadata:
            for key, value in filter_metadata.items():
                if key != "source":
                    param_name = f"meta_{key}"
                    where_clauses.append(f"metadata.{key} = ${param_name}")
                    params[param_name] = value

        where_clause = " AND ".join(where_clauses)

        # Execute vector similarity search
        result = await client.query(
            f"""
            SELECT *,
                   vector::similarity::cosine(embedding, $embedding) AS similarity
            FROM document
            WHERE {where_clause}
            ORDER BY similarity DESC
            LIMIT $limit
            """,
            params,
        )

        results = []
        if result and len(result) > 0 and result[0].get("result"):
            for row in result[0]["result"]:
                similarity = float(row.get("similarity", 0.0))
                if similarity >= SIMILARITY_THRESHOLD:
                    if "id" in row:
                        row["id"] = _strip_table_prefix(str(row["id"]))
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
        client = await get_surreal_client()

        # Build WHERE clause
        where_clauses = []
        params: dict[str, Any] = {"embedding": query_embedding, "query": query.lower(), "limit": match_count}

        if source_filter:
            where_clauses.append("source_id = $source_filter")
            params["source_filter"] = source_filter
        elif filter_metadata and "source" in filter_metadata:
            where_clauses.append("source_id = $source_filter")
            params["source_filter"] = filter_metadata["source"]

        # Additional metadata filters
        if filter_metadata:
            for key, value in filter_metadata.items():
                if key != "source":
                    param_name = f"meta_{key}"
                    where_clauses.append(f"metadata.{key} = ${param_name}")
                    params[param_name] = value

        where_clause = " AND ".join(where_clauses) if where_clauses else "true"

        # Vector search
        vector_result = await client.query(
            f"""
            SELECT *,
                   vector::similarity::cosine(embedding, $embedding) AS similarity,
                   'vector' AS match_type
            FROM document
            WHERE {where_clause} AND embedding IS NOT NONE
            ORDER BY similarity DESC
            LIMIT $limit
            """,
            params,
        )

        # Keyword search
        keyword_result = await client.query(
            f"""
            SELECT *,
                   0.5 AS similarity,
                   'keyword' AS match_type
            FROM document
            WHERE {where_clause} AND string::lowercase(content) CONTAINS $query
            LIMIT $limit
            """,
            params,
        )

        # Merge and deduplicate results
        seen_ids = set()
        results = []

        # Add vector results first
        if vector_result and len(vector_result) > 0 and vector_result[0].get("result"):
            for row in vector_result[0]["result"]:
                row_id = str(row.get("id", ""))
                if row_id not in seen_ids:
                    seen_ids.add(row_id)
                    if "id" in row:
                        row["id"] = _strip_table_prefix(str(row["id"]))
                    results.append(row)

        # Add keyword results
        if keyword_result and len(keyword_result) > 0 and keyword_result[0].get("result"):
            for row in keyword_result[0]["result"]:
                row_id = str(row.get("id", ""))
                if row_id not in seen_ids:
                    seen_ids.add(row_id)
                    if "id" in row:
                        row["id"] = _strip_table_prefix(str(row["id"]))
                    results.append(row)

        # Limit to match_count
        return results[:match_count]

    async def search_code_examples(
        self,
        query_embedding: list[float],
        match_count: int = 10,
        filter_metadata: dict[str, Any] | None = None,
        source_filter: str | None = None,
    ) -> list[dict[str, Any]]:
        """Vector similarity search on code examples."""
        client = await get_surreal_client()

        # Build WHERE clause
        where_clauses = ["embedding IS NOT NONE"]
        params: dict[str, Any] = {"embedding": query_embedding, "limit": match_count}

        if source_filter:
            where_clauses.append("source_id = $source_filter")
            params["source_filter"] = source_filter
        elif filter_metadata and "source" in filter_metadata:
            where_clauses.append("source_id = $source_filter")
            params["source_filter"] = filter_metadata["source"]

        # Additional metadata filters
        if filter_metadata:
            for key, value in filter_metadata.items():
                if key != "source":
                    param_name = f"meta_{key}"
                    where_clauses.append(f"metadata.{key} = ${param_name}")
                    params[param_name] = value

        where_clause = " AND ".join(where_clauses)

        # Execute vector similarity search
        result = await client.query(
            f"""
            SELECT *,
                   vector::similarity::cosine(embedding, $embedding) AS similarity
            FROM code_example
            WHERE {where_clause}
            ORDER BY similarity DESC
            LIMIT $limit
            """,
            params,
        )

        results = []
        if result and len(result) > 0 and result[0].get("result"):
            for row in result[0]["result"]:
                similarity = float(row.get("similarity", 0.0))
                if similarity >= SIMILARITY_THRESHOLD:
                    if "id" in row:
                        row["id"] = _strip_table_prefix(str(row["id"]))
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
        client = await get_surreal_client()

        # Build WHERE clause
        where_clauses = []
        params: dict[str, Any] = {"embedding": query_embedding, "query": query.lower(), "limit": match_count}

        if source_filter:
            where_clauses.append("source_id = $source_filter")
            params["source_filter"] = source_filter
        elif filter_metadata and "source" in filter_metadata:
            where_clauses.append("source_id = $source_filter")
            params["source_filter"] = filter_metadata["source"]

        # Additional metadata filters
        if filter_metadata:
            for key, value in filter_metadata.items():
                if key != "source":
                    param_name = f"meta_{key}"
                    where_clauses.append(f"metadata.{key} = ${param_name}")
                    params[param_name] = value

        where_clause = " AND ".join(where_clauses) if where_clauses else "true"

        # Vector search
        vector_result = await client.query(
            f"""
            SELECT *,
                   vector::similarity::cosine(embedding, $embedding) AS similarity,
                   'vector' AS match_type
            FROM code_example
            WHERE {where_clause} AND embedding IS NOT NONE
            ORDER BY similarity DESC
            LIMIT $limit
            """,
            params,
        )

        # Keyword search
        keyword_result = await client.query(
            f"""
            SELECT *,
                   0.5 AS similarity,
                   'keyword' AS match_type
            FROM code_example
            WHERE {where_clause} AND (string::lowercase(content) CONTAINS $query OR string::lowercase(summary) CONTAINS $query)
            LIMIT $limit
            """,
            params,
        )

        # Merge and deduplicate results
        seen_ids = set()
        results = []

        # Add vector results first
        if vector_result and len(vector_result) > 0 and vector_result[0].get("result"):
            for row in vector_result[0]["result"]:
                row_id = str(row.get("id", ""))
                if row_id not in seen_ids:
                    seen_ids.add(row_id)
                    if "id" in row:
                        row["id"] = _strip_table_prefix(str(row["id"]))
                    results.append(row)

        # Add keyword results
        if keyword_result and len(keyword_result) > 0 and keyword_result[0].get("result"):
            for row in keyword_result[0]["result"]:
                row_id = str(row.get("id", ""))
                if row_id not in seen_ids:
                    seen_ids.add(row_id)
                    if "id" in row:
                        row["id"] = _strip_table_prefix(str(row["id"]))
                    results.append(row)

        # Limit to match_count
        return results[:match_count]
