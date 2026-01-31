"""Supabase implementation of PageMetadataRepository."""

from typing import Any

from postgrest.exceptions import APIError

from ....config.logfire_config import get_logger, safe_logfire_error, safe_logfire_info
from ...client_manager import get_supabase_client

logger = get_logger(__name__)


class SupabasePageMetadataRepository:
    """Supabase-backed page metadata repository wrapping archon_page_metadata table operations."""

    def __init__(self):
        self._client = None

    @property
    def client(self):
        if self._client is None:
            self._client = get_supabase_client()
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
                f"Upserting {len(pages)} pages into archon_page_metadata table"
            )
            result = (
                self.client.table("archon_page_metadata")
                .upsert(pages, on_conflict="url")
                .execute()
            )

            # Build url → page_id mapping
            for page in result.data:
                url_to_page_id[page["url"]] = page["id"]

            safe_logfire_info(
                f"Successfully stored {len(url_to_page_id)}/{len(pages)} pages in archon_page_metadata"
            )

        except APIError as e:
            safe_logfire_error(
                f"Database error upserting pages | attempted={len(pages)} | error={str(e)}"
            )
            logger.error(f"Failed to upsert pages: {e}", exc_info=True)
            # Don't raise - allow chunking to continue even if page storage fails

        except Exception as e:
            safe_logfire_error(
                f"Unexpected error upserting pages | attempted={len(pages)} | error={str(e)}"
            )
            logger.error(f"Unexpected error upserting pages: {e}", exc_info=True)
            # Don't raise - allow chunking to continue

        return url_to_page_id

    async def update_chunk_count(self, page_id: str, chunk_count: int) -> None:
        """
        Update the chunk_count field for a page after chunking is complete.

        Args:
            page_id: The UUID of the page to update
            chunk_count: Number of chunks created from this page
        """
        try:
            self.client.table("archon_page_metadata").update(
                {"chunk_count": chunk_count}
            ).eq("id", page_id).execute()

            safe_logfire_info(f"Updated chunk_count={chunk_count} for page_id={page_id}")

        except APIError as e:
            logger.warning(
                f"Database error updating chunk_count for page {page_id}: {e}", exc_info=True
            )
        except Exception as e:
            logger.warning(
                f"Unexpected error updating chunk_count for page {page_id}: {e}", exc_info=True
            )

    async def get_page_by_id(self, page_id: str, full_content: bool = False) -> dict[str, Any] | None:
        """
        Get a page by ID.

        Args:
            page_id: The UUID of the page
            full_content: If True, return all fields; if False, return only summary fields

        Returns:
            Page record with id, url, section_title, word_count, etc., or None if not found
        """
        try:
            select_fields = "*" if full_content else "id, url, section_title, word_count"
            result = (
                self.client.table("archon_page_metadata")
                .select(select_fields)
                .eq("id", page_id)
                .maybe_single()
                .execute()
            )
            return result.data if result.data else None

        except APIError as e:
            logger.error(f"Database error getting page by id {page_id}: {e}", exc_info=True)
            return None
        except Exception as e:
            logger.error(f"Unexpected error getting page by id {page_id}: {e}", exc_info=True)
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
            result = (
                self.client.table("archon_page_metadata")
                .select(select_fields)
                .eq("url", url)
                .maybe_single()
                .execute()
            )
            return result.data if result.data else None

        except APIError as e:
            logger.error(f"Database error getting page by url {url}: {e}", exc_info=True)
            return None
        except Exception as e:
            logger.error(f"Unexpected error getting page by url {url}: {e}", exc_info=True)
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
            query = self.client.table("archon_page_metadata").select(
                "id, url, section_title, section_order, word_count, char_count, chunk_count"
            ).eq("source_id", source_id)

            if section:
                query = query.eq("section_title", section)

            query = query.order("section_order").order("created_at")
            result = query.execute()
            return result.data or []

        except APIError as e:
            logger.error(f"Database error listing pages for source {source_id}: {e}", exc_info=True)
            return []
        except Exception as e:
            logger.error(f"Unexpected error listing pages for source {source_id}: {e}", exc_info=True)
            return []
