# Archon SurrealDB Migration - Implementation Plan

**Document Version:** 1.0
**Date:** 2026-01-30
**Branch:** `feature/surrealdb-v2` (fresh from `main`)

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Architecture Overview](#2-architecture-overview)
3. [Phase 0: Foundation & Configuration](#3-phase-0-foundation--configuration)
4. [Phase 1: Repository Pattern & Abstractions](#4-phase-1-repository-pattern--abstractions)
5. [Phase 2: SurrealDB Implementation](#5-phase-2-surrealdb-implementation)
6. [Phase 3: Service Layer Refactor](#6-phase-3-service-layer-refactor)
7. [Phase 4: Logfire Deep Integration](#7-phase-4-logfire-deep-integration)
8. [Phase 5: PydanticAI Gateway](#8-phase-5-pydanticai-gateway)
9. [Phase 6: Migration Tooling](#9-phase-6-migration-tooling)
10. [Phase 7: Docker & Deployment](#10-phase-7-docker--deployment)
11. [Phase 8: Testing](#11-phase-8-testing)
12. [Appendix: File Inventory](#12-appendix-file-inventory)

---

## 1. Executive Summary

### Objective

Convert Archon from a Supabase-only database backend to a dual-backend system supporting both Supabase (PostgreSQL + pgvector) and SurrealDB, controlled by a `DATABASE_MODE` feature flag. Additionally, integrate Logfire observability throughout the stack and add PydanticAI Gateway support for multi-model LLM access.

### Key Constraints

- **Zero regression:** All existing Supabase functionality MUST continue working identically when `DATABASE_MODE=supabase`
- **Feature flag switching:** `DATABASE_MODE` env var controls backend: `supabase` (default) | `surrealdb` | `hybrid`
- **Fresh branch:** Start from `main`, referencing `feature/surrealdb` for patterns but not copying blindly
- **Alpha philosophy:** Fail fast and loud on errors; no graceful degradation that hides bugs

### Scope

| In Scope | Out of Scope |
|----------|-------------|
| Repository/adapter pattern for DB abstraction | Frontend changes (UI remains the same) |
| SurrealDB backend implementation | Authentication/auth changes |
| Feature flag for backend switching | Multi-tenancy |
| Logfire instrumentation (PydanticAI + SurrealDB) | Production deployment |
| PydanticAI Gateway support | Full GraphRAG implementation (Phase 2 item) |
| Migration tooling (Supabase -> SurrealDB) | SurrealDB Cloud deployment |
| Docker Compose for SurrealDB | - |
| Tests for both backends | - |

### Reference Material

- **Existing branch:** `feature/surrealdb` - Contains 659-line SurrealDB adapter, Docker Compose, migration services, and partial SurrealDB storage services. Reference for patterns but rewrite cleanly.
- **Video wisdom:** Migration took ~1.5 hours with AI, ~200 lines for DB client layer. Feature flags for switching. Logfire + PydanticAI instrumentation patterns.

---

## 2. Architecture Overview

### Current Architecture

```
Frontend (3737) --> Main Server (8181) --> Supabase (PostgreSQL + pgvector)
                    MCP Server (8051) --|
                    Agents (8052) ------|
```

All database access flows through `get_supabase_client()` which returns a Supabase `Client` object. Services call Supabase-specific methods directly:
- `client.table("archon_crawled_pages").insert(data).execute()`
- `client.rpc("match_archon_crawled_pages", params).execute()`
- `client.from_("archon_sources").select("*").eq("source_id", id).execute()`

### Target Architecture

```
Frontend (3737) --> Main Server (8181) --> DatabaseRepository (abstract)
                    MCP Server (8051) --|       |
                    Agents (8052) ------|       +--> SupabaseRepository (existing behavior)
                                               +--> SurrealDBRepository (new)
                                               +--> HybridRepository (dual-write)
```

The key insight: we do NOT create a generic database adapter. We create **domain-specific repository interfaces** that match Archon's actual operations. This keeps the abstraction thin and prevents leaky abstractions.

### Repository Hierarchy

```
DatabaseRepository (Protocol)                    # Abstract interface
    |
    +-- SourceRepository                         # archon_sources CRUD
    +-- DocumentRepository                       # archon_crawled_pages CRUD + vector search
    +-- CodeExampleRepository                    # archon_code_examples CRUD + vector search
    +-- ProjectRepository                        # archon_projects CRUD
    +-- TaskRepository                           # archon_tasks CRUD
    +-- SettingsRepository                       # archon_settings CRUD (credentials)
    +-- VectorSearchRepository                   # Vector similarity search abstraction
```

### Feature Flag Behavior

| `DATABASE_MODE` | Behavior |
|----------------|----------|
| `supabase` (default) | All operations go to Supabase. SurrealDB not initialized. **Current behavior preserved.** |
| `surrealdb` | All operations go to SurrealDB. Supabase not required. |
| `hybrid` | Reads from SurrealDB, writes to both. Supabase is source of truth for conflicts. |

---

## 3. Phase 0: Foundation & Configuration

**Goal:** Set up the branch, update configuration, and add new dependencies. No behavioral changes.

**Estimated Effort:** 1-2 hours

### 3.1 Branch Setup

```bash
git checkout main
git pull origin main
git checkout -b feature/surrealdb-v2
```

### 3.2 Configuration Updates

#### File: `python/src/server/config/config.py`

**Changes:**
- Add `DatabaseMode` enum
- Add `SurrealDBConfig` dataclass
- Add `database_mode` to `EnvironmentConfig`
- Make Supabase credentials optional when `DATABASE_MODE=surrealdb`
- Add auto-detection logic for database mode

```python
# New additions to config.py

from enum import Enum

class DatabaseMode(str, Enum):
    SUPABASE = "supabase"
    SURREALDB = "surrealdb"
    HYBRID = "hybrid"

@dataclass
class SurrealDBConfig:
    """Configuration for SurrealDB connection."""
    url: str = "ws://localhost:8000/rpc"
    namespace: str = "archon"
    database: str = "knowledge"
    username: str = "root"
    password: str = "root"

@dataclass
class EnvironmentConfig:
    """Configuration loaded from environment variables."""
    # Database mode
    database_mode: DatabaseMode = DatabaseMode.SUPABASE

    # Supabase config (optional when mode=surrealdb)
    supabase_url: str | None = None
    supabase_service_key: str | None = None

    # SurrealDB config (optional when mode=supabase)
    surrealdb: SurrealDBConfig | None = None

    # Existing fields
    port: int = 8181
    openai_api_key: str | None = None
    host: str = "0.0.0.0"
    transport: str = "sse"
```

**Key logic for `load_environment_config()`:**

```python
def load_environment_config() -> EnvironmentConfig:
    # Determine database mode
    mode_str = os.getenv("DATABASE_MODE", "").lower()

    if mode_str == "surrealdb":
        database_mode = DatabaseMode.SURREALDB
    elif mode_str == "hybrid":
        database_mode = DatabaseMode.HYBRID
    elif mode_str == "supabase" or mode_str == "":
        database_mode = DatabaseMode.SUPABASE
    else:
        raise ConfigurationError(f"Invalid DATABASE_MODE: {mode_str}. Must be: supabase, surrealdb, hybrid")

    # Auto-detect if not explicitly set
    if not mode_str:
        has_supabase = bool(os.getenv("SUPABASE_URL") and os.getenv("SUPABASE_SERVICE_KEY"))
        has_surreal = bool(os.getenv("SURREALDB_URL"))

        if has_supabase and has_surreal:
            database_mode = DatabaseMode.HYBRID
        elif has_surreal and not has_supabase:
            database_mode = DatabaseMode.SURREALDB
        else:
            database_mode = DatabaseMode.SUPABASE

    # Validate: Supabase required for supabase and hybrid modes
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_SERVICE_KEY")

    if database_mode in (DatabaseMode.SUPABASE, DatabaseMode.HYBRID):
        if not supabase_url:
            raise ConfigurationError("SUPABASE_URL required for supabase/hybrid mode")
        if not supabase_key:
            raise ConfigurationError("SUPABASE_SERVICE_KEY required for supabase/hybrid mode")
        validate_supabase_url(supabase_url)
        # ... existing validation ...

    # Load SurrealDB config if needed
    surrealdb_config = None
    if database_mode in (DatabaseMode.SURREALDB, DatabaseMode.HYBRID):
        surreal_url = os.getenv("SURREALDB_URL")
        if not surreal_url:
            raise ConfigurationError("SURREALDB_URL required for surrealdb/hybrid mode")

        surrealdb_config = SurrealDBConfig(
            url=surreal_url,
            namespace=os.getenv("SURREALDB_NAMESPACE", "archon"),
            database=os.getenv("SURREALDB_DATABASE", "knowledge"),
            username=os.getenv("SURREALDB_USER", "root"),
            password=os.getenv("SURREALDB_PASSWORD", "root"),
        )

    # ... build and return EnvironmentConfig ...
```

#### File: `python/src/server/config/surreal_config.py`

**Action:** DELETE this file. Configuration is consolidated into `config.py` via `SurrealDBConfig`.

### 3.3 Dependency Updates

#### File: `python/pyproject.toml`

Add `surrealdb` to the `server`, `mcp`, and `all` dependency groups:

```toml
# In [dependency-groups] server:
    "surrealdb>=0.3.0",
    "aiohttp>=3.9.0",  # Already likely present, ensure it's there

# In [dependency-groups] mcp:
    "surrealdb>=0.3.0",

# In [dependency-groups] all:
    "surrealdb>=0.3.0",
```

### 3.4 Environment Template Update

#### File: `.env.example`

Simplify and clean up. Remove the old scattered SurrealDB flags (`RAG_IMPLEMENTATION`, `ENABLE_DUAL_WRITE`, `USE_SURREALDB_ONLY`, `DISABLE_SUPABASE`). Replace with the single `DATABASE_MODE` flag. Keep the existing SurrealDB connection variables.

### Phase 0 Acceptance Criteria

- [ ] New branch `feature/surrealdb-v2` created from `main`
- [ ] `DatabaseMode` enum and `SurrealDBConfig` added to `config.py`
- [ ] Supabase credentials made optional when `DATABASE_MODE=surrealdb`
- [ ] `surrealdb` added to `pyproject.toml` dependencies
- [ ] `.env.example` updated with clean DATABASE_MODE documentation
- [ ] `surreal_config.py` deleted
- [ ] `uv sync` succeeds
- [ ] Existing tests still pass (no behavioral changes)

---

## 4. Phase 1: Repository Pattern & Abstractions

**Goal:** Define abstract repository interfaces that capture Archon's actual database operations. Wrap existing Supabase code behind these interfaces.

**Estimated Effort:** 4-6 hours

**Dependencies:** Phase 0

### 4.1 Directory Structure

Create the following directory:

```
python/src/server/services/repositories/
    __init__.py
    interfaces.py           # Abstract Protocol definitions
    factory.py              # Repository factory (uses DATABASE_MODE)
    supabase/
        __init__.py
        source_repo.py      # SupabaseSourceRepository
        document_repo.py    # SupabaseDocumentRepository
        code_example_repo.py # SupabaseCodeExampleRepository
        project_repo.py     # SupabaseProjectRepository
        task_repo.py        # SupabaseTaskRepository
        settings_repo.py    # SupabaseSettingsRepository
        vector_search_repo.py # SupabaseVectorSearchRepository
    surrealdb/
        __init__.py
        # (Created in Phase 2)
```

### 4.2 Interface Definitions

#### File: `python/src/server/services/repositories/interfaces.py`

Define Protocol classes (Python 3.12+ Protocols, not ABCs) for each repository. These are the contracts that both Supabase and SurrealDB implementations must fulfill.

```python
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

    async def upsert_setting(self, key: str, value: str, **kwargs) -> dict[str, Any]:
        """Create or update a setting."""
        ...

    async def delete_setting(self, key: str) -> bool:
        """Delete a setting. Returns True on success."""
        ...
```

### 4.3 Repository Factory

#### File: `python/src/server/services/repositories/factory.py`

```python
"""
Repository factory - creates the correct repository implementation based on DATABASE_MODE.

Usage:
    from services.repositories.factory import get_repositories

    repos = get_repositories()
    sources = await repos.sources.list_sources()
    results = await repos.vector_search.search_documents(embedding, 10)
"""

from dataclasses import dataclass
from functools import lru_cache

from ...config.config import DatabaseMode, get_config
from .interfaces import (
    CodeExampleRepository,
    DocumentRepository,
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
    )


def _create_surrealdb_repositories() -> Repositories:
    """Create SurrealDB-backed repository instances."""
    from .surrealdb import (
        SurrealCodeExampleRepository,
        SurrealDocumentRepository,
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
    )


def _create_hybrid_repositories() -> Repositories:
    """Create hybrid repositories (reads from SurrealDB, writes to both)."""
    # For hybrid mode, we compose: write to both, read from SurrealDB
    # Implementation in Phase 2
    raise NotImplementedError("Hybrid mode will be implemented in Phase 2")


def reset_repositories():
    """Reset the cached repositories (for testing)."""
    global _repositories
    _repositories = None
```

### 4.4 Supabase Repository Implementations

The Supabase repositories wrap the existing Supabase client calls with zero behavioral changes. This is a **mechanical refactor** -- extract existing code into the repository methods.

#### File: `python/src/server/services/repositories/supabase/source_repo.py`

This wraps the existing code from `knowledge_item_service.py` and `source_management_service.py`.

```python
"""Supabase implementation of SourceRepository."""

from typing import Any

from ....config.logfire_config import get_logger
from ...client_manager import get_supabase_client
from ..interfaces import SourceRepository

logger = get_logger(__name__)


class SupabaseSourceRepository:
    """Supabase-backed source repository."""

    def __init__(self):
        self._client = None

    @property
    def client(self):
        if self._client is None:
            self._client = get_supabase_client()
        return self._client

    async def create_source(self, source_data: dict[str, Any]) -> dict[str, Any]:
        response = self.client.table("archon_sources").upsert(source_data).execute()
        if response.data:
            return response.data[0]
        raise ValueError("Failed to create source - database returned no data")

    async def get_source(self, source_id: str) -> dict[str, Any] | None:
        response = (
            self.client.from_("archon_sources")
            .select("*")
            .eq("source_id", source_id)
            .execute()
        )
        return response.data[0] if response.data else None

    # ... etc, extracting from KnowledgeItemService and source_management_service
```

**Pattern for ALL Supabase repositories:** Each repository class:
1. Lazy-initializes `get_supabase_client()` on first access
2. Wraps existing Supabase client calls
3. Returns clean Python dicts (no Supabase response objects leaking)
4. Preserves exact same behavior as current code

#### Files to Create:

| File | Wraps Code From |
|------|----------------|
| `supabase/source_repo.py` | `knowledge_item_service.py`, `source_management_service.py` |
| `supabase/document_repo.py` | `document_storage_service.py` (storage parts only) |
| `supabase/code_example_repo.py` | `code_storage_service.py` (storage parts only) |
| `supabase/vector_search_repo.py` | `base_search_strategy.py`, `hybrid_search_strategy.py` |
| `supabase/project_repo.py` | `project_service.py` |
| `supabase/task_repo.py` | `task_service.py` |
| `supabase/settings_repo.py` | `credential_service.py` (DB operations only) |

#### Critical Implementation Note: Embedding Column Selection

The current code handles multiple embedding dimensions (768, 1024, 1536, 3072) with separate columns in Supabase. This logic MUST be preserved in `SupabaseDocumentRepository.store_documents()` and `SupabaseCodeExampleRepository.store_code_examples()`. The repository should accept a generic `embedding` field and internally map it to the correct column based on dimension.

```python
def _get_embedding_column(self, embedding: list[float]) -> str:
    """Map embedding dimension to Supabase column name."""
    dim = len(embedding)
    column_map = {768: "embedding_768", 1024: "embedding_1024", 1536: "embedding_1536", 3072: "embedding_3072"}
    if dim not in column_map:
        logger.warning(f"Unsupported embedding dimension {dim}, using embedding_1536")
        return "embedding_1536"
    return column_map[dim]
```

#### Critical Implementation Note: RPC Functions

The Supabase vector search uses PostgreSQL RPC functions:
- `match_archon_crawled_pages` - vector similarity search
- `match_archon_code_examples` - vector similarity search
- `hybrid_search_archon_crawled_pages` - hybrid vector + text search
- `hybrid_search_archon_code_examples` - hybrid vector + text search

These are called via `client.rpc(function_name, params).execute()`. The `SupabaseVectorSearchRepository` preserves this exact behavior.

### Phase 1 Acceptance Criteria

- [ ] All Protocol interfaces defined in `interfaces.py`
- [ ] All 7 Supabase repository implementations created
- [ ] `RepositoryFactory` returns correct implementations based on `DATABASE_MODE`
- [ ] No existing service code changed yet (repositories exist alongside current code)
- [ ] All existing tests still pass

---

## 5. Phase 2: SurrealDB Implementation

**Goal:** Implement the SurrealDB-backed repositories that match the same interfaces.

**Estimated Effort:** 6-8 hours

**Dependencies:** Phase 1

### 5.1 SurrealDB Client Manager

#### File: `python/src/server/services/repositories/surrealdb/client.py`

A lightweight SurrealDB connection manager. **Reference** the existing `surrealdb_adapter.py` for HTTP-based query patterns but use the official `surrealdb` Python SDK with async WebSocket connections.

```python
"""
SurrealDB client connection manager.

Uses the official surrealdb Python SDK with async WebSocket connections.
Provides a shared connection pool for all SurrealDB repository implementations.
"""

import asyncio
from typing import Any

from surrealdb import Surreal

from .....config.config import get_config
from .....config.logfire_config import get_logger

logger = get_logger(__name__)

# Module-level connection singleton
_surreal_client: Surreal | None = None
_connection_lock = asyncio.Lock()


async def get_surreal_client() -> Surreal:
    """Get the shared SurrealDB client, initializing if needed."""
    global _surreal_client

    if _surreal_client is not None:
        return _surreal_client

    async with _connection_lock:
        # Double-check after acquiring lock
        if _surreal_client is not None:
            return _surreal_client

        config = get_config()
        if config.surrealdb is None:
            raise ValueError("SurrealDB configuration not available")

        sc = config.surrealdb

        client = Surreal(sc.url)
        await client.connect()
        await client.signin({"user": sc.username, "pass": sc.password})
        await client.use(sc.namespace, sc.database)

        logger.info(f"Connected to SurrealDB at {sc.url} ({sc.namespace}/{sc.database})")
        _surreal_client = client
        return client


async def close_surreal_client():
    """Close the SurrealDB connection (call during app shutdown)."""
    global _surreal_client
    if _surreal_client is not None:
        await _surreal_client.close()
        _surreal_client = None
        logger.info("SurrealDB connection closed")


async def health_check() -> dict[str, Any]:
    """Check SurrealDB connection health."""
    try:
        client = await get_surreal_client()
        result = await client.query("INFO FOR DB")
        return {"status": "healthy", "backend": "surrealdb", "info": result}
    except Exception as e:
        return {"status": "unhealthy", "error": str(e)}
```

### 5.2 SurrealDB Repository Implementations

Create the following files. Each implements the corresponding Protocol from `interfaces.py`.

#### Directory: `python/src/server/services/repositories/surrealdb/`

```
surrealdb/
    __init__.py
    client.py              # Connection manager (above)
    source_repo.py         # SurrealSourceRepository
    document_repo.py       # SurrealDocumentRepository
    code_example_repo.py   # SurrealCodeExampleRepository
    vector_search_repo.py  # SurrealVectorSearchRepository
    project_repo.py        # SurrealProjectRepository
    task_repo.py           # SurrealTaskRepository
    settings_repo.py       # SurrealSettingsRepository
    schema.py              # Schema setup (inline, no external files)
```

#### SurrealDB Table Mapping

| Supabase Table | SurrealDB Table | Notes |
|---------------|----------------|-------|
| `archon_sources` | `source` | Drop `archon_` prefix per SurrealDB convention |
| `archon_crawled_pages` | `document` | Single `embedding` field (not per-dimension columns) |
| `archon_code_examples` | `code_example` | Single `embedding` field |
| `archon_projects` | `project` | |
| `archon_tasks` | `task` | `project` field is a record link, not FK string |
| `archon_settings` | `setting` | |
| `archon_project_sources` | Graph relation: `project->links_to->source` | SurrealDB native graph |

#### SurrealDB Vector Search Implementation

Key difference from Supabase: SurrealDB uses `vector::similarity::cosine()` function directly in queries, with optional HNSW index for performance.

```python
# In SurrealVectorSearchRepository:

async def search_documents(
    self,
    query_embedding: list[float],
    match_count: int = 10,
    filter_metadata: dict[str, Any] | None = None,
    source_filter: str | None = None,
) -> list[dict[str, Any]]:
    client = await get_surreal_client()

    # Build WHERE clause
    where_parts = ["embedding IS NOT NONE"]
    if source_filter:
        where_parts.append(f"source = source:{source_filter}")

    where_clause = " AND ".join(where_parts)

    query = f"""
    SELECT *,
           vector::similarity::cosine(embedding, $embedding) AS similarity
    FROM document
    WHERE {where_clause}
    ORDER BY similarity DESC
    LIMIT {match_count};
    """

    result = await client.query(query, {"embedding": query_embedding})

    # Normalize results to match expected format
    documents = []
    for row in result[0]["result"]:
        documents.append({
            "id": str(row["id"]),
            "url": row["url"],
            "chunk_number": row["chunk_number"],
            "content": row["content"],
            "metadata": row.get("metadata", {}),
            "source_id": str(row.get("source", "")),
            "similarity": row["similarity"],
        })

    return documents
```

#### SurrealDB Hybrid Search Implementation

SurrealDB doesn't have built-in `ts_vector` like PostgreSQL. For hybrid search, we combine:
1. Vector similarity search (cosine)
2. SurrealQL string matching (`content CONTAINS $query` or regex matching)

```python
async def search_documents_hybrid(
    self,
    query: str,
    query_embedding: list[float],
    match_count: int = 10,
    filter_metadata: dict[str, Any] | None = None,
    source_filter: str | None = None,
) -> list[dict[str, Any]]:
    client = await get_surreal_client()

    # Strategy: Run both searches and merge results
    # 1. Vector search
    vector_query = """
    SELECT *,
           vector::similarity::cosine(embedding, $embedding) AS similarity,
           'vector' AS match_type
    FROM document
    WHERE embedding IS NOT NONE
    ORDER BY similarity DESC
    LIMIT $limit;
    """

    # 2. Keyword search (SurrealDB string contains)
    # Split query into keywords for broader matching
    keyword_query = """
    SELECT *,
           0.5 AS similarity,
           'keyword' AS match_type
    FROM document
    WHERE string::lowercase(content) CONTAINS string::lowercase($query)
    LIMIT $limit;
    """

    vector_results = await client.query(vector_query, {
        "embedding": query_embedding, "limit": match_count
    })
    keyword_results = await client.query(keyword_query, {
        "query": query, "limit": match_count
    })

    # Merge and deduplicate (prefer vector results for duplicates)
    seen_ids = set()
    merged = []

    for row in (vector_results[0].get("result", []) + keyword_results[0].get("result", [])):
        row_id = str(row["id"])
        if row_id not in seen_ids:
            seen_ids.add(row_id)
            merged.append(self._normalize_document_result(row))

    # Sort by similarity and limit
    merged.sort(key=lambda x: x["similarity"], reverse=True)
    return merged[:match_count]
```

#### SurrealDB Schema Setup

#### File: `python/src/server/services/repositories/surrealdb/schema.py`

**Reference** the existing `migration/surreal_setup.py` but clean up and modernize. Key additions:
- HNSW vector index definition
- Proper record link types for projects/tasks
- Graph relation tables (similar_to, references, etc.)

```python
"""SurrealDB schema definition for Archon."""

SCHEMA_QUERIES = [
    # ============ Sources ============
    "DEFINE TABLE source SCHEMAFULL",
    """
    DEFINE FIELD source_id ON source TYPE string;
    DEFINE FIELD title ON source TYPE option<string>;
    DEFINE FIELD summary ON source TYPE option<string>;
    DEFINE FIELD source_url ON source TYPE option<string>;
    DEFINE FIELD source_display_name ON source TYPE option<string>;
    DEFINE FIELD total_word_count ON source TYPE number DEFAULT 0;
    DEFINE FIELD metadata ON source TYPE option<object>;
    DEFINE FIELD created_at ON source VALUE time::now() READONLY;
    DEFINE FIELD updated_at ON source VALUE time::now();
    """,
    "DEFINE INDEX idx_source_id ON source FIELDS source_id UNIQUE",

    # ============ Documents ============
    "DEFINE TABLE document SCHEMAFULL",
    """
    DEFINE FIELD url ON document TYPE string;
    DEFINE FIELD chunk_number ON document TYPE number DEFAULT 0;
    DEFINE FIELD content ON document TYPE string;
    DEFINE FIELD embedding ON document TYPE option<array<float>>;
    DEFINE FIELD embedding_dimension ON document TYPE option<number>;
    DEFINE FIELD embedding_model ON document TYPE option<string>;
    DEFINE FIELD llm_chat_model ON document TYPE option<string>;
    DEFINE FIELD metadata ON document TYPE option<object>;
    DEFINE FIELD source_id ON document TYPE string;
    DEFINE FIELD created_at ON document VALUE time::now() READONLY;
    DEFINE FIELD updated_at ON document VALUE time::now();
    """,
    "DEFINE INDEX idx_doc_url ON document FIELDS url",
    "DEFINE INDEX idx_doc_source ON document FIELDS source_id",
    # HNSW vector index for cosine similarity search
    "DEFINE INDEX hnsw_doc_embedding ON document FIELDS embedding HNSW DIMENSION 1536 DIST COSINE TYPE F32",

    # ============ Code Examples ============
    "DEFINE TABLE code_example SCHEMAFULL",
    """
    DEFINE FIELD url ON code_example TYPE string;
    DEFINE FIELD chunk_number ON code_example TYPE number DEFAULT 0;
    DEFINE FIELD content ON code_example TYPE string;
    DEFINE FIELD summary ON code_example TYPE option<string>;
    DEFINE FIELD language ON code_example TYPE option<string>;
    DEFINE FIELD embedding ON code_example TYPE option<array<float>>;
    DEFINE FIELD embedding_dimension ON code_example TYPE option<number>;
    DEFINE FIELD embedding_model ON code_example TYPE option<string>;
    DEFINE FIELD llm_chat_model ON code_example TYPE option<string>;
    DEFINE FIELD metadata ON code_example TYPE option<object>;
    DEFINE FIELD source_id ON code_example TYPE string;
    DEFINE FIELD created_at ON code_example VALUE time::now() READONLY;
    """,
    "DEFINE INDEX idx_code_url ON code_example FIELDS url",
    "DEFINE INDEX idx_code_source ON code_example FIELDS source_id",
    "DEFINE INDEX hnsw_code_embedding ON code_example FIELDS embedding HNSW DIMENSION 1536 DIST COSINE TYPE F32",

    # ============ Projects ============
    "DEFINE TABLE project SCHEMAFULL",
    """
    DEFINE FIELD title ON project TYPE string;
    DEFINE FIELD description ON project TYPE option<string>;
    DEFINE FIELD github_repo ON project TYPE option<string>;
    DEFINE FIELD pinned ON project TYPE bool DEFAULT false;
    DEFINE FIELD docs ON project TYPE option<array>;
    DEFINE FIELD features ON project TYPE option<array>;
    DEFINE FIELD data ON project TYPE option<array>;
    DEFINE FIELD prd ON project TYPE option<object>;
    DEFINE FIELD created_at ON project VALUE time::now() READONLY;
    DEFINE FIELD updated_at ON project VALUE time::now();
    """,

    # ============ Tasks ============
    "DEFINE TABLE task SCHEMAFULL",
    """
    DEFINE FIELD project_id ON task TYPE string;
    DEFINE FIELD parent_task_id ON task TYPE option<string>;
    DEFINE FIELD title ON task TYPE string;
    DEFINE FIELD description ON task TYPE option<string>;
    DEFINE FIELD status ON task TYPE string DEFAULT 'todo';
    DEFINE FIELD assignee ON task TYPE string DEFAULT 'User';
    DEFINE FIELD task_order ON task TYPE number DEFAULT 0;
    DEFINE FIELD priority ON task TYPE string DEFAULT 'medium';
    DEFINE FIELD feature ON task TYPE option<string>;
    DEFINE FIELD sources ON task TYPE option<array>;
    DEFINE FIELD code_examples ON task TYPE option<array>;
    DEFINE FIELD archived ON task TYPE option<bool>;
    DEFINE FIELD archived_at ON task TYPE option<string>;
    DEFINE FIELD archived_by ON task TYPE option<string>;
    DEFINE FIELD created_at ON task VALUE time::now() READONLY;
    DEFINE FIELD updated_at ON task VALUE time::now();
    """,
    "DEFINE INDEX idx_task_project ON task FIELDS project_id",
    "DEFINE INDEX idx_task_status ON task FIELDS status",

    # ============ Settings ============
    "DEFINE TABLE setting SCHEMAFULL",
    """
    DEFINE FIELD key ON setting TYPE string;
    DEFINE FIELD value ON setting TYPE option<string>;
    DEFINE FIELD encrypted_value ON setting TYPE option<string>;
    DEFINE FIELD is_encrypted ON setting TYPE bool DEFAULT false;
    DEFINE FIELD category ON setting TYPE option<string>;
    DEFINE FIELD description ON setting TYPE option<string>;
    DEFINE FIELD updated_at ON setting VALUE time::now();
    """,
    "DEFINE INDEX idx_setting_key ON setting FIELDS key UNIQUE",
    "DEFINE INDEX idx_setting_category ON setting FIELDS category",

    # ============ Graph Relations ============
    # Project <-> Source linking (replaces archon_project_sources join table)
    "DEFINE TABLE links_to TYPE RELATION IN project OUT source",
    """
    DEFINE FIELD notes ON links_to TYPE option<string>;
    DEFINE FIELD linked_at ON links_to VALUE time::now() READONLY;
    """,

    # Document similarity graph
    "DEFINE TABLE similar_to TYPE RELATION IN document OUT document",
    """
    DEFINE FIELD similarity_score ON similar_to TYPE float;
    DEFINE FIELD created_at ON similar_to VALUE time::now() READONLY;
    """,

    # Document references
    "DEFINE TABLE references TYPE RELATION IN document OUT document",
    """
    DEFINE FIELD reference_type ON references TYPE option<string>;
    DEFINE FIELD confidence ON references TYPE float DEFAULT 1.0;
    DEFINE FIELD created_at ON references VALUE time::now() READONLY;
    """,

    # Task dependencies
    "DEFINE TABLE depends_on TYPE RELATION IN task OUT task",
    """
    DEFINE FIELD dependency_type ON depends_on TYPE string DEFAULT 'blocks';
    DEFINE FIELD created_at ON depends_on VALUE time::now() READONLY;
    """,
]


async def setup_schema(client) -> None:
    """Execute all schema queries to set up the SurrealDB database."""
    from .....config.logfire_config import get_logger
    logger = get_logger(__name__)

    for query in SCHEMA_QUERIES:
        try:
            await client.query(query)
        except Exception as e:
            # Schema definitions are idempotent - log and continue
            logger.debug(f"Schema query note: {e} (query: {query[:60]}...)")

    logger.info("SurrealDB schema setup complete")
```

### 5.3 Key SurrealDB Design Decisions

#### Embedding Storage

SurrealDB stores embeddings in a single `embedding` field as `array<float>`. Unlike Supabase which has separate columns per dimension (`embedding_768`, `embedding_1024`, etc.), SurrealDB handles this with a single field plus an `embedding_dimension` metadata field. The HNSW index is defined for the default dimension (1536) -- if the user changes embedding model, the index can be recreated.

#### ID Handling

SurrealDB uses compound IDs like `document:abc123`. The repositories MUST normalize IDs:
- Strip table prefix when returning to callers (return `abc123`, not `document:abc123`)
- Add table prefix when querying (accept `abc123`, query `document:abc123`)
- Use `uuid()` for auto-generated IDs

#### Record Links vs Foreign Keys

Where Supabase uses string `project_id` columns, SurrealDB can use native record links. However, for maximum compatibility with the service layer (which passes string IDs), the SurrealDB repos store IDs as strings rather than record links. This keeps the interface clean.

### Phase 2 Acceptance Criteria

- [ ] SurrealDB client manager with connection pooling
- [ ] All 7 SurrealDB repository implementations
- [ ] Schema setup script that creates all tables and indices
- [ ] Vector search with `vector::similarity::cosine()`
- [ ] Hybrid search combining vector + keyword
- [ ] Graph relation support (links_to, similar_to)
- [ ] Repository factory returns SurrealDB repos when `DATABASE_MODE=surrealdb`
- [ ] Integration test connecting to a local SurrealDB instance

---

## 6. Phase 3: Service Layer Refactor

**Goal:** Migrate existing services from direct Supabase client usage to repository interfaces.

**Estimated Effort:** 6-8 hours

**Dependencies:** Phase 1 (Supabase repos must exist first)

### 6.1 Refactoring Strategy

**CRITICAL:** This phase MUST be done incrementally, one service at a time, with tests passing between each change.

The pattern for each service:

**Before:**
```python
class MyService:
    def __init__(self, supabase_client=None):
        self.supabase_client = supabase_client or get_supabase_client()

    async def do_thing(self):
        result = self.supabase_client.table("archon_sources").select("*").execute()
```

**After:**
```python
class MyService:
    def __init__(self, repos: Repositories | None = None):
        self.repos = repos or get_repositories()

    async def do_thing(self):
        result = await self.repos.sources.list_sources()
```

### 6.2 Service Migration Order

Migrate in dependency order (leaf nodes first):

1. **`client_manager.py`** -- Add `get_database_client()` that returns appropriate client. Existing `get_supabase_client()` stays for backward compat.

2. **`knowledge_item_service.py`** -- Uses `SourceRepository`, `DocumentRepository`, `CodeExampleRepository`
   - `list_items()` -> `repos.sources.list_sources()` + `repos.documents.count_documents_by_source()` + `repos.code_examples.count_code_examples_by_source()`
   - `get_item()` -> `repos.sources.get_source()`
   - `update_item()` -> `repos.sources.update_source()`
   - `get_available_sources()` -> `repos.sources.get_all_sources()`

3. **`knowledge_summary_service.py`** -- Uses `SourceRepository`

4. **`source_management_service.py`** -- Uses `SourceRepository`
   - `update_source_info()` -> `repos.sources.update_source()`

5. **`base_search_strategy.py`** -- Uses `VectorSearchRepository`
   - `vector_search()` -> `repos.vector_search.search_documents()` or `search_code_examples()`

6. **`hybrid_search_strategy.py`** -- Uses `VectorSearchRepository`
   - `search_documents_hybrid()` -> `repos.vector_search.search_documents_hybrid()`
   - `search_code_examples_hybrid()` -> `repos.vector_search.search_code_examples_hybrid()`

7. **`rag_service.py`** -- Updated to use repositories for strategy initialization

8. **`document_storage_service.py`** -- Uses `DocumentRepository`
   - `add_documents_to_supabase()` renamed to `add_documents()` (backend-agnostic name)
   - Embedding creation stays the same (it's not DB-specific)
   - Only the final insert/delete operations route through the repository
   - **This is the most complex refactor** -- the embedding column selection, batch processing, and retry logic all stay in the service; only the actual DB calls move to the repo.

9. **`code_storage_service.py`** -- Uses `CodeExampleRepository`
   - Same pattern as document storage: code extraction and LLM summary generation stay in the service; DB calls route through repo.

10. **`project_service.py`** -- Uses `ProjectRepository`

11. **`task_service.py`** -- Uses `TaskRepository`

12. **`credential_service.py`** -- Uses `SettingsRepository`
    - **Most sensitive refactor.** The credential service handles encryption/decryption. Only the raw DB read/write operations move to the repo. All encryption logic stays in the service.

### 6.3 Detailed Service Refactors

#### `document_storage_service.py` Refactor

The function `add_documents_to_supabase()` is renamed to `add_documents()`. The key change:

**Before (lines 103, 437, 495):**
```python
client.table("archon_crawled_pages").delete().in_("url", batch_urls).execute()
client.table("archon_crawled_pages").insert(batch_data).execute()
client.table("archon_crawled_pages").insert(record).execute()
```

**After:**
```python
await repos.documents.delete_documents_by_urls(batch_urls)
await repos.documents.store_documents(batch_data)
```

The embedding creation, contextual embedding, batch processing, progress callbacks, retry logic -- all of that stays in the service. Only the 3 database calls change.

#### `credential_service.py` Refactor

The `CredentialService` class currently creates its own Supabase client internally. Refactor to accept a `SettingsRepository`:

```python
class CredentialService:
    def __init__(self):
        self._repo: SettingsRepository | None = None
        # ... existing fields ...

    @property
    def repo(self) -> SettingsRepository:
        if self._repo is None:
            from .repositories.factory import get_repositories
            self._repo = get_repositories().settings
        return self._repo

    async def _load_all_credentials(self) -> list[dict[str, Any]]:
        return await self.repo.get_all_settings()

    async def _save_credential(self, key: str, value: str, **kwargs) -> dict[str, Any]:
        return await self.repo.upsert_setting(key, value, **kwargs)
```

### 6.4 Backward Compatibility Layer

#### File: `python/src/server/utils/__init__.py`

`get_supabase_client()` remains available but is marked with a deprecation comment. Services that haven't been migrated yet can still use it. Once all services are migrated, `get_supabase_client()` moves to only being used inside `SupabaseRepository` implementations.

### Phase 3 Acceptance Criteria

- [ ] All 12 services migrated to use repositories
- [ ] `add_documents_to_supabase()` renamed to `add_documents()` (backend-agnostic)
- [ ] `add_code_examples_to_supabase()` renamed to `add_code_examples()` (backend-agnostic)
- [ ] No service imports `get_supabase_client()` directly (except through repos)
- [ ] `DATABASE_MODE=supabase` produces identical behavior to current main branch
- [ ] All existing tests still pass
- [ ] No Supabase-specific references in service layer (only in repository implementations)

---

## 7. Phase 4: Logfire Deep Integration

**Goal:** Add comprehensive Logfire observability for SurrealDB operations, PydanticAI agent calls, and the repository layer.

**Estimated Effort:** 2-3 hours

**Dependencies:** Phase 2 (SurrealDB repos must exist)

### 7.1 Current State

The codebase already has a solid Logfire foundation in `logfire_config.py`:
- `setup_logfire()` configures Logfire with token/environment
- `safe_span()`, `safe_set_attribute()` for safe instrumentation
- Pre-configured component loggers (`api_logger`, `rag_logger`, etc.)

### 7.2 New Instrumentation

#### File: `python/src/server/config/logfire_config.py`

Add SurrealDB and PydanticAI instrumentation in `setup_logfire()`:

```python
def setup_logfire(
    token: str | None = None, environment: str = "development", service_name: str = "archon-server"
) -> None:
    # ... existing Logfire setup ...

    if _logfire_enabled:
        # Instrument PydanticAI (for agent call tracing)
        try:
            logfire.instrument_pydantic_ai()
            logging.info("Logfire: PydanticAI instrumentation enabled")
        except Exception as e:
            logging.debug(f"PydanticAI instrumentation skipped: {e}")

        # Instrument SurrealDB (for query tracing)
        try:
            logfire.instrument_surrealdb()
            logging.info("Logfire: SurrealDB instrumentation enabled")
        except Exception as e:
            logging.debug(f"SurrealDB instrumentation skipped: {e}")

        # Instrument httpx (for API call tracing)
        try:
            logfire.instrument_httpx()
            logging.info("Logfire: httpx instrumentation enabled")
        except Exception as e:
            logging.debug(f"httpx instrumentation skipped: {e}")
```

#### Repository Layer Instrumentation

Add `safe_span()` to all repository methods for operation-level tracing:

```python
# In every repository method:
async def search_documents(self, query_embedding, match_count, ...):
    with safe_span("repo.vector_search.search_documents",
                   backend="surrealdb", match_count=match_count) as span:
        try:
            results = await self._do_search(...)
            span.set_attribute("results_count", len(results))
            return results
        except Exception as e:
            span.set_attribute("error", str(e))
            raise
```

### 7.3 New Logger

Add to `logfire_config.py`:

```python
surreal_logger = get_logger("surrealdb")
repo_logger = get_logger("repository")
```

### Phase 4 Acceptance Criteria

- [ ] `logfire.instrument_pydantic_ai()` called during startup (when Logfire enabled)
- [ ] `logfire.instrument_surrealdb()` called during startup (when Logfire enabled)
- [ ] All repository methods wrapped with `safe_span()`
- [ ] SurrealDB queries visible in Logfire traces
- [ ] PydanticAI agent calls visible in Logfire traces

---

## 8. Phase 5: PydanticAI Gateway

**Goal:** Add support for PydanticAI Gateway as an LLM provider, enabling single API key access to multiple model providers with cost controls.

**Estimated Effort:** 2-3 hours

**Dependencies:** Phase 0 (config changes)

### 8.1 Overview

PydanticAI Gateway provides:
- Single API key for all LLM providers (OpenAI, Anthropic, Google, etc.)
- Cost control at API key level
- Model format: `gateway/<api_format>:<model_name>`
- Self-hostable (AGPL-3.0)

### 8.2 Implementation

#### File: `python/src/server/services/llm_provider_service.py`

Add `gateway` as a supported provider in the LLM provider service:

```python
# Add to provider configuration:

GATEWAY_PROVIDER_CONFIG = {
    "name": "gateway",
    "display_name": "PydanticAI Gateway",
    "base_url_env": "PYDANTIC_GATEWAY_URL",  # e.g., https://gateway.pydantic.dev
    "api_key_env": "PYDANTIC_GATEWAY_API_KEY",
    "model_format": "gateway/{api_format}:{model_name}",
    "supported_formats": ["openai", "anthropic", "google"],
}
```

The gateway acts as a proxy, so the OpenAI SDK client (`AsyncOpenAI`) is used with a different base URL:

```python
async def _create_gateway_client():
    """Create an OpenAI-compatible client pointing to PydanticAI Gateway."""
    from openai import AsyncOpenAI

    gateway_url = os.getenv("PYDANTIC_GATEWAY_URL", "https://gateway.pydantic.dev")
    gateway_key = os.getenv("PYDANTIC_GATEWAY_API_KEY", "")

    if not gateway_key:
        raise ValueError("PYDANTIC_GATEWAY_API_KEY required for gateway provider")

    return AsyncOpenAI(
        base_url=f"{gateway_url}/v1",
        api_key=gateway_key,
    )
```

#### File: `.env.example`

Add gateway configuration:

```bash
# ==============================================================================
# PYDANTIC AI GATEWAY (Optional - single API key for all LLM providers)
# ==============================================================================
# Self-host: https://github.com/pydantic/pydantic-ai-gateway
# Cloud: https://gateway.pydantic.dev
PYDANTIC_GATEWAY_URL=
PYDANTIC_GATEWAY_API_KEY=
```

### Phase 5 Acceptance Criteria

- [ ] Gateway provider added to LLM provider service
- [ ] Gateway base URL and API key configurable via env vars
- [ ] Model format `gateway/openai:gpt-4o-mini` works for chat completions
- [ ] Gateway provider selectable in Settings UI (via existing provider mechanism)

---

## 9. Phase 6: Migration Tooling

**Goal:** Create tools to migrate data from Supabase to SurrealDB and to set up the SurrealDB schema.

**Estimated Effort:** 3-4 hours

**Dependencies:** Phase 2 (SurrealDB repos)

### 9.1 Schema Setup Tool

#### File: `python/src/server/services/migration/surreal_setup.py`

**Rewrite** the existing file. Use the schema from `repositories/surrealdb/schema.py` instead of duplicating.

```python
"""
SurrealDB schema setup tool.

Usage:
    python -m src.server.services.migration.surreal_setup

Or via Docker Compose migration service.
"""

import asyncio
import sys

from ...config.logfire_config import get_logger
from ..repositories.surrealdb.client import get_surreal_client, close_surreal_client
from ..repositories.surrealdb.schema import setup_schema

logger = get_logger(__name__)


async def main():
    """Set up SurrealDB schema."""
    logger.info("Starting SurrealDB schema setup...")

    client = await get_surreal_client()
    await setup_schema(client)

    # Verify
    result = await client.query("INFO FOR DB")
    logger.info(f"Schema setup complete. DB info: {result}")

    await close_surreal_client()
    logger.info("Done.")


if __name__ == "__main__":
    asyncio.run(main())
```

### 9.2 Data Migration Tool

#### File: `python/src/server/services/migration/postgres_to_surreal.py`

**Rewrite** the existing file. Migrates data from Supabase to SurrealDB.

```python
"""
Data migration tool: Supabase (PostgreSQL) -> SurrealDB.

Migrates all Archon data from Supabase to SurrealDB while preserving:
- All source metadata
- Document chunks with embeddings
- Code examples with embeddings
- Projects and tasks
- Settings/credentials

Usage:
    # Ensure both SUPABASE_* and SURREALDB_* env vars are set
    python -m src.server.services.migration.postgres_to_surreal
"""

import asyncio
from typing import Any

from ...config.logfire_config import get_logger
from ..client_manager import get_supabase_client
from ..repositories.surrealdb.client import get_surreal_client, close_surreal_client

logger = get_logger(__name__)


async def migrate_table(
    supabase_client,
    surreal_client,
    supabase_table: str,
    surreal_table: str,
    transform_fn=None,
    batch_size: int = 100,
) -> int:
    """
    Migrate a single table from Supabase to SurrealDB.

    Args:
        supabase_client: Supabase client
        surreal_client: SurrealDB client
        supabase_table: Source table name in Supabase
        surreal_table: Target table name in SurrealDB
        transform_fn: Optional function to transform records
        batch_size: Records per batch

    Returns:
        Number of records migrated
    """
    total_migrated = 0
    offset = 0

    while True:
        # Fetch batch from Supabase
        response = (
            supabase_client.table(supabase_table)
            .select("*")
            .range(offset, offset + batch_size - 1)
            .execute()
        )

        if not response.data:
            break

        records = response.data

        for record in records:
            # Transform if needed
            if transform_fn:
                record = transform_fn(record)

            # Remove Supabase-specific fields
            record.pop("id", None)  # SurrealDB generates its own IDs

            # Create in SurrealDB
            try:
                await surreal_client.create(surreal_table, record)
                total_migrated += 1
            except Exception as e:
                logger.error(f"Failed to migrate record from {supabase_table}: {e}")

        offset += batch_size
        logger.info(f"Migrated {total_migrated} records from {supabase_table}")

        if len(records) < batch_size:
            break

    return total_migrated


def transform_crawled_page(record: dict[str, Any]) -> dict[str, Any]:
    """Transform a crawled page record for SurrealDB."""
    # Consolidate embedding columns into single field
    embedding = None
    embedding_dim = None

    for dim in [768, 1024, 1536, 3072]:
        col = f"embedding_{dim}"
        if record.get(col):
            embedding = record.pop(col)
            embedding_dim = dim
            break

    # Remove all embedding columns
    for dim in [768, 1024, 1536, 3072]:
        record.pop(f"embedding_{dim}", None)

    # Set unified embedding field
    if embedding:
        record["embedding"] = embedding
        record["embedding_dimension"] = embedding_dim

    return record


def transform_code_example(record: dict[str, Any]) -> dict[str, Any]:
    """Transform a code example record for SurrealDB."""
    # Same embedding consolidation as crawled pages
    return transform_crawled_page(record)


async def run_migration():
    """Run the full migration."""
    supabase = get_supabase_client()
    surreal = await get_surreal_client()

    # Migration order matters (sources first, then dependent tables)
    migrations = [
        ("archon_sources", "source", None),
        ("archon_crawled_pages", "document", transform_crawled_page),
        ("archon_code_examples", "code_example", transform_code_example),
        ("archon_projects", "project", None),
        ("archon_tasks", "task", None),
        ("archon_settings", "setting", None),
    ]

    total = 0
    for supabase_table, surreal_table, transform_fn in migrations:
        logger.info(f"Migrating {supabase_table} -> {surreal_table}...")
        count = await migrate_table(
            supabase, surreal, supabase_table, surreal_table, transform_fn
        )
        logger.info(f"Migrated {count} records from {supabase_table}")
        total += count

    logger.info(f"Migration complete. Total records migrated: {total}")
    await close_surreal_client()


if __name__ == "__main__":
    asyncio.run(run_migration())
```

### 9.3 Migration API Route

#### File: `python/src/server/api_routes/migration_api.py`

Update the existing migration API to support the new migration tools:

```python
# Add endpoints:

@router.post("/api/migration/surreal/setup-schema")
async def setup_surreal_schema():
    """Set up SurrealDB schema (creates tables and indices)."""
    # ...

@router.post("/api/migration/surreal/migrate-data")
async def migrate_supabase_to_surreal():
    """Migrate all data from Supabase to SurrealDB."""
    # ...

@router.get("/api/migration/surreal/status")
async def get_migration_status():
    """Get current migration status and record counts."""
    # ...
```

### Phase 6 Acceptance Criteria

- [ ] Schema setup creates all SurrealDB tables and indices
- [ ] Data migration copies all records from Supabase to SurrealDB
- [ ] Embedding columns consolidated during migration (4 columns -> 1)
- [ ] Migration preserves all metadata and relationships
- [ ] API endpoints for triggering migration from the UI
- [ ] Migration can be run multiple times (idempotent)

---

## 10. Phase 7: Docker & Deployment

**Goal:** Create Docker Compose configuration for SurrealDB deployment.

**Estimated Effort:** 2-3 hours

**Dependencies:** Phase 2 (SurrealDB implementation), Phase 6 (migration)

### 10.1 Docker Compose

#### File: `docker-compose.surreal.yml`

**Rewrite** the existing file. Cleaner configuration, proper health checks.

Key design decisions:
- Use offset ports (9xxx) to avoid conflicts with existing Supabase stack
- Single `DATABASE_MODE=surrealdb` flag controls everything
- Migration service runs once on startup
- SurrealDB data persisted to volume

```yaml
# Archon-Surreal Docker Stack
services:
  surrealdb:
    image: surrealdb/surrealdb:v2.2
    container_name: archon-surrealdb
    command: start --user root --pass root file:/data/database.db
    ports:
      - "9000:8000"
    volumes:
      - surreal-data:/data
    healthcheck:
      test: ["CMD", "surreal", "isready", "--conn", "http://localhost:8000"]
      interval: 10s
      timeout: 5s
      retries: 5
      start_period: 10s
    networks:
      - archon-surreal

  archon-server:
    build:
      context: ./python
      dockerfile: Dockerfile.server
    container_name: archon-surreal-server
    ports:
      - "9181:9181"
    environment:
      - DATABASE_MODE=surrealdb
      - SURREALDB_URL=ws://surrealdb:8000/rpc
      - SURREALDB_NAMESPACE=archon
      - SURREALDB_DATABASE=knowledge
      - SURREALDB_USER=root
      - SURREALDB_PASSWORD=root
      - ARCHON_SERVER_PORT=9181
      - OPENAI_API_KEY=${OPENAI_API_KEY:-}
      - LOGFIRE_TOKEN=${LOGFIRE_TOKEN:-}
      - LOG_LEVEL=${LOG_LEVEL:-INFO}
    depends_on:
      surrealdb:
        condition: service_healthy
      archon-migration:
        condition: service_completed_successfully
    networks:
      - archon-surreal

  archon-mcp:
    build:
      context: ./python
      dockerfile: Dockerfile.mcp
    container_name: archon-surreal-mcp
    ports:
      - "9051:9051"
    environment:
      - DATABASE_MODE=surrealdb
      - SURREALDB_URL=ws://surrealdb:8000/rpc
      - SURREALDB_NAMESPACE=archon
      - SURREALDB_DATABASE=knowledge
      - SURREALDB_USER=root
      - SURREALDB_PASSWORD=root
      - ARCHON_MCP_PORT=9051
      - API_SERVICE_URL=http://archon-server:9181
      - AGENTS_SERVICE_URL=http://archon-agents:9052
    depends_on:
      - archon-server
    networks:
      - archon-surreal

  archon-agents:
    build:
      context: ./python
      dockerfile: Dockerfile.agents
    container_name: archon-surreal-agents
    ports:
      - "9052:9052"
    environment:
      - DATABASE_MODE=surrealdb
      - SURREALDB_URL=ws://surrealdb:8000/rpc
      - SURREALDB_NAMESPACE=archon
      - SURREALDB_DATABASE=knowledge
      - SURREALDB_USER=root
      - SURREALDB_PASSWORD=root
      - ARCHON_AGENTS_PORT=9052
      - OPENAI_API_KEY=${OPENAI_API_KEY:-}
    depends_on:
      surrealdb:
        condition: service_healthy
    networks:
      - archon-surreal

  archon-frontend:
    build: ./archon-ui-main
    container_name: archon-surreal-ui
    ports:
      - "9737:5173"
    environment:
      - VITE_API_URL=http://localhost:9181
    depends_on:
      - archon-server
    networks:
      - archon-surreal

  archon-migration:
    build:
      context: ./python
      dockerfile: Dockerfile.migration
    container_name: archon-surreal-migration
    environment:
      - SURREALDB_URL=ws://surrealdb:8000/rpc
      - SURREALDB_NAMESPACE=archon
      - SURREALDB_DATABASE=knowledge
      - SURREALDB_USER=root
      - SURREALDB_PASSWORD=root
    depends_on:
      surrealdb:
        condition: service_healthy
    command: ["python", "-m", "src.server.services.migration.surreal_setup"]
    networks:
      - archon-surreal

volumes:
  surreal-data:

networks:
  archon-surreal:
    driver: bridge
```

### 10.2 Migration Dockerfile

#### File: `python/Dockerfile.migration`

```dockerfile
FROM python:3.12-slim

WORKDIR /app

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Copy dependency files
COPY pyproject.toml uv.lock ./

# Install server dependencies (includes surrealdb)
RUN uv sync --group server --no-dev

# Copy source code
COPY src/ ./src/

CMD ["python", "-m", "src.server.services.migration.surreal_setup"]
```

### 10.3 Application Startup Changes

#### File: `python/src/server/main.py`

Add SurrealDB initialization to the lifespan:

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    # ... existing startup ...

    # Initialize database based on mode
    from .config.config import DatabaseMode, get_config
    config = get_config()

    if config.database_mode in (DatabaseMode.SURREALDB, DatabaseMode.HYBRID):
        from .services.repositories.surrealdb.client import get_surreal_client
        try:
            await get_surreal_client()
            logger.info("SurrealDB connection established")
        except Exception as e:
            logger.error(f"Failed to connect to SurrealDB: {e}")
            raise

    # ... rest of startup ...

    yield

    # Shutdown
    if config.database_mode in (DatabaseMode.SURREALDB, DatabaseMode.HYBRID):
        from .services.repositories.surrealdb.client import close_surreal_client
        await close_surreal_client()

    # ... rest of shutdown ...
```

### Phase 7 Acceptance Criteria

- [ ] `docker-compose.surreal.yml` launches all services
- [ ] SurrealDB starts with persistent volume
- [ ] Migration service sets up schema before server starts
- [ ] Health checks work for all services
- [ ] `docker-compose -f docker-compose.surreal.yml up` brings up a working Archon with SurrealDB
- [ ] Existing `docker-compose.yml` still works for Supabase-only deployment

---

## 11. Phase 8: Testing

**Goal:** Comprehensive test suite that validates both backends.

**Estimated Effort:** 4-6 hours

**Dependencies:** Phases 1-3

### 11.1 Test Structure

```
python/tests/
    test_repositories/
        __init__.py
        conftest.py              # Shared fixtures
        test_supabase_repos.py   # Supabase repository tests
        test_surrealdb_repos.py  # SurrealDB repository tests (requires SurrealDB)
        test_repository_factory.py
    test_services/
        test_knowledge_item_service.py  # Updated to use repos
        test_rag_service.py             # Updated to use repos
        test_project_service.py         # Updated to use repos
        test_task_service.py            # Updated to use repos
    test_migration/
        test_schema_setup.py
        test_data_migration.py
    test_config/
        test_config.py           # Test DATABASE_MODE logic
```

### 11.2 Test Fixtures

#### File: `python/tests/test_repositories/conftest.py`

```python
"""Shared test fixtures for repository tests."""

import os
import pytest
import pytest_asyncio

from src.server.config.config import DatabaseMode


@pytest.fixture
def mock_supabase_client(mocker):
    """Create a mock Supabase client."""
    mock_client = mocker.MagicMock()
    # Set up common mock responses
    mock_client.table.return_value = mock_client
    mock_client.from_.return_value = mock_client
    mock_client.select.return_value = mock_client
    mock_client.insert.return_value = mock_client
    mock_client.update.return_value = mock_client
    mock_client.delete.return_value = mock_client
    mock_client.eq.return_value = mock_client
    mock_client.in_.return_value = mock_client
    mock_client.rpc.return_value = mock_client
    mock_client.execute.return_value = mocker.MagicMock(data=[], count=0)
    return mock_client


@pytest_asyncio.fixture
async def surreal_client():
    """Get a real SurrealDB client for integration tests.

    Requires SURREALDB_URL to be set. Skips if not available.
    """
    surreal_url = os.getenv("SURREALDB_URL")
    if not surreal_url:
        pytest.skip("SURREALDB_URL not set - skipping SurrealDB integration tests")

    from surrealdb import Surreal
    client = Surreal(surreal_url)
    await client.connect()
    await client.signin({"user": "root", "pass": "root"})
    await client.use("archon_test", "test")

    yield client

    # Cleanup test database
    await client.query("REMOVE DATABASE test")
    await client.close()


@pytest.fixture
def database_mode_supabase(monkeypatch):
    """Set DATABASE_MODE to supabase."""
    monkeypatch.setenv("DATABASE_MODE", "supabase")


@pytest.fixture
def database_mode_surrealdb(monkeypatch):
    """Set DATABASE_MODE to surrealdb."""
    monkeypatch.setenv("DATABASE_MODE", "surrealdb")
```

### 11.3 Test Categories

#### Unit Tests (mock DB, fast, no external dependencies)

1. **Repository factory tests** - Verify correct repository type returned per mode
2. **Config tests** - Verify `DATABASE_MODE` parsing, auto-detection, validation
3. **Supabase repository tests** - Mock Supabase client, verify correct calls
4. **Service tests** - Mock repositories, verify service logic

#### Integration Tests (require running SurrealDB)

1. **SurrealDB repository tests** - Real CRUD operations against SurrealDB
2. **Vector search tests** - Verify cosine similarity search works
3. **Schema setup tests** - Verify tables and indices are created
4. **Migration tests** - Test data migration from mock Supabase to real SurrealDB

#### Parity Tests (verify both backends produce same results)

```python
@pytest.mark.parametrize("backend", ["supabase", "surrealdb"])
async def test_source_crud_parity(backend, repos_fixture):
    """Both backends should produce identical results for CRUD operations."""
    repos = repos_fixture[backend]

    # Create
    source = await repos.sources.create_source({
        "source_id": "test.com",
        "title": "Test Source",
        "summary": "A test source",
    })
    assert source["source_id"] == "test.com"

    # Read
    fetched = await repos.sources.get_source("test.com")
    assert fetched is not None
    assert fetched["title"] == "Test Source"

    # Update
    updated = await repos.sources.update_source("test.com", {"title": "Updated"})
    assert updated["title"] == "Updated"

    # Delete
    result = await repos.sources.delete_source("test.com")
    assert result is True
```

### Phase 8 Acceptance Criteria

- [ ] Unit tests for all repository interfaces (both backends)
- [ ] Integration tests for SurrealDB operations (run with `pytest -m surrealdb`)
- [ ] Config validation tests for all `DATABASE_MODE` values
- [ ] Parity tests ensuring both backends return consistent results
- [ ] CI-compatible (SurrealDB tests can be skipped when no SurrealDB available)
- [ ] 80%+ code coverage on new repository and factory code

---

## 12. Appendix: File Inventory

### New Files to Create

| Phase | File Path | Purpose |
|-------|-----------|---------|
| 1 | `python/src/server/services/repositories/__init__.py` | Package init |
| 1 | `python/src/server/services/repositories/interfaces.py` | Protocol definitions |
| 1 | `python/src/server/services/repositories/factory.py` | Repository factory |
| 1 | `python/src/server/services/repositories/supabase/__init__.py` | Supabase repos package |
| 1 | `python/src/server/services/repositories/supabase/source_repo.py` | Supabase source repo |
| 1 | `python/src/server/services/repositories/supabase/document_repo.py` | Supabase document repo |
| 1 | `python/src/server/services/repositories/supabase/code_example_repo.py` | Supabase code example repo |
| 1 | `python/src/server/services/repositories/supabase/vector_search_repo.py` | Supabase vector search repo |
| 1 | `python/src/server/services/repositories/supabase/project_repo.py` | Supabase project repo |
| 1 | `python/src/server/services/repositories/supabase/task_repo.py` | Supabase task repo |
| 1 | `python/src/server/services/repositories/supabase/settings_repo.py` | Supabase settings repo |
| 2 | `python/src/server/services/repositories/surrealdb/__init__.py` | SurrealDB repos package |
| 2 | `python/src/server/services/repositories/surrealdb/client.py` | SurrealDB connection manager |
| 2 | `python/src/server/services/repositories/surrealdb/schema.py` | SurrealDB schema definitions |
| 2 | `python/src/server/services/repositories/surrealdb/source_repo.py` | SurrealDB source repo |
| 2 | `python/src/server/services/repositories/surrealdb/document_repo.py` | SurrealDB document repo |
| 2 | `python/src/server/services/repositories/surrealdb/code_example_repo.py` | SurrealDB code example repo |
| 2 | `python/src/server/services/repositories/surrealdb/vector_search_repo.py` | SurrealDB vector search repo |
| 2 | `python/src/server/services/repositories/surrealdb/project_repo.py` | SurrealDB project repo |
| 2 | `python/src/server/services/repositories/surrealdb/task_repo.py` | SurrealDB task repo |
| 2 | `python/src/server/services/repositories/surrealdb/settings_repo.py` | SurrealDB settings repo |
| 8 | `python/tests/test_repositories/conftest.py` | Test fixtures |
| 8 | `python/tests/test_repositories/test_supabase_repos.py` | Supabase repo tests |
| 8 | `python/tests/test_repositories/test_surrealdb_repos.py` | SurrealDB repo tests |
| 8 | `python/tests/test_repositories/test_repository_factory.py` | Factory tests |
| 8 | `python/tests/test_config/test_config.py` | Config tests |

### Files to Modify

| Phase | File Path | Changes |
|-------|-----------|---------|
| 0 | `python/src/server/config/config.py` | Add DatabaseMode, SurrealDBConfig, optional Supabase |
| 0 | `python/pyproject.toml` | Add surrealdb dependency |
| 0 | `.env.example` | Consolidate DATABASE_MODE documentation |
| 3 | `python/src/server/services/knowledge/knowledge_item_service.py` | Use repositories |
| 3 | `python/src/server/services/knowledge/knowledge_summary_service.py` | Use repositories |
| 3 | `python/src/server/services/source_management_service.py` | Use repositories |
| 3 | `python/src/server/services/search/base_search_strategy.py` | Use VectorSearchRepository |
| 3 | `python/src/server/services/search/hybrid_search_strategy.py` | Use VectorSearchRepository |
| 3 | `python/src/server/services/search/rag_service.py` | Use repositories |
| 3 | `python/src/server/services/storage/document_storage_service.py` | Rename function, use DocumentRepository |
| 3 | `python/src/server/services/storage/code_storage_service.py` | Rename function, use CodeExampleRepository |
| 3 | `python/src/server/services/projects/project_service.py` | Use ProjectRepository |
| 3 | `python/src/server/services/projects/task_service.py` | Use TaskRepository |
| 3 | `python/src/server/services/credential_service.py` | Use SettingsRepository |
| 3 | `python/src/server/services/client_manager.py` | Add get_database_client() |
| 4 | `python/src/server/config/logfire_config.py` | Add PydanticAI + SurrealDB instrumentation |
| 5 | `python/src/server/services/llm_provider_service.py` | Add gateway provider |
| 6 | `python/src/server/services/migration/surreal_setup.py` | Rewrite to use schema.py |
| 6 | `python/src/server/services/migration/postgres_to_surreal.py` | Rewrite migration tool |
| 6 | `python/src/server/api_routes/migration_api.py` | Add migration endpoints |
| 7 | `python/src/server/main.py` | Add SurrealDB lifecycle management |
| 7 | `docker-compose.surreal.yml` | Rewrite cleaner configuration |
| 7 | `python/Dockerfile.migration` | Rewrite migration Dockerfile |

### Files to Delete

| Phase | File Path | Reason |
|-------|-----------|--------|
| 0 | `python/src/server/config/surreal_config.py` | Consolidated into config.py |
| 3 | `python/src/server/services/database/surrealdb_adapter.py` | Replaced by repositories |
| 3 | `python/src/server/services/storage/surreal_storage_service.py` | Replaced by repositories |
| 3 | `python/src/server/services/storage/surreal_unified_service.py` | Replaced by repositories |
| 3 | `python/src/server/services/storage/surreal_vector_service.py` | Replaced by repositories |
| 3 | `python/src/server/services/search/surreal_rag_service.py` | Replaced by repositories |
| 3 | `python/src/server/services/search/surrealdb_graphrag.py` | Replaced by repositories (future) |

---

## Implementation Sequence Summary

```
Phase 0: Foundation (1-2h)        ← No behavioral changes
    |
Phase 1: Interfaces + Supabase    ← Supabase repos wrap existing code
  repos (4-6h)                       No behavioral changes
    |
    +-- Phase 2: SurrealDB repos   ← New SurrealDB implementations
    |     (6-8h)                      Can run in parallel with Phase 3
    |
    +-- Phase 3: Service refactor  ← Services use repos instead of direct DB
    |     (6-8h)                      CRITICAL: incremental, test between each
    |
Phase 4: Logfire (2-3h)           ← Instrumentation additions
    |
Phase 5: Gateway (2-3h)           ← New LLM provider (independent)
    |
Phase 6: Migration (3-4h)         ← Depends on Phase 2
    |
Phase 7: Docker (2-3h)            ← Depends on Phase 2, 6
    |
Phase 8: Testing (4-6h)           ← Throughout, but formal suite last

Total estimated: 30-45 hours of implementation work
```

**Recommended approach for engineer agents:** 2-3 agents working in parallel:
- **Agent A:** Phases 0 -> 1 -> 3 (foundation, interfaces, service refactor)
- **Agent B:** Phase 2 (SurrealDB implementation, can start after Phase 1 interfaces defined)
- **Agent C:** Phases 4, 5 (Logfire, Gateway - largely independent)
- **All agents:** Phase 8 (testing their respective components)

---

## Risk Registry

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| SurrealDB HNSW index not persisting (mentioned in docs) | Medium | High | Test with restart; fall back to brute-force cosine if needed |
| Service refactor breaks existing functionality | Medium | Critical | Incremental migration, run tests after each service |
| Credential service refactor breaks auth | Low | Critical | Most careful refactor; test encryption round-trip explicitly |
| SurrealDB Python SDK API changes | Low | Medium | Pin version in pyproject.toml |
| Hybrid mode complexity | Medium | Medium | Defer to Phase 2; start with clean supabase/surrealdb toggle |
| Docker compose conflicts with existing stack | Low | Low | Use offset ports (9xxx) |
