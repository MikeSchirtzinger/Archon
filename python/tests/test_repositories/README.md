# Repository Test Suite

Comprehensive test suite for Archon's database abstraction layer - the repository pattern implementation.

## Test Structure

```
tests/
├── test_repositories/
│   ├── conftest.py                     # Shared fixtures for repository tests
│   ├── test_repository_factory.py      # Factory pattern and mode selection tests
│   ├── test_supabase_repos.py          # Supabase repository implementation tests (mocked)
│   └── README.md                        # This file
├── test_config/
│   └── test_database_config.py         # DATABASE_MODE configuration tests
```

## Test Coverage

### Factory Pattern Tests (`test_repository_factory.py`)
- ✅ Factory returns correct repository implementations based on DATABASE_MODE
- ✅ Singleton pattern - same instance returned on multiple calls
- ✅ reset_repositories() clears the cache
- ✅ Protocol compliance - repositories implement Protocol interfaces
- ✅ Repository methods exist and are callable

**Test Classes:**
- `TestRepositoryFactory` - Mode selection and repo type creation
- `TestRepositorySingletonPattern` - Singleton behavior and cache management
- `TestRepositoryProtocolCompliance` - Protocol interface validation
- `TestRepositoryMethods` - Method existence validation

### Database Config Tests (`test_database_config.py`)
- ✅ Explicit mode setting (supabase, surrealdb, hybrid)
- ✅ Auto-detection based on configured credentials
- ✅ Required environment variable validation per mode
- ✅ SurrealDBConfig creation with defaults and custom values
- ✅ Invalid DATABASE_MODE raises ConfigurationError
- ✅ DatabaseMode enum values and comparison

**Test Classes:**
- `TestDatabaseModeSelection` - Explicit mode configuration
- `TestDatabaseModeAutoDetection` - Auto-detection logic
- `TestSurrealDBConfiguration` - SurrealDB config dataclass
- `TestRequiredEnvironmentVariables` - Validation per mode
- `TestConfigurationErrorHandling` - Error cases
- `TestDatabaseModeEnum` - Enum functionality

### Supabase Repository Tests (`test_supabase_repos.py`)
Mock-based unit tests for all Supabase repository implementations:

- ✅ `SupabaseSourceRepository` - CRUD operations for sources
- ✅ `SupabaseDocumentRepository` - Document storage with embeddings
- ✅ `SupabaseCodeExampleRepository` - Code example operations
- ✅ `SupabaseVectorSearchRepository` - Vector search and hybrid search
- ✅ `SupabaseTaskRepository` - Task management with complex filtering
- ✅ `SupabaseProjectRepository` - Project and feature management
- ✅ `SupabaseSettingsRepository` - Settings upsert operations

**Test Classes:**
- `TestSupabaseSourceRepository` - Source CRUD
- `TestSupabaseDocumentRepository` - Document operations
- `TestSupabaseVectorSearchRepository` - Vector and hybrid search
- `TestSupabaseTaskRepository` - Task filtering and counts
- `TestSupabaseSettingsRepository` - Settings upsert
- `TestSupabaseProjectRepository` - Project features

## Running Tests

### Run all repository tests
```bash
uv run pytest tests/test_repositories/ tests/test_config/ -v
```

### Run specific test file
```bash
uv run pytest tests/test_repositories/test_repository_factory.py -v
uv run pytest tests/test_config/test_database_config.py -v
uv run pytest tests/test_repositories/test_supabase_repos.py -v
```

### Run specific test class
```bash
uv run pytest tests/test_repositories/test_repository_factory.py::TestRepositoryFactory -v
uv run pytest tests/test_config/test_database_config.py::TestDatabaseModeSelection -v
```

### Run with coverage
```bash
uv run pytest tests/test_repositories/ tests/test_config/ --cov=src/server/services/repositories --cov=src/server/config
```

## Test Environment Requirements

### Required for ALL tests:
- `pytest` - Test framework
- `pytest-asyncio` - Async test support
- `pytest-mock` - Mocking utilities
- `unittest.mock` - Standard library mocks

### Optional (for SurrealDB integration tests):
- `SURREALDB_URL` environment variable
- Running SurrealDB instance
- `surrealdb` Python package

Note: SurrealDB integration tests are automatically skipped if `SURREALDB_URL` is not set.

## Test Fixtures

### Shared Fixtures (conftest.py)
- `mock_supabase_client` - Fully mocked Supabase client with method chaining
- `surreal_client` - Real SurrealDB client for integration tests (optional)
- `database_mode_*` - Environment fixtures for setting DATABASE_MODE
- `mock_source_data` - Sample source data
- `mock_document_data` - Sample document with embedding
- `mock_task_data` - Sample task data

## Design Decisions

### Why Mock-Based Tests for Supabase?
Mock-based tests for Supabase repositories because:
1. **Speed** - No actual database connection required
2. **Isolation** - Tests don't depend on external services
3. **Determinism** - No flaky tests from network issues
4. **CI/CD friendly** - Run anywhere without database setup

### SurrealDB Integration Tests
SurrealDB tests can optionally use real database connections because:
1. SurrealDB can run locally without external services
2. Validates actual database behavior
3. Tests migration and schema setup
4. Can be skipped in CI if not needed

### Protocol-Based Testing
Using `runtime_checkable` Protocols for repository interfaces allows:
1. Structural subtyping - implementations don't need explicit inheritance
2. Better type checking with mypy
3. Easier to add new implementations
4. Cleaner dependency injection

## Common Patterns

### Testing Async Methods
```python
@pytest.mark.asyncio
async def test_create_source(self, mock_supabase_client):
    repo = SupabaseSourceRepository()
    repo._client = mock_supabase_client
    result = await repo.create_source(data)
    assert result == expected
```

### Testing Configuration
```python
def test_explicit_mode(self, monkeypatch):
    monkeypatch.setenv("DATABASE_MODE", "supabase")
    monkeypatch.setenv("SUPABASE_URL", "https://test.supabase.co")
    config = load_environment_config()
    assert config.database_mode == DatabaseMode.SUPABASE
```

### Testing Factory Pattern
```python
def test_factory_creates_correct_type(self, monkeypatch):
    monkeypatch.setenv("DATABASE_MODE", "surrealdb")
    repos = get_repositories()
    assert repos.sources.__class__.__name__ == "SurrealSourceRepository"
```

## Adding New Tests

### For New Repository Methods
1. Add test to appropriate test class in `test_supabase_repos.py`
2. Mock the Supabase client response
3. Call the method and verify behavior
4. Test both success and error cases

### For New Database Modes
1. Add configuration test in `test_database_config.py`
2. Add factory test in `test_repository_factory.py`
3. Add implementation tests for the new mode

### For New Repository Types
1. Create new test class in `test_supabase_repos.py`
2. Test all Protocol interface methods
3. Test mode-specific behavior
4. Add fixtures in conftest.py if needed
