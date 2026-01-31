"""
Repository factory - creates the correct repository implementation based on DATABASE_MODE.

Usage:
    from src.server.services.repositories.factory import get_repositories

    repos = get_repositories()
    sources = await repos.sources.list_sources()
    results = await repos.vector_search.search_documents(embedding, 10)
"""

from dataclasses import dataclass

from ...config.config import DatabaseMode, get_config
from .interfaces import (
    CodeExampleRepository,
    DocumentRepository,
    PageMetadataRepository,
    ProjectRepository,
    SettingsRepository,
    SourceRepository,
    TaskRepository,
    VectorSearchRepository,
)


@dataclass
class Repositories:
    """Container for all repository instances."""

    sources: SourceRepository
    documents: DocumentRepository
    code_examples: CodeExampleRepository
    vector_search: VectorSearchRepository
    projects: ProjectRepository
    tasks: TaskRepository
    settings: SettingsRepository
    page_metadata: PageMetadataRepository


_repositories: Repositories | None = None


def get_repositories() -> Repositories:
    """Get the repository container based on current DATABASE_MODE."""
    global _repositories

    if _repositories is not None:
        return _repositories

    config = get_config()
    mode = config.database_mode

    if mode == DatabaseMode.SUPABASE:
        _repositories = _create_supabase_repositories()
    elif mode == DatabaseMode.SURREALDB:
        _repositories = _create_surrealdb_repositories()
    elif mode == DatabaseMode.HYBRID:
        _repositories = _create_hybrid_repositories()
    else:
        raise ValueError(f"Unknown database mode: {mode}")

    return _repositories


def _create_supabase_repositories() -> Repositories:
    """Create Supabase-backed repository instances."""
    from .supabase import (
        SupabaseCodeExampleRepository,
        SupabaseDocumentRepository,
        SupabasePageMetadataRepository,
        SupabaseProjectRepository,
        SupabaseSettingsRepository,
        SupabaseSourceRepository,
        SupabaseTaskRepository,
        SupabaseVectorSearchRepository,
    )

    return Repositories(
        sources=SupabaseSourceRepository(),
        documents=SupabaseDocumentRepository(),
        code_examples=SupabaseCodeExampleRepository(),
        vector_search=SupabaseVectorSearchRepository(),
        projects=SupabaseProjectRepository(),
        tasks=SupabaseTaskRepository(),
        settings=SupabaseSettingsRepository(),
        page_metadata=SupabasePageMetadataRepository(),
    )


def _create_surrealdb_repositories() -> Repositories:
    """Create SurrealDB-backed repository instances."""
    from .surrealdb import (
        SurrealCodeExampleRepository,
        SurrealDocumentRepository,
        SurrealPageMetadataRepository,
        SurrealProjectRepository,
        SurrealSettingsRepository,
        SurrealSourceRepository,
        SurrealTaskRepository,
        SurrealVectorSearchRepository,
    )

    return Repositories(
        sources=SurrealSourceRepository(),
        documents=SurrealDocumentRepository(),
        code_examples=SurrealCodeExampleRepository(),
        vector_search=SurrealVectorSearchRepository(),
        projects=SurrealProjectRepository(),
        tasks=SurrealTaskRepository(),
        settings=SurrealSettingsRepository(),
        page_metadata=SurrealPageMetadataRepository(),
    )


def _create_hybrid_repositories() -> Repositories:
    """Create hybrid repositories (reads from SurrealDB, writes to both)."""
    raise NotImplementedError("Hybrid mode will be implemented in Phase 2")


def reset_repositories() -> None:
    """Reset the cached repositories (for testing)."""
    global _repositories
    _repositories = None
