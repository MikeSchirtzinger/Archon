"""SurrealDB implementation of DocumentRepository."""

from typing import Any

from ....config.logfire_config import get_logger
from .client import get_surreal_client

logger = get_logger(__name__)


def _strip_table_prefix(record_id: str) -> str:
    """Strip 'table:' prefix from SurrealDB record IDs."""
    if ":" in record_id:
        return record_id.split(":", 1)[1]
    return record_id


class SurrealDocumentRepository:
    """SurrealDB-backed document repository."""

    async def store_documents(
        self,
        documents: list[dict[str, Any]],
    ) -> dict[str, int]:
        """Store document chunks with embeddings."""
        if not documents:
            return {"chunks_stored": 0}

        client = await get_surreal_client()

        # Prepare documents - store embedding dimension as metadata
        prepared = []
        for doc in documents:
            record = dict(doc)
            embedding = record.get("embedding")
            if embedding:
                record["embedding_dimension"] = len(embedding)
            prepared.append(record)

        # Insert all documents
        await client.query("INSERT INTO document $documents", {"documents": prepared})

        return {"chunks_stored": len(prepared)}

    async def delete_documents_by_urls(self, urls: list[str]) -> int:
        """Delete all document chunks for the given URLs."""
        if not urls:
            return 0

        client = await get_surreal_client()
        result = await client.query("DELETE FROM document WHERE url IN $urls", {"urls": urls})

        deleted = 0
        if result and len(result) > 0 and result[0].get("result"):
            deleted = len(result[0]["result"])

        return deleted

    async def get_documents_by_source(self, source_id: str, limit: int | None = None) -> list[dict[str, Any]]:
        """Get document chunks by source_id."""
        client = await get_surreal_client()

        if limit is not None:
            result = await client.query(
                "SELECT * FROM document WHERE source_id = $source_id LIMIT $limit", {"source_id": source_id, "limit": limit}
            )
        else:
            result = await client.query("SELECT * FROM document WHERE source_id = $source_id", {"source_id": source_id})

        documents = []
        if result and len(result) > 0 and result[0].get("result"):
            documents = result[0]["result"]
            for doc in documents:
                if "id" in doc:
                    doc["id"] = _strip_table_prefix(str(doc["id"]))

        return documents

    async def count_documents_by_source(self, source_id: str) -> int:
        """Count document chunks for a source."""
        client = await get_surreal_client()
        result = await client.query(
            "SELECT count() FROM document WHERE source_id = $source_id GROUP ALL", {"source_id": source_id}
        )

        if result and len(result) > 0 and result[0].get("result"):
            count_data = result[0]["result"]
            if count_data and "count" in count_data[0]:
                return count_data[0]["count"]

        return 0

    async def get_first_url_for_source(self, source_id: str) -> str | None:
        """Get the first URL associated with a source."""
        client = await get_surreal_client()
        result = await client.query(
            "SELECT url FROM document WHERE source_id = $source_id LIMIT 1", {"source_id": source_id}
        )

        if result and len(result) > 0 and result[0].get("result"):
            records = result[0]["result"]
            if records and "url" in records[0]:
                return records[0]["url"]

        return None
