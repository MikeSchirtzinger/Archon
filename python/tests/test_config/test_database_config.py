"""Tests for database configuration logic."""


import pytest

from src.server.config.config import (
    ConfigurationError,
    DatabaseMode,
    SurrealDBConfig,
    load_environment_config,
)


class TestDatabaseModeSelection:
    """Test DATABASE_MODE environment variable handling."""

    def test_explicit_supabase_mode(self, monkeypatch):
        """Test explicit supabase mode setting."""
        monkeypatch.setenv("DATABASE_MODE", "supabase")
        monkeypatch.setenv("SUPABASE_URL", "https://test.supabase.co")
        monkeypatch.setenv("SUPABASE_SERVICE_KEY", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.test")
        monkeypatch.setenv("PORT", "8051")

        config = load_environment_config()
        assert config.database_mode == DatabaseMode.SUPABASE
        assert config.supabase_url == "https://test.supabase.co"
        assert config.surrealdb is None

    def test_explicit_surrealdb_mode(self, monkeypatch):
        """Test explicit surrealdb mode setting."""
        monkeypatch.setenv("DATABASE_MODE", "surrealdb")
        monkeypatch.setenv("SURREALDB_URL", "ws://localhost:8000/rpc")
        monkeypatch.setenv("PORT", "8051")

        config = load_environment_config()
        assert config.database_mode == DatabaseMode.SURREALDB
        assert config.surrealdb is not None
        assert config.surrealdb.url == "ws://localhost:8000/rpc"

    def test_explicit_hybrid_mode(self, monkeypatch):
        """Test explicit hybrid mode setting."""
        monkeypatch.setenv("DATABASE_MODE", "hybrid")
        monkeypatch.setenv("SUPABASE_URL", "https://test.supabase.co")
        monkeypatch.setenv("SUPABASE_SERVICE_KEY", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.test")
        monkeypatch.setenv("SURREALDB_URL", "ws://localhost:8000/rpc")
        monkeypatch.setenv("PORT", "8051")

        config = load_environment_config()
        assert config.database_mode == DatabaseMode.HYBRID
        assert config.supabase_url is not None
        assert config.surrealdb is not None

    def test_invalid_mode_string(self, monkeypatch):
        """Test invalid DATABASE_MODE raises error."""
        monkeypatch.setenv("DATABASE_MODE", "postgres")
        monkeypatch.setenv("PORT", "8051")

        with pytest.raises(ConfigurationError) as exc_info:
            load_environment_config()

        assert "Invalid DATABASE_MODE" in str(exc_info.value)
        assert "postgres" in str(exc_info.value)


class TestDatabaseModeAutoDetection:
    """Test automatic database mode detection based on configured credentials."""

    def test_auto_detect_supabase_only(self, monkeypatch):
        """When only Supabase is configured, auto-detect supabase mode."""
        monkeypatch.delenv("DATABASE_MODE", raising=False)
        monkeypatch.setenv("SUPABASE_URL", "https://test.supabase.co")
        monkeypatch.setenv("SUPABASE_SERVICE_KEY", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.test")
        monkeypatch.delenv("SURREALDB_URL", raising=False)
        monkeypatch.setenv("PORT", "8051")

        config = load_environment_config()
        assert config.database_mode == DatabaseMode.SUPABASE

    def test_auto_detect_surrealdb_only(self, monkeypatch):
        """When only SurrealDB is configured, auto-detect surrealdb mode."""
        monkeypatch.delenv("DATABASE_MODE", raising=False)
        monkeypatch.delenv("SUPABASE_URL", raising=False)
        monkeypatch.delenv("SUPABASE_SERVICE_KEY", raising=False)
        monkeypatch.setenv("SURREALDB_URL", "ws://localhost:8000/rpc")
        monkeypatch.setenv("PORT", "8051")

        config = load_environment_config()
        assert config.database_mode == DatabaseMode.SURREALDB

    def test_auto_detect_hybrid_both_configured(self, monkeypatch):
        """When both databases configured, auto-detect hybrid mode."""
        monkeypatch.delenv("DATABASE_MODE", raising=False)
        monkeypatch.setenv("SUPABASE_URL", "https://test.supabase.co")
        monkeypatch.setenv("SUPABASE_SERVICE_KEY", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.test")
        monkeypatch.setenv("SURREALDB_URL", "ws://localhost:8000/rpc")
        monkeypatch.setenv("PORT", "8051")

        config = load_environment_config()
        assert config.database_mode == DatabaseMode.HYBRID

    def test_auto_detect_neither_configured_defaults_supabase(self, monkeypatch):
        """When neither database is configured, default to supabase mode but requires credentials."""
        monkeypatch.delenv("DATABASE_MODE", raising=False)
        monkeypatch.delenv("SUPABASE_URL", raising=False)
        monkeypatch.delenv("SUPABASE_SERVICE_KEY", raising=False)
        monkeypatch.delenv("SURREALDB_URL", raising=False)
        monkeypatch.setenv("PORT", "8051")

        # Should default to supabase mode but fail due to missing credentials
        with pytest.raises(ConfigurationError) as exc_info:
            load_environment_config()

        assert "SUPABASE_URL" in str(exc_info.value)


class TestSurrealDBConfiguration:
    """Test SurrealDB configuration creation."""

    def test_default_surrealdb_config(self, monkeypatch):
        """Test SurrealDB config with default values."""
        monkeypatch.setenv("DATABASE_MODE", "surrealdb")
        monkeypatch.setenv("SURREALDB_URL", "ws://localhost:8000/rpc")
        monkeypatch.setenv("PORT", "8051")

        config = load_environment_config()
        assert config.surrealdb is not None
        assert config.surrealdb.url == "ws://localhost:8000/rpc"
        assert config.surrealdb.namespace == "archon"
        assert config.surrealdb.database == "knowledge"
        assert config.surrealdb.username == "root"
        assert config.surrealdb.password == "root"

    def test_custom_surrealdb_config(self, monkeypatch):
        """Test SurrealDB config with custom values."""
        monkeypatch.setenv("DATABASE_MODE", "surrealdb")
        monkeypatch.setenv("SURREALDB_URL", "ws://surreal.example.com:8000/rpc")
        monkeypatch.setenv("SURREALDB_NAMESPACE", "custom_ns")
        monkeypatch.setenv("SURREALDB_DATABASE", "custom_db")
        monkeypatch.setenv("SURREALDB_USER", "admin")
        monkeypatch.setenv("SURREALDB_PASSWORD", "secret123")
        monkeypatch.setenv("PORT", "8051")

        config = load_environment_config()
        assert config.surrealdb is not None
        assert config.surrealdb.url == "ws://surreal.example.com:8000/rpc"
        assert config.surrealdb.namespace == "custom_ns"
        assert config.surrealdb.database == "custom_db"
        assert config.surrealdb.username == "admin"
        assert config.surrealdb.password == "secret123"

    def test_surrealdb_config_dataclass(self):
        """Test SurrealDBConfig dataclass directly."""
        config = SurrealDBConfig(
            url="ws://test:8000/rpc",
            namespace="test_ns",
            database="test_db",
            username="test_user",
            password="test_pass",
        )
        assert config.url == "ws://test:8000/rpc"
        assert config.namespace == "test_ns"
        assert config.database == "test_db"
        assert config.username == "test_user"
        assert config.password == "test_pass"


class TestRequiredEnvironmentVariables:
    """Test validation of required environment variables per mode."""

    def test_supabase_mode_requires_url(self, monkeypatch):
        """Supabase mode requires SUPABASE_URL."""
        monkeypatch.setenv("DATABASE_MODE", "supabase")
        monkeypatch.delenv("SUPABASE_URL", raising=False)
        monkeypatch.setenv("SUPABASE_SERVICE_KEY", "test-key")
        monkeypatch.setenv("PORT", "8051")

        with pytest.raises(ConfigurationError) as exc_info:
            load_environment_config()

        assert "SUPABASE_URL" in str(exc_info.value)

    def test_supabase_mode_requires_service_key(self, monkeypatch):
        """Supabase mode requires SUPABASE_SERVICE_KEY."""
        monkeypatch.setenv("DATABASE_MODE", "supabase")
        monkeypatch.setenv("SUPABASE_URL", "https://test.supabase.co")
        monkeypatch.delenv("SUPABASE_SERVICE_KEY", raising=False)
        monkeypatch.setenv("PORT", "8051")

        with pytest.raises(ConfigurationError) as exc_info:
            load_environment_config()

        assert "SUPABASE_SERVICE_KEY" in str(exc_info.value)

    def test_surrealdb_mode_requires_url(self, monkeypatch):
        """SurrealDB mode requires SURREALDB_URL."""
        monkeypatch.setenv("DATABASE_MODE", "surrealdb")
        monkeypatch.delenv("SURREALDB_URL", raising=False)
        monkeypatch.setenv("PORT", "8051")

        with pytest.raises(ConfigurationError) as exc_info:
            load_environment_config()

        assert "SURREALDB_URL" in str(exc_info.value)

    def test_hybrid_mode_requires_both(self, monkeypatch):
        """Hybrid mode requires both database credentials."""
        monkeypatch.setenv("DATABASE_MODE", "hybrid")
        monkeypatch.delenv("SUPABASE_URL", raising=False)
        monkeypatch.setenv("SUPABASE_SERVICE_KEY", "test-key")
        monkeypatch.setenv("SURREALDB_URL", "ws://localhost:8000/rpc")
        monkeypatch.setenv("PORT", "8051")

        with pytest.raises(ConfigurationError) as exc_info:
            load_environment_config()

        assert "SUPABASE_URL" in str(exc_info.value)


class TestConfigurationErrorHandling:
    """Test configuration error cases."""

    def test_missing_port_raises_error(self, monkeypatch):
        """Missing PORT environment variable raises error."""
        monkeypatch.setenv("DATABASE_MODE", "supabase")
        monkeypatch.setenv("SUPABASE_URL", "https://test.supabase.co")
        monkeypatch.setenv("SUPABASE_SERVICE_KEY", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.test")
        monkeypatch.delenv("PORT", raising=False)
        monkeypatch.delenv("ARCHON_MCP_PORT", raising=False)

        with pytest.raises(ConfigurationError) as exc_info:
            load_environment_config()

        assert "PORT" in str(exc_info.value)

    def test_invalid_port_raises_error(self, monkeypatch):
        """Invalid PORT value raises error."""
        monkeypatch.setenv("DATABASE_MODE", "supabase")
        monkeypatch.setenv("SUPABASE_URL", "https://test.supabase.co")
        monkeypatch.setenv("SUPABASE_SERVICE_KEY", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.test")
        monkeypatch.setenv("PORT", "not-a-number")

        with pytest.raises(ConfigurationError) as exc_info:
            load_environment_config()

        assert "PORT must be a valid integer" in str(exc_info.value)


class TestDatabaseModeEnum:
    """Test DatabaseMode enum."""

    def test_database_mode_values(self):
        """Test DatabaseMode enum has correct values."""
        assert DatabaseMode.SUPABASE == "supabase"
        assert DatabaseMode.SURREALDB == "surrealdb"
        assert DatabaseMode.HYBRID == "hybrid"

    def test_database_mode_comparison(self):
        """Test DatabaseMode enum comparison."""
        assert DatabaseMode.SUPABASE != DatabaseMode.SURREALDB
        assert DatabaseMode.HYBRID != DatabaseMode.SUPABASE
        mode = DatabaseMode.SUPABASE
        assert mode == "supabase"
