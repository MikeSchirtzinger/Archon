"""SurrealDB implementation of CodeExampleRepository."""

from typing import Any

from ....config.logfire_config import get_logger
from .client import get_surreal_client

logger = get_logger(__name__)


def _strip_table_prefix(record_id: str) -> str:
    """Strip 'table:' prefix from SurrealDB record IDs."""
    if ":" in record_id:
        return record_id.split(":", 1)[1]
    return record_id


class SurrealCodeExampleRepository:
    """SurrealDB-backed code example repository."""

    async def store_code_examples(
        self,
        code_examples: list[dict[str, Any]],
    ) -> dict[str, int]:
        """Store code examples with embeddings."""
        if not code_examples:
            return {"examples_stored": 0}

        client = await get_surreal_client()

        # Prepare code examples - store embedding dimension as metadata
        prepared = []
        for example in code_examples:
            record = dict(example)
            embedding = record.get("embedding")
            if embedding:
                record["embedding_dimension"] = len(embedding)
            prepared.append(record)

        # Insert all code examples
        await client.query("INSERT INTO code_example $examples", {"examples": prepared})

        return {"examples_stored": len(prepared)}

    async def delete_code_examples_by_urls(self, urls: list[str]) -> int:
        """Delete code examples by URLs."""
        if not urls:
            return 0

        client = await get_surreal_client()
        result = await client.query("DELETE FROM code_example WHERE url IN $urls", {"urls": urls})

        deleted = 0
        if result and len(result) > 0 and result[0].get("result"):
            deleted = len(result[0]["result"])

        return deleted

    async def get_code_examples_by_source(self, source_id: str) -> list[dict[str, Any]]:
        """Get code examples by source_id."""
        client = await get_surreal_client()
        result = await client.query("SELECT * FROM code_example WHERE source_id = $source_id", {"source_id": source_id})

        examples = []
        if result and len(result) > 0 and result[0].get("result"):
            examples = result[0]["result"]
            for example in examples:
                if "id" in example:
                    example["id"] = _strip_table_prefix(str(example["id"]))

        return examples

    async def count_code_examples_by_source(self, source_id: str) -> int:
        """Count code examples for a source."""
        client = await get_surreal_client()
        result = await client.query(
            "SELECT count() FROM code_example WHERE source_id = $source_id GROUP ALL", {"source_id": source_id}
        )

        if result and len(result) > 0 and result[0].get("result"):
            count_data = result[0]["result"]
            if count_data and "count" in count_data[0]:
                return count_data[0]["count"]

        return 0
