"""
Test that Archon UI API endpoints work with SurrealDB

This tests the API routes that the UI uses to save/retrieve settings.
"""

import os

import pytest

# Set DATABASE_MODE to surrealdb for these tests
os.environ["DATABASE_MODE"] = "surrealdb"

from fastapi.testclient import TestClient

from src.server.main import app


class TestUISurrealDBIntegration:
    """Test UI API endpoints with SurrealDB backend."""

    @pytest.fixture
    def client(self):
        """Create test client."""
        return TestClient(app)

    def test_health_check(self, client):
        """Test that health check works."""
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "version" in data

    def test_get_credentials_list(self, client):
        """Test getting list of credentials for Settings UI."""
        response = client.get("/api/credentials")
        assert response.status_code == 200

        credentials = response.json()
        assert isinstance(credentials, list)

        # Check that we have some credentials
        assert len(credentials) > 0

        # Check structure of credentials
        for cred in credentials:
            assert "key" in cred
            assert "value" in cred
            assert "category" in cred

        print(f"✅ Retrieved {len(credentials)} credentials from API")

    def test_set_credential(self, client):
        """Test setting a credential via API."""
        test_data = {
            "key": "test_ui_setting",
            "value": "test_value_123",
            "is_encrypted": False,
            "category": "ui_test",
            "description": "Test setting from UI"
        }

        response = client.post("/api/credentials", json=test_data)
        assert response.status_code == 200

        result = response.json()
        assert result["success"] is True

        print("✅ Successfully set credential via API")

        # Verify it can be retrieved
        response = client.get("/api/credentials")
        assert response.status_code == 200
        credentials = response.json()

        # Find our test credential
        test_cred = next((c for c in credentials if c["key"] == "test_ui_setting"), None)
        assert test_cred is not None
        assert test_cred["value"] == "test_value_123"

        print("✅ Verified credential can be retrieved")

    def test_update_credential(self, client):
        """Test updating an existing credential."""
        # First create a credential
        test_data = {
            "key": "test_update_setting",
            "value": "initial_value",
            "is_encrypted": False,
            "category": "ui_test",
            "description": "Test update"
        }

        response = client.post("/api/credentials", json=test_data)
        assert response.status_code == 200

        # Now update it
        update_data = {
            "key": "test_update_setting",
            "value": "updated_value",
            "is_encrypted": False,
            "category": "ui_test",
            "description": "Updated description"
        }

        response = client.post("/api/credentials", json=update_data)
        assert response.status_code == 200

        # Verify the update
        response = client.get("/api/credentials")
        credentials = response.json()

        updated_cred = next((c for c in credentials if c["key"] == "test_update_setting"), None)
        assert updated_cred is not None
        assert updated_cred["value"] == "updated_value"

        print("✅ Successfully updated credential via API")

    def test_get_provider_settings(self, client):
        """Test getting provider settings for UI."""
        response = client.get("/api/settings/providers")

        # This endpoint might not exist, so we'll check if it does
        if response.status_code == 404:
            pytest.skip("Provider settings endpoint not implemented")

        assert response.status_code == 200
        settings = response.json()

        assert "llm_provider" in settings or "LLM_PROVIDER" in settings
        print("✅ Retrieved provider settings")

    def test_rag_settings(self, client):
        """Test RAG strategy settings used by UI."""
        # Set a RAG setting
        rag_data = {
            "key": "TEST_RAG_SETTING",
            "value": "test_rag_value",
            "is_encrypted": False,
            "category": "rag_strategy",
            "description": "Test RAG setting"
        }

        response = client.post("/api/credentials", json=rag_data)
        assert response.status_code == 200

        # Get all credentials and filter for rag_strategy
        response = client.get("/api/credentials")
        credentials = response.json()

        rag_settings = [c for c in credentials if c.get("category") == "rag_strategy"]
        assert len(rag_settings) > 0

        # Check that our test setting is there
        test_setting = next((s for s in rag_settings if s["key"] == "TEST_RAG_SETTING"), None)
        assert test_setting is not None
        assert test_setting["value"] == "test_rag_value"

        print(f"✅ RAG settings working correctly ({len(rag_settings)} settings)")

    def test_projects_enabled_setting(self, client):
        """Test that projects_enabled setting can be toggled."""
        # Get current value
        response = client.get("/api/credentials")
        credentials = response.json()

        projects_setting = next((c for c in credentials if c["key"] == "projects_enabled"), None)
        assert projects_setting is not None

        current_value = projects_setting["value"]
        new_value = "false" if current_value == "true" else "true"

        # Toggle the value
        toggle_data = {
            "key": "projects_enabled",
            "value": new_value,
            "is_encrypted": False,
            "category": "features",
            "description": "Enable projects feature"
        }

        response = client.post("/api/credentials", json=toggle_data)
        assert response.status_code == 200

        # Verify it was toggled
        response = client.get("/api/credentials")
        credentials = response.json()

        updated_setting = next((c for c in credentials if c["key"] == "projects_enabled"), None)
        assert updated_setting["value"] == new_value

        print(f"✅ Successfully toggled projects_enabled from {current_value} to {new_value}")

    def test_openai_api_key_handling(self, client):
        """Test that OpenAI API key is handled correctly."""
        response = client.get("/api/credentials")
        credentials = response.json()

        # Check both lowercase and uppercase versions
        api_key_lower = next((c for c in credentials if c["key"] == "openai_api_key"), None)
        api_key_upper = next((c for c in credentials if c["key"] == "OPENAI_API_KEY"), None)

        assert api_key_lower is not None or api_key_upper is not None

        if api_key_lower:
            # Should be able to see the value (test key)
            assert api_key_lower["value"] is not None
            assert "sk-" in api_key_lower["value"]
            print(f"✅ OpenAI API key (lowercase) accessible: {api_key_lower['value'][:10]}...")

        if api_key_upper:
            assert api_key_upper["value"] is not None
            print(f"✅ OpenAI API key (uppercase) accessible: {api_key_upper['value'][:10]}...")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
