"""
Repository interfaces for Archon's database abstraction layer.

These Protocols define the contract that all database backends must implement.
Using Protocol instead of ABC because:
1. Structural subtyping - implementations don't need to inherit
2. Better type checking support
3. Cleaner for dependency injection
"""

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class SourceRepository(Protocol):
    """Repository for knowledge source operations (archon_sources)."""

    async def create_source(self, source_data: dict[str, Any]) -> dict[str, Any]:
        """Create or upsert a source record. Returns the created/updated record."""
        ...

    async def get_source(self, source_id: str) -> dict[str, Any] | None:
        """Get a source by source_id. Returns None if not found."""
        ...

    async def list_sources(
        self,
        page: int = 1,
        per_page: int = 20,
        knowledge_type: str | None = None,
        search: str | None = None,
    ) -> dict[str, Any]:
        """List sources with pagination and filtering. Returns {items, total, page, per_page, pages}."""
        ...

    async def update_source(self, source_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        """Update a source record. Returns the updated record."""
        ...

    async def delete_source(self, source_id: str) -> bool:
        """Delete a source. Returns True on success."""
        ...

    async def get_all_sources(self) -> list[dict[str, Any]]:
        """Get all sources (for MCP tools, etc.)."""
        ...


@runtime_checkable
class DocumentRepository(Protocol):
    """Repository for document/chunk operations (archon_crawled_pages)."""

    async def store_documents(
        self,
        documents: list[dict[str, Any]],
    ) -> dict[str, int]:
        """
        Store document chunks with embeddings.
        Each document dict contains: url, chunk_number, content, embedding, metadata, source_id.
        Returns {chunks_stored: int}.
        """
        ...

    async def delete_documents_by_urls(self, urls: list[str]) -> int:
        """Delete all document chunks for the given URLs. Returns count deleted."""
        ...

    async def get_documents_by_source(
        self, source_id: str, limit: int | None = None
    ) -> list[dict[str, Any]]:
        """Get document chunks by source_id."""
        ...

    async def count_documents_by_source(self, source_id: str) -> int:
        """Count document chunks for a source."""
        ...

    async def get_first_url_for_source(self, source_id: str) -> str | None:
        """Get the first URL associated with a source."""
        ...


@runtime_checkable
class CodeExampleRepository(Protocol):
    """Repository for code example operations (archon_code_examples)."""

    async def store_code_examples(
        self,
        code_examples: list[dict[str, Any]],
    ) -> dict[str, int]:
        """
        Store code examples with embeddings.
        Each example dict: url, chunk_number, content, summary, embedding, metadata, source_id.
        Returns {examples_stored: int}.
        """
        ...

    async def delete_code_examples_by_urls(self, urls: list[str]) -> int:
        """Delete code examples by URLs. Returns count deleted."""
        ...

    async def get_code_examples_by_source(self, source_id: str) -> list[dict[str, Any]]:
        """Get code examples by source_id."""
        ...

    async def count_code_examples_by_source(self, source_id: str) -> int:
        """Count code examples for a source."""
        ...


@runtime_checkable
class VectorSearchRepository(Protocol):
    """Repository for vector similarity search operations."""

    async def search_documents(
        self,
        query_embedding: list[float],
        match_count: int = 10,
        filter_metadata: dict[str, Any] | None = None,
        source_filter: str | None = None,
    ) -> list[dict[str, Any]]:
        """
        Vector similarity search on documents.
        Returns list of {id, url, chunk_number, content, metadata, source_id, similarity}.
        """
        ...

    async def search_documents_hybrid(
        self,
        query: str,
        query_embedding: list[float],
        match_count: int = 10,
        filter_metadata: dict[str, Any] | None = None,
        source_filter: str | None = None,
    ) -> list[dict[str, Any]]:
        """
        Hybrid search combining vector + full-text on documents.
        Returns list of {id, url, chunk_number, content, metadata, source_id, similarity, match_type}.
        """
        ...

    async def search_code_examples(
        self,
        query_embedding: list[float],
        match_count: int = 10,
        filter_metadata: dict[str, Any] | None = None,
        source_filter: str | None = None,
    ) -> list[dict[str, Any]]:
        """Vector similarity search on code examples."""
        ...

    async def search_code_examples_hybrid(
        self,
        query: str,
        query_embedding: list[float],
        match_count: int = 10,
        filter_metadata: dict[str, Any] | None = None,
        source_filter: str | None = None,
    ) -> list[dict[str, Any]]:
        """Hybrid search on code examples."""
        ...


@runtime_checkable
class ProjectRepository(Protocol):
    """Repository for project operations (archon_projects)."""

    async def create_project(self, project_data: dict[str, Any]) -> dict[str, Any]:
        """Create a project. Returns the created project."""
        ...

    async def get_project(self, project_id: str) -> dict[str, Any] | None:
        """Get a project by ID with linked sources."""
        ...

    async def list_projects(self, include_content: bool = True) -> list[dict[str, Any]]:
        """List all projects."""
        ...

    async def update_project(self, project_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        """Update a project. Returns updated project."""
        ...

    async def delete_project(self, project_id: str) -> bool:
        """Delete a project and associated tasks. Returns True on success."""
        ...

    async def get_project_features(self, project_id: str) -> list[dict[str, Any]]:
        """Get features for a project."""
        ...

    async def link_project_source(self, project_id: str, source_id: str, source_type: str) -> bool:
        """Link a source to a project. source_type is either 'technical' or 'business'. Returns True on success."""
        ...

    async def unlink_project_sources_by_type(self, project_id: str, source_type: str) -> int:
        """Unlink all sources of a given type from a project. Returns count removed."""
        ...

    async def create_version(self, version_data: dict[str, Any]) -> dict[str, Any]:
        """Create a document version snapshot. Returns the created version."""
        ...

    async def get_version_history(
        self, project_id: str, field_name: str | None = None
    ) -> list[dict[str, Any]]:
        """Get version history for a project. Returns list of versions."""
        ...

    async def get_version(
        self, project_id: str, field_name: str, version_number: int
    ) -> dict[str, Any] | None:
        """Get a specific version by number. Returns None if not found."""
        ...

    async def get_highest_version_number(self, project_id: str, field_name: str) -> int:
        """Get the highest version number for a project field. Returns 0 if none exist."""
        ...


@runtime_checkable
class TaskRepository(Protocol):
    """Repository for task operations (archon_tasks)."""

    async def create_task(self, task_data: dict[str, Any]) -> dict[str, Any]:
        """Create a task. Returns the created task."""
        ...

    async def get_task(self, task_id: str) -> dict[str, Any] | None:
        """Get a task by ID."""
        ...

    async def list_tasks(
        self,
        project_id: str | None = None,
        status: str | None = None,
        include_closed: bool = False,
        include_archived: bool = False,
        search_query: str | None = None,
    ) -> list[dict[str, Any]]:
        """List tasks with filtering."""
        ...

    async def update_task(self, task_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        """Update a task. Returns updated task."""
        ...

    async def archive_task(self, task_id: str, archived_by: str = "mcp") -> bool:
        """Archive a task. Returns True on success."""
        ...

    async def get_task_counts_by_project(self) -> dict[str, dict[str, int]]:
        """Get task counts grouped by project_id and status."""
        ...

    async def reorder_tasks(self, project_id: str, status: str, from_position: int) -> int:
        """Reorder tasks when inserting at a position. Returns count updated."""
        ...


@runtime_checkable
class SettingsRepository(Protocol):
    """Repository for settings/credentials operations (archon_settings)."""

    async def get_all_settings(self) -> list[dict[str, Any]]:
        """Get all settings from the database."""
        ...

    async def get_setting(self, key: str) -> dict[str, Any] | None:
        """Get a single setting by key."""
        ...

    async def upsert_setting(self, key: str, value: str, **kwargs: Any) -> dict[str, Any]:
        """Create or update a setting."""
        ...

    async def delete_setting(self, key: str) -> bool:
        """Delete a setting. Returns True on success."""
        ...

    async def get_all_prompts(self) -> list[dict[str, Any]]:
        """Get all prompts from archon_prompts table."""
        ...


@runtime_checkable
class PageMetadataRepository(Protocol):
    """Repository for page metadata operations (archon_page_metadata / page_metadata)."""

    async def upsert_pages(self, pages: list[dict[str, Any]]) -> dict[str, str]:
        """
        Upsert page records and return url -> page_id mapping.

        Args:
            pages: List of page records with url, full_content, source_id, etc.

        Returns:
            Dictionary mapping url to page_id for FK references
        """
        ...

    async def update_chunk_count(self, page_id: str, chunk_count: int) -> None:
        """
        Update the chunk_count field for a page after chunking.

        Args:
            page_id: The UUID of the page to update
            chunk_count: Number of chunks created from this page
        """
        ...

    async def get_page_by_id(self, page_id: str, full_content: bool = False) -> dict[str, Any] | None:
        """
        Get a page by ID.

        Args:
            page_id: The UUID of the page
            full_content: If True, return all fields; if False, return only summary fields

        Returns:
            Page record with id, url, section_title, word_count, etc., or None if not found
        """
        ...

    async def get_page_by_url(self, url: str, full_content: bool = False) -> dict[str, Any] | None:
        """
        Get a page by URL.

        Args:
            url: The page URL
            full_content: If True, return all fields; if False, return only summary fields

        Returns:
            Page record with id, url, section_title, word_count, etc., or None if not found
        """
        ...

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
        ...
