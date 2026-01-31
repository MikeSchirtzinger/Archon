"""Tests for repository factory pattern and mode selection."""


import pytest

from src.server.services.repositories.factory import (
    Repositories,
    get_repositories,
    reset_repositories,
)
from src.server.services.repositories.interfaces import (
    CodeExampleRepository,
    DocumentRepository,
    ProjectRepository,
    SettingsRepository,
    SourceRepository,
    TaskRepository,
    VectorSearchRepository,
)


class TestRepositoryFactory:
    """Test repository factory creates correct implementation types."""

    def setup_method(self):
        """Reset repositories before each test."""
        reset_repositories()

    def teardown_method(self):
        """Reset repositories after each test."""
        reset_repositories()

    def test_factory_returns_repositories_container(self, monkeypatch):
        """Factory returns Repositories dataclass."""
        monkeypatch.setenv("DATABASE_MODE", "supabase")
        monkeypatch.setenv("SUPABASE_URL", "https://test.supabase.co")
        monkeypatch.setenv("SUPABASE_SERVICE_KEY", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.test")
        monkeypatch.setenv("PORT", "8051")

        repos = get_repositories()
        assert isinstance(repos, Repositories)
        assert hasattr(repos, "sources")
        assert hasattr(repos, "documents")
        assert hasattr(repos, "code_examples")
        assert hasattr(repos, "vector_search")
        assert hasattr(repos, "projects")
        assert hasattr(repos, "tasks")
        assert hasattr(repos, "settings")

    def test_supabase_mode_creates_supabase_repos(self, monkeypatch):
        """Supabase mode creates Supabase repository implementations."""
        monkeypatch.setenv("DATABASE_MODE", "supabase")
        monkeypatch.setenv("SUPABASE_URL", "https://test.supabase.co")
        monkeypatch.setenv("SUPABASE_SERVICE_KEY", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.test")
        monkeypatch.setenv("PORT", "8051")

        repos = get_repositories()

        # Check all repos are Supabase implementations
        assert repos.sources.__class__.__name__ == "SupabaseSourceRepository"
        assert repos.documents.__class__.__name__ == "SupabaseDocumentRepository"
        assert repos.code_examples.__class__.__name__ == "SupabaseCodeExampleRepository"
        assert repos.vector_search.__class__.__name__ == "SupabaseVectorSearchRepository"
        assert repos.projects.__class__.__name__ == "SupabaseProjectRepository"
        assert repos.tasks.__class__.__name__ == "SupabaseTaskRepository"
        assert repos.settings.__class__.__name__ == "SupabaseSettingsRepository"

    def test_surrealdb_mode_creates_surrealdb_repos(self, monkeypatch):
        """SurrealDB mode creates SurrealDB repository implementations."""
        monkeypatch.setenv("DATABASE_MODE", "surrealdb")
        monkeypatch.setenv("SURREALDB_URL", "ws://localhost:8000/rpc")
        monkeypatch.setenv("PORT", "8051")

        repos = get_repositories()

        # Check all repos are SurrealDB implementations
        assert repos.sources.__class__.__name__ == "SurrealSourceRepository"
        assert repos.documents.__class__.__name__ == "SurrealDocumentRepository"
        assert repos.code_examples.__class__.__name__ == "SurrealCodeExampleRepository"
        assert repos.vector_search.__class__.__name__ == "SurrealVectorSearchRepository"
        assert repos.projects.__class__.__name__ == "SurrealProjectRepository"
        assert repos.tasks.__class__.__name__ == "SurrealTaskRepository"
        assert repos.settings.__class__.__name__ == "SurrealSettingsRepository"

    def test_hybrid_mode_not_implemented(self, monkeypatch):
        """Hybrid mode raises NotImplementedError."""
        monkeypatch.setenv("DATABASE_MODE", "hybrid")
        monkeypatch.setenv("SUPABASE_URL", "https://test.supabase.co")
        monkeypatch.setenv("SUPABASE_SERVICE_KEY", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.test")
        monkeypatch.setenv("SURREALDB_URL", "ws://localhost:8000/rpc")
        monkeypatch.setenv("PORT", "8051")

        with pytest.raises(NotImplementedError) as exc_info:
            get_repositories()

        assert "Hybrid mode" in str(exc_info.value)


class TestRepositorySingletonPattern:
    """Test repository factory singleton behavior."""

    def setup_method(self):
        """Reset repositories before each test."""
        reset_repositories()

    def teardown_method(self):
        """Reset repositories after each test."""
        reset_repositories()

    def test_factory_returns_same_instance(self, monkeypatch):
        """Factory returns the same repository instance on multiple calls."""
        monkeypatch.setenv("DATABASE_MODE", "supabase")
        monkeypatch.setenv("SUPABASE_URL", "https://test.supabase.co")
        monkeypatch.setenv("SUPABASE_SERVICE_KEY", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.test")
        monkeypatch.setenv("PORT", "8051")

        repos1 = get_repositories()
        repos2 = get_repositories()

        # Same container instance
        assert repos1 is repos2

        # Same repository instances
        assert repos1.sources is repos2.sources
        assert repos1.documents is repos2.documents
        assert repos1.tasks is repos2.tasks

    def test_reset_repositories_clears_cache(self, monkeypatch):
        """reset_repositories() clears the singleton cache."""
        monkeypatch.setenv("DATABASE_MODE", "supabase")
        monkeypatch.setenv("SUPABASE_URL", "https://test.supabase.co")
        monkeypatch.setenv("SUPABASE_SERVICE_KEY", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.test")
        monkeypatch.setenv("PORT", "8051")

        repos1 = get_repositories()
        reset_repositories()
        repos2 = get_repositories()

        # Different container instances after reset
        assert repos1 is not repos2

    def test_mode_change_after_reset(self, monkeypatch):
        """Changing mode after reset creates different repo implementations."""
        monkeypatch.setenv("DATABASE_MODE", "supabase")
        monkeypatch.setenv("SUPABASE_URL", "https://test.supabase.co")
        monkeypatch.setenv("SUPABASE_SERVICE_KEY", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.test")
        monkeypatch.setenv("PORT", "8051")

        repos1 = get_repositories()
        assert repos1.sources.__class__.__name__ == "SupabaseSourceRepository"

        reset_repositories()
        monkeypatch.setenv("DATABASE_MODE", "surrealdb")
        monkeypatch.setenv("SURREALDB_URL", "ws://localhost:8000/rpc")

        repos2 = get_repositories()
        assert repos2.sources.__class__.__name__ == "SurrealSourceRepository"


class TestRepositoryProtocolCompliance:
    """Test that repository implementations satisfy Protocol interfaces."""

    def setup_method(self):
        """Reset repositories before each test."""
        reset_repositories()

    def teardown_method(self):
        """Reset repositories after each test."""
        reset_repositories()

    def test_supabase_repos_implement_protocols(self, monkeypatch):
        """Supabase repositories implement Protocol interfaces."""
        monkeypatch.setenv("DATABASE_MODE", "supabase")
        monkeypatch.setenv("SUPABASE_URL", "https://test.supabase.co")
        monkeypatch.setenv("SUPABASE_SERVICE_KEY", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.test")
        monkeypatch.setenv("PORT", "8051")

        repos = get_repositories()

        # Check structural subtyping with Protocol
        assert isinstance(repos.sources, SourceRepository)
        assert isinstance(repos.documents, DocumentRepository)
        assert isinstance(repos.code_examples, CodeExampleRepository)
        assert isinstance(repos.vector_search, VectorSearchRepository)
        assert isinstance(repos.projects, ProjectRepository)
        assert isinstance(repos.tasks, TaskRepository)
        assert isinstance(repos.settings, SettingsRepository)

    def test_surrealdb_repos_implement_protocols(self, monkeypatch):
        """SurrealDB repositories implement Protocol interfaces."""
        monkeypatch.setenv("DATABASE_MODE", "surrealdb")
        monkeypatch.setenv("SURREALDB_URL", "ws://localhost:8000/rpc")
        monkeypatch.setenv("PORT", "8051")

        repos = get_repositories()

        # Check structural subtyping with Protocol
        assert isinstance(repos.sources, SourceRepository)
        assert isinstance(repos.documents, DocumentRepository)
        assert isinstance(repos.code_examples, CodeExampleRepository)
        assert isinstance(repos.vector_search, VectorSearchRepository)
        assert isinstance(repos.projects, ProjectRepository)
        assert isinstance(repos.tasks, TaskRepository)
        assert isinstance(repos.settings, SettingsRepository)


class TestRepositoryMethods:
    """Test that repository instances have expected methods."""

    def setup_method(self):
        """Reset repositories before each test."""
        reset_repositories()

    def teardown_method(self):
        """Reset repositories after each test."""
        reset_repositories()

    def test_source_repository_has_required_methods(self, monkeypatch):
        """SourceRepository has all required async methods."""
        monkeypatch.setenv("DATABASE_MODE", "supabase")
        monkeypatch.setenv("SUPABASE_URL", "https://test.supabase.co")
        monkeypatch.setenv("SUPABASE_SERVICE_KEY", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.test")
        monkeypatch.setenv("PORT", "8051")

        repos = get_repositories()
        source_repo = repos.sources

        # Check all SourceRepository protocol methods exist
        assert hasattr(source_repo, "create_source")
        assert hasattr(source_repo, "get_source")
        assert hasattr(source_repo, "list_sources")
        assert hasattr(source_repo, "update_source")
        assert hasattr(source_repo, "delete_source")
        assert hasattr(source_repo, "get_all_sources")

    def test_task_repository_has_required_methods(self, monkeypatch):
        """TaskRepository has all required async methods."""
        monkeypatch.setenv("DATABASE_MODE", "supabase")
        monkeypatch.setenv("SUPABASE_URL", "https://test.supabase.co")
        monkeypatch.setenv("SUPABASE_SERVICE_KEY", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.test")
        monkeypatch.setenv("PORT", "8051")

        repos = get_repositories()
        task_repo = repos.tasks

        # Check all TaskRepository protocol methods exist
        assert hasattr(task_repo, "create_task")
        assert hasattr(task_repo, "get_task")
        assert hasattr(task_repo, "list_tasks")
        assert hasattr(task_repo, "update_task")
        assert hasattr(task_repo, "archive_task")
        assert hasattr(task_repo, "get_task_counts_by_project")
        assert hasattr(task_repo, "reorder_tasks")

    def test_vector_search_repository_has_required_methods(self, monkeypatch):
        """VectorSearchRepository has all required async methods."""
        monkeypatch.setenv("DATABASE_MODE", "supabase")
        monkeypatch.setenv("SUPABASE_URL", "https://test.supabase.co")
        monkeypatch.setenv("SUPABASE_SERVICE_KEY", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.test")
        monkeypatch.setenv("PORT", "8051")

        repos = get_repositories()
        vector_repo = repos.vector_search

        # Check all VectorSearchRepository protocol methods exist
        assert hasattr(vector_repo, "search_documents")
        assert hasattr(vector_repo, "search_documents_hybrid")
        assert hasattr(vector_repo, "search_code_examples")
        assert hasattr(vector_repo, "search_code_examples_hybrid")
