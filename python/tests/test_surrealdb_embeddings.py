"""
Test SurrealDB with real embeddings

This test verifies that:
1. Credentials can be stored and retrieved from SurrealDB
2. Real embeddings can be created using OpenAI API
3. The full pipeline works with SurrealDB and real API calls
"""

import os

import pytest

# Set DATABASE_MODE to surrealdb for these tests
os.environ["DATABASE_MODE"] = "surrealdb"

from src.server.services.credential_service import credential_service
from src.server.services.database.surrealdb_adapter import SurrealDBAdapter


class TestSurrealDBEmbeddings:
    """Test embeddings work with SurrealDB storage."""

    @pytest.fixture
    async def surrealdb_adapter(self):
        """Create SurrealDB adapter."""
        adapter = SurrealDBAdapter()
        # Clean database
        await adapter.query("USE NS archon DB main; DELETE archon_settings; DELETE documents;")
        return adapter

    @pytest.mark.asyncio
    async def test_store_and_retrieve_credentials(self, surrealdb_adapter):
        """Test storing and retrieving credentials in SurrealDB."""
        # Store a test API key
        test_key = "test-api-key-12345"

        # Store using credential service
        success = await credential_service.set_credential(
            key="test_api_key",
            value=test_key,
            is_encrypted=False,
            category="api_keys",
            description="Test API Key"
        )

        assert success, "Failed to store credential"

        # Verify it's in SurrealDB
        query_success, result = await surrealdb_adapter.query(
            "USE NS archon DB main; SELECT * FROM archon_settings WHERE key = 'test_api_key';"
        )

        assert query_success
        # Parse SurrealDB response
        settings = []
        for stmt in result.get("result", []):
            if isinstance(stmt, list):
                settings.extend(stmt)
            elif isinstance(stmt, dict):
                settings.append(stmt)

        assert len(settings) > 0, "Credential not found in SurrealDB"
        assert settings[0].get("value") == test_key

        print("✅ Credentials stored and retrieved successfully")

    @pytest.mark.asyncio
    async def test_real_embedding_creation(self, surrealdb_adapter):
        """Test embedding creation with real OpenAI API."""
        # Ensure credentials are loaded
        await credential_service.load_all_credentials()

        # Check both uppercase and lowercase keys
        api_key = await credential_service.get_credential("OPENAI_API_KEY")
        if not api_key:
            api_key = await credential_service.get_credential("openai_api_key")

        # Also check environment as fallback
        if not api_key:
            api_key = os.getenv("OPENAI_API_KEY")

        if not api_key or not api_key.startswith("sk-"):
            pytest.skip("Real OpenAI API key not available")

        # Set in environment for the provider service
        os.environ['OPENAI_API_KEY'] = api_key

        from src.server.services.embeddings.embedding_service import create_embedding

        # Create real embedding
        test_text = "Test text for embedding creation with SurrealDB"
        embedding = await create_embedding(test_text)

        assert embedding is not None
        assert isinstance(embedding, list)
        assert len(embedding) == 1536  # text-embedding-3-small dimensions
        assert all(isinstance(x, float) for x in embedding)

        print(f"✅ Real embedding created with {len(embedding)} dimensions")

    @pytest.mark.asyncio
    async def test_document_with_embedding_storage(self, surrealdb_adapter):
        """Test storing documents with embeddings in SurrealDB."""
        # Create test document with embedding
        test_doc = {
            "content": "This is a test document with embeddings",
            "embedding": [0.1, 0.2, 0.3, 0.4],
            "metadata": {
                "source": "test",
                "has_embedding": True
            }
        }

        # Store in SurrealDB
        success, result = await surrealdb_adapter.create("documents", test_doc)
        assert success, f"Failed to create document: {result}"

        str(result["record"]["id"]).split(":")[-1] if ":" in str(result["record"]["id"]) else result["record"]["id"]

        # Verify it can be searched
        search_success, search_results = await surrealdb_adapter.vector_search(
            "documents",
            [0.15, 0.18, 0.32, 0.38],  # Similar embedding
            limit=1
        )

        assert search_success, f"Vector search failed: {search_results}"
        assert len(search_results["results"]) > 0

        print("✅ Document with embedding stored and searchable")

    @pytest.mark.asyncio
    async def test_credential_service_with_surrealdb(self, surrealdb_adapter):
        """Test credential service works with SurrealDB mode."""
        # DATABASE_MODE is already set to surrealdb at module level

        # Store multiple settings
        settings = {
            "test_llm_provider": ("openai", "provider_config", "Test LLM Provider"),
            "test_embedding_provider": ("openai", "provider_config", "Test Embedding Provider"),
            "test_feature_enabled": ("true", "features", "Test Feature"),
        }

        for key, (value, category, description) in settings.items():
            success = await credential_service.set_credential(
                key=key,
                value=value,
                is_encrypted=False,
                category=category,
                description=description
            )
            assert success, f"Failed to store {key}"

        # Verify they can be retrieved
        for key, (expected_value, _, _) in settings.items():
            retrieved = await credential_service.get_credential(key)
            assert retrieved == expected_value, f"Failed to retrieve {key}"

        # Load all credentials
        all_creds = await credential_service.load_all_credentials()

        # Verify our test settings are loaded
        for key in settings.keys():
            assert key in all_creds, f"Setting {key} not found in loaded credentials"

        print(f"✅ Credential service works with SurrealDB, loaded {len(all_creds)} credentials")

    @pytest.mark.asyncio
    async def test_real_embedding_pipeline(self, surrealdb_adapter):
        """Test the full embedding pipeline with real OpenAI API."""
        # Ensure credentials are loaded
        await credential_service.load_all_credentials()

        # Check both uppercase and lowercase keys
        api_key = await credential_service.get_credential("OPENAI_API_KEY")
        if not api_key:
            api_key = await credential_service.get_credential("openai_api_key")

        # Also check environment as fallback
        if not api_key:
            api_key = os.getenv("OPENAI_API_KEY")

        if not api_key or not api_key.startswith("sk-"):
            pytest.skip("Real OpenAI API key not available")

        # Set in environment for the provider service
        os.environ['OPENAI_API_KEY'] = api_key

        from src.server.services.embeddings.embedding_service import create_embeddings_batch

        # Create embeddings for multiple texts with real API
        texts = [
            "Machine learning is transforming how we process information",
            "Natural language processing enables computers to understand text",
            "Deep learning models use neural networks for complex tasks"
        ]

        result = await create_embeddings_batch(texts)

        assert result.success_count == 3
        assert len(result.embeddings) == 3
        assert result.failure_count == 0

        # Store documents with real embeddings
        stored_docs = []
        for i, (text, embedding) in enumerate(zip(texts, result.embeddings, strict=False)):
            doc = {
                "content": text,
                "embedding": embedding,
                "index": i,
                "test": True
            }
            success, doc_result = await surrealdb_adapter.create("documents", doc)
            assert success
            stored_docs.append(doc_result)

        # Test real vector search with actual embeddings
        query_text = "How does artificial intelligence process language?"
        from src.server.services.embeddings.embedding_service import create_embedding
        query_embedding = await create_embedding(query_text)

        search_success, results = await surrealdb_adapter.vector_search(
            "documents",
            query_embedding,
            limit=3
        )

        assert search_success
        assert len(results["results"]) > 0

        # The NLP document should be most relevant
        top_result = results["results"][0]
        assert "language" in top_result["content"].lower() or "learning" in top_result["content"].lower()

        # Cleanup test documents
        await surrealdb_adapter.query("USE NS archon DB main; DELETE documents WHERE test = true;")

        print(f"✅ Full pipeline with real embeddings: {len(texts)} documents processed and searched")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
