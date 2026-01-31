"""Shared test fixtures for repository tests."""

import os
from unittest.mock import MagicMock

import pytest
import pytest_asyncio


@pytest.fixture
def mock_supabase_client():
    """Create a mock Supabase client with full method chaining."""
    mock_client = MagicMock()

    # Create base mock response object
    mock_response = MagicMock()
    mock_response.data = []
    mock_response.count = 0

    # Setup table operation chains
    mock_table = MagicMock()
    mock_table.select.return_value = mock_table
    mock_table.insert.return_value = mock_table
    mock_table.update.return_value = mock_table
    mock_table.upsert.return_value = mock_table
    mock_table.delete.return_value = mock_table
    mock_table.eq.return_value = mock_table
    mock_table.neq.return_value = mock_table
    mock_table.in_.return_value = mock_table
    mock_table.contains.return_value = mock_table
    mock_table.or_.return_value = mock_table
    mock_table.range.return_value = mock_table
    mock_table.order.return_value = mock_table
    mock_table.limit.return_value = mock_table
    mock_table.execute.return_value = mock_response

    # Setup from_ (note the underscore)
    mock_client.from_ = MagicMock(return_value=mock_table)
    mock_client.table = MagicMock(return_value=mock_table)

    # Setup RPC calls
    mock_rpc = MagicMock()
    mock_rpc.execute.return_value = mock_response
    mock_client.rpc = MagicMock(return_value=mock_rpc)

    return mock_client


@pytest_asyncio.fixture
async def surreal_client():
    """Get a real SurrealDB client for integration tests.

    Requires SURREALDB_URL to be set. Skips if not available.
    """
    surreal_url = os.getenv("SURREALDB_URL")
    if not surreal_url:
        pytest.skip("SURREALDB_URL not set - skipping SurrealDB integration tests")

    try:
        from surrealdb import Surreal
    except ImportError:
        pytest.skip("surrealdb package not installed - skipping SurrealDB integration tests")

    client = Surreal(surreal_url)
    await client.connect()
    await client.signin({"user": "root", "pass": "root"})
    await client.use("archon_test", "test")

    yield client

    # Cleanup test database
    try:
        await client.query("REMOVE DATABASE test")
    except Exception:
        pass  # Best effort cleanup
    await client.close()


@pytest.fixture
def database_mode_supabase(monkeypatch):
    """Set DATABASE_MODE to supabase."""
    monkeypatch.setenv("DATABASE_MODE", "supabase")


@pytest.fixture
def database_mode_surrealdb(monkeypatch):
    """Set DATABASE_MODE to surrealdb."""
    monkeypatch.setenv("DATABASE_MODE", "surrealdb")


@pytest.fixture
def database_mode_hybrid(monkeypatch):
    """Set DATABASE_MODE to hybrid."""
    monkeypatch.setenv("DATABASE_MODE", "hybrid")


@pytest.fixture
def mock_source_data():
    """Sample source data for testing."""
    return {
        "source_id": "test-source-123",
        "title": "Test Source",
        "summary": "A test source for unit tests",
        "metadata": {"knowledge_type": "documentation"},
        "created_at": "2024-01-15T10:00:00Z",
    }


@pytest.fixture
def mock_document_data():
    """Sample document data with embedding."""
    return {
        "url": "https://example.com/doc",
        "chunk_number": 1,
        "content": "This is test content",
        "embedding": [0.1] * 1536,
        "metadata": {"language": "en"},
        "source_id": "test-source-123",
    }


@pytest.fixture
def mock_task_data():
    """Sample task data for testing."""
    return {
        "task_id": "task-123",
        "title": "Test Task",
        "description": "Test task description",
        "status": "todo",
        "project_id": "project-456",
        "task_order": 5,
        "feature": "Authentication",
    }
