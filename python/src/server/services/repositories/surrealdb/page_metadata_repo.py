"""SurrealDB implementation of PageMetadataRepository."""

from typing import Any

from ....config.logfire_config import get_logger, safe_logfire_error, safe_logfire_info
from .client import get_surreal_client

logger = get_logger(__name__)


class SurrealPageMetadataRepository:
    """SurrealDB-backed page metadata repository for page_metadata table."""

    def __init__(self):
        self._client = None

    @property
    def client(self):
        if self._client is None:
            self._client = get_surreal_client()
        return self._client

    async def upsert_pages(self, pages: list[dict[str, Any]]) -> dict[str, str]:
        """
        Upsert page records and return url -> page_id mapping.

        Args:
            pages: List of page records with url, full_content, source_id, etc.

        Returns:
            Dictionary mapping url to page_id for FK references
        """
        url_to_page_id: dict[str, str] = {}

        if not pages:
            return url_to_page_id

        try:
            safe_logfire_info(
                f"Upserting {len(pages)} pages into page_metadata table"
            )

            # SurrealDB upsert: use url as unique key
            for page in pages:
                # Query for existing page by url
                query = "SELECT id FROM page_metadata WHERE url = $url LIMIT 1"
                result = await self.client.query(query, {"url": page["url"]})

                if result and len(result) > 0 and len(result[0]) > 0:
                    # Update existing page
                    page_id = result[0][0]["id"]
                    update_query = """
                        UPDATE $page_id SET
                            full_content = $full_content,
                            section_title = $section_title,
                            section_order = $section_order,
                            word_count = $word_count,
                            char_count = $char_count,
                            chunk_count = $chunk_count,
                            metadata = $metadata
                    """
                    await self.client.query(update_query, {
                        "page_id": page_id,
                        "full_content": page.get("full_content", ""),
                        "section_title": page.get("section_title"),
                        "section_order": page.get("section_order", 0),
                        "word_count": page.get("word_count", 0),
                        "char_count": page.get("char_count", 0),
                        "chunk_count": page.get("chunk_count", 0),
                        "metadata": page.get("metadata", {}),
                    })
                    url_to_page_id[page["url"]] = page_id
                else:
                    # Create new page
                    create_query = """
                        CREATE page_metadata SET
                            source_id = $source_id,
                            url = $url,
                            full_content = $full_content,
                            section_title = $section_title,
                            section_order = $section_order,
                            word_count = $word_count,
                            char_count = $char_count,
                            chunk_count = $chunk_count,
                            metadata = $metadata
                    """
                    result = await self.client.query(create_query, {
                        "source_id": page["source_id"],
                        "url": page["url"],
                        "full_content": page.get("full_content", ""),
                        "section_title": page.get("section_title"),
                        "section_order": page.get("section_order", 0),
                        "word_count": page.get("word_count", 0),
                        "char_count": page.get("char_count", 0),
                        "chunk_count": page.get("chunk_count", 0),
                        "metadata": page.get("metadata", {}),
                    })
                    if result and len(result) > 0 and len(result[0]) > 0:
                        page_id = result[0][0]["id"]
                        url_to_page_id[page["url"]] = page_id

            safe_logfire_info(
                f"Successfully stored {len(url_to_page_id)}/{len(pages)} pages in page_metadata"
            )

        except Exception as e:
            safe_logfire_error(
                f"Error upserting pages | attempted={len(pages)} | error={str(e)}"
            )
            logger.error(f"Failed to upsert pages: {e}", exc_info=True)
            # Don't raise - allow chunking to continue even if page storage fails

        return url_to_page_id

    async def update_chunk_count(self, page_id: str, chunk_count: int) -> None:
        """
        Update the chunk_count field for a page after chunking is complete.

        Args:
            page_id: The ID of the page to update
            chunk_count: Number of chunks created from this page
        """
        try:
            query = "UPDATE $page_id SET chunk_count = $chunk_count"
            await self.client.query(query, {
                "page_id": page_id,
                "chunk_count": chunk_count
            })

            safe_logfire_info(f"Updated chunk_count={chunk_count} for page_id={page_id}")

        except Exception as e:
            logger.warning(
                f"Error updating chunk_count for page {page_id}: {e}", exc_info=True
            )

    async def get_page_by_id(self, page_id: str, full_content: bool = False) -> dict[str, Any] | None:
        """
        Get a page by ID.

        Args:
            page_id: The ID of the page
            full_content: If True, return all fields; if False, return only summary fields

        Returns:
            Page record with id, url, section_title, word_count, etc., or None if not found
        """
        try:
            select_fields = "*" if full_content else "id, url, section_title, word_count"
            query = f"SELECT {select_fields} FROM $page_id"
            result = await self.client.query(query, {"page_id": page_id})

            if result and len(result) > 0 and len(result[0]) > 0:
                return result[0][0]
            return None

        except Exception as e:
            logger.error(f"Error getting page by id {page_id}: {e}", exc_info=True)
            return None

    async def get_page_by_url(self, url: str, full_content: bool = False) -> dict[str, Any] | None:
        """
        Get a page by URL.

        Args:
            url: The page URL
            full_content: If True, return all fields; if False, return only summary fields

        Returns:
            Page record with id, url, section_title, word_count, etc., or None if not found
        """
        try:
            select_fields = "*" if full_content else "id, url, section_title, word_count"
            query = f"SELECT {select_fields} FROM page_metadata WHERE url = $url LIMIT 1"
            result = await self.client.query(query, {"url": url})

            if result and len(result) > 0 and len(result[0]) > 0:
                return result[0][0]
            return None

        except Exception as e:
            logger.error(f"Error getting page by url {url}: {e}", exc_info=True)
            return None

    async def list_pages_by_source(
        self, source_id: str, section: str | None = None
    ) -> list[dict[str, Any]]:
        """
        List pages for a source, optionally filtered by section.

        Args:
            source_id: The source ID to filter by
            section: Optional section title to filter by

        Returns:
            List of page records (summary fields only, no full_content)
        """
        try:
            if section:
                query = """
                    SELECT id, url, section_title, section_order, word_count, char_count, chunk_count
                    FROM page_metadata
                    WHERE source_id = $source_id AND section_title = $section
                    ORDER BY section_order, created_at
                """
                params = {"source_id": source_id, "section": section}
            else:
                query = """
                    SELECT id, url, section_title, section_order, word_count, char_count, chunk_count
                    FROM page_metadata
                    WHERE source_id = $source_id
                    ORDER BY section_order, created_at
                """
                params = {"source_id": source_id}

            result = await self.client.query(query, params)

            if result and len(result) > 0:
                return result[0]
            return []

        except Exception as e:
            logger.error(f"Error listing pages for source {source_id}: {e}", exc_info=True)
            return []
