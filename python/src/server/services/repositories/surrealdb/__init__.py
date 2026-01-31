"""SurrealDB repository implementations."""

from .client import close_surreal_client, get_surreal_client, health_check
from .code_example_repo import SurrealCodeExampleRepository
from .document_repo import SurrealDocumentRepository
from .page_metadata_repo import SurrealPageMetadataRepository
from .project_repo import SurrealProjectRepository
from .settings_repo import SurrealSettingsRepository
from .source_repo import SurrealSourceRepository
from .task_repo import SurrealTaskRepository
from .vector_search_repo import SurrealVectorSearchRepository

__all__ = [
    "close_surreal_client",
    "get_surreal_client",
    "health_check",
    "SurrealCodeExampleRepository",
    "SurrealDocumentRepository",
    "SurrealPageMetadataRepository",
    "SurrealProjectRepository",
    "SurrealSettingsRepository",
    "SurrealSourceRepository",
    "SurrealTaskRepository",
    "SurrealVectorSearchRepository",
]
