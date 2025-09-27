"""
Test real OpenAI embeddings with SurrealDB storage

This test verifies that:
1. OpenAI API key is properly retrieved from SurrealDB
2. Real embeddings can be created using OpenAI API
3. Embeddings are stored and searchable in SurrealDB
"""

import os

import pytest

# Set DATABASE_MODE to surrealdb for these tests
os.environ["DATABASE_MODE"] = "surrealdb"

from src.server.services.credential_service import credential_service
from src.server.services.database.surrealdb_adapter import SurrealDBAdapter
from src.server.services.embeddings.embedding_service import create_embedding, create_embeddings_batch
from src.server.services.llm_provider_service import get_embedding_model, get_llm_client


class TestRealEmbeddingsSurrealDB:
    """Test real OpenAI embeddings with SurrealDB storage."""

    @pytest.fixture
    async def surrealdb_adapter(self):
        """Create SurrealDB adapter."""
        adapter = SurrealDBAdapter()
        # Clean test documents
        await adapter.query("USE NS archon DB main; DELETE documents WHERE test = true;")
        return adapter

    @pytest.mark.asyncio
    async def test_retrieve_openai_key_from_surrealdb(self):
        """Test that OpenAI API key can be retrieved from SurrealDB."""
        # Get API key from credential service
        api_key = await credential_service.get_credential("openai_api_key")

        assert api_key is not None, "OpenAI API key not found in SurrealDB"
        assert api_key.startswith("sk-"), f"Invalid API key format: {api_key[:10]}"

        print(f"✅ Retrieved OpenAI API key from SurrealDB: {api_key[:10]}...")

    @pytest.mark.asyncio
    async def test_provider_configuration(self):
        """Test that provider configuration is correctly retrieved."""
        # Get LLM provider config
        llm_provider = await credential_service.get_active_provider("llm")
        assert llm_provider is not None
        assert llm_provider["provider"] == "openai"
        assert llm_provider["api_key"] is not None

        # Get embedding provider config
        embedding_provider = await credential_service.get_active_provider("embedding")
        assert embedding_provider is not None
        assert embedding_provider["provider"] == "openai"
        assert embedding_provider["api_key"] is not None

        print("✅ Provider configuration correctly retrieved from SurrealDB")

    @pytest.mark.asyncio
    @pytest.mark.skipif(
        os.getenv("OPENAI_API_KEY", "sk-test-key-for-development") == "sk-test-key-for-development",
        reason="Real OpenAI API key not available"
    )
    async def test_create_single_embedding(self, surrealdb_adapter):
        """Test creating a single embedding with real OpenAI API."""
        # Create embedding
        test_text = "This is a test document for embedding creation"

        try:
            embedding = await create_embedding(test_text)

            assert embedding is not None
            assert isinstance(embedding, list)
            assert len(embedding) > 0
            assert all(isinstance(x, float) for x in embedding)

            print(f"✅ Created embedding with {len(embedding)} dimensions")

            # Store in SurrealDB
            doc = {
                "content": test_text,
                "embedding": embedding,
                "test": True,
                "metadata": {
                    "source": "test",
                    "has_embedding": True
                }
            }

            success, result = await surrealdb_adapter.create("documents", doc)
            assert success, f"Failed to store document: {result}"

            print("✅ Stored document with embedding in SurrealDB")

        except Exception as e:
            if "quota" in str(e).lower() or "api" in str(e).lower():
                pytest.skip(f"OpenAI API issue: {e}")
            raise

    @pytest.mark.asyncio
    @pytest.mark.skipif(
        os.getenv("OPENAI_API_KEY", "sk-test-key-for-development") == "sk-test-key-for-development",
        reason="Real OpenAI API key not available"
    )
    async def test_create_batch_embeddings(self, surrealdb_adapter):
        """Test creating batch embeddings with real OpenAI API."""
        test_texts = [
            "First document about machine learning",
            "Second document about natural language processing",
            "Third document about computer vision",
        ]

        try:
            result = await create_embeddings_batch(test_texts)

            assert result.success_count > 0
            assert len(result.embeddings) == result.success_count

            if result.has_failures:
                print(f"⚠️  Some embeddings failed: {result.failure_count}")
                for failure in result.failed_items:
                    print(f"   - {failure['error']}")

            print(f"✅ Created {result.success_count} embeddings successfully")

            # Store documents with embeddings
            stored_count = 0
            for text, embedding in zip(result.texts_processed, result.embeddings, strict=False):
                doc = {
                    "content": text,
                    "embedding": embedding,
                    "test": True,
                    "metadata": {
                        "source": "batch_test",
                        "has_embedding": True
                    }
                }
                success, _ = await surrealdb_adapter.create("documents", doc)
                if success:
                    stored_count += 1

            assert stored_count > 0, "Failed to store any documents"
            print(f"✅ Stored {stored_count} documents with embeddings in SurrealDB")

        except Exception as e:
            if "quota" in str(e).lower() or "api" in str(e).lower():
                pytest.skip(f"OpenAI API issue: {e}")
            raise

    @pytest.mark.asyncio
    @pytest.mark.skipif(
        os.getenv("OPENAI_API_KEY", "sk-test-key-for-development") == "sk-test-key-for-development",
        reason="Real OpenAI API key not available"
    )
    async def test_vector_search_with_real_embeddings(self, surrealdb_adapter):
        """Test vector search with real embeddings."""
        # First, create and store some documents
        test_docs = [
            "Python is a great programming language for data science",
            "JavaScript is popular for web development",
            "Machine learning models need training data",
            "Docker containers help with deployment",
        ]

        try:
            # Create embeddings
            result = await create_embeddings_batch(test_docs)

            if result.success_count == 0:
                pytest.skip("Could not create any embeddings")

            # Store documents
            doc_ids = []
            for text, embedding in zip(result.texts_processed, result.embeddings, strict=False):
                doc = {
                    "content": text,
                    "embedding": embedding,
                    "test": True,
                    "metadata": {"source": "search_test"}
                }
                success, doc_result = await surrealdb_adapter.create("documents", doc)
                if success:
                    doc_ids.append(doc_result["record"]["id"])

            print(f"✅ Stored {len(doc_ids)} documents for search testing")

            # Create query embedding
            query = "What programming language is best for machine learning?"
            query_embedding = await create_embedding(query)

            # Perform vector search
            search_success, search_results = await surrealdb_adapter.vector_search(
                "documents",
                query_embedding,
                limit=3
            )

            assert search_success, f"Vector search failed: {search_results}"
            assert len(search_results["results"]) > 0, "No search results returned"

            print(f"✅ Vector search returned {len(search_results['results'])} results")

            # Check that results are relevant
            top_result = search_results["results"][0]
            assert "content" in top_result
            print(f"   Top result: {top_result['content'][:50]}...")

            # The top result should be about Python or machine learning
            content_lower = top_result["content"].lower()
            assert any(term in content_lower for term in ["python", "machine", "learning", "data"]), \
                "Top result doesn't seem relevant to the query"

            print("✅ Search results are semantically relevant")

        except Exception as e:
            if "quota" in str(e).lower() or "api" in str(e).lower():
                pytest.skip(f"OpenAI API issue: {e}")
            raise
        finally:
            # Clean up test documents
            await surrealdb_adapter.query("USE NS archon DB main; DELETE documents WHERE test = true;")

    @pytest.mark.asyncio
    async def test_embedding_model_configuration(self):
        """Test that the correct embedding model is configured."""
        model = await get_embedding_model()

        assert model is not None
        assert model == "text-embedding-3-small", f"Unexpected model: {model}"

        print(f"✅ Correct embedding model configured: {model}")

    @pytest.mark.asyncio
    @pytest.mark.skipif(
        os.getenv("OPENAI_API_KEY", "sk-test-key-for-development") == "sk-test-key-for-development",
        reason="Real OpenAI API key not available"
    )
    async def test_llm_client_creation(self):
        """Test that LLM client can be created with SurrealDB credentials."""
        try:
            async with get_llm_client(use_embedding_provider=True) as client:
                assert client is not None

                # Try to list models to verify the client works
                models = await client.models.list()
                assert models is not None

                print("✅ Successfully created OpenAI client with SurrealDB credentials")

        except Exception as e:
            if "api" in str(e).lower() or "key" in str(e).lower():
                pytest.skip(f"OpenAI API issue: {e}")
            raise


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
