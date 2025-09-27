"""
Test full crawl-to-embedding pipeline with SurrealDB

This test simulates the complete workflow:
1. Store credentials in SurrealDB
2. Create documents
3. Generate embeddings (mocked)
4. Store in SurrealDB
5. Perform vector search
"""

import os
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# Set DATABASE_MODE to surrealdb for these tests
os.environ["DATABASE_MODE"] = "surrealdb"

from src.server.services.credential_service import credential_service
from src.server.services.database.surrealdb_adapter import SurrealDBAdapter
from src.server.services.embeddings.embedding_service import create_embeddings_batch


class TestFullPipelineSurrealDB:
    """Test complete pipeline with SurrealDB."""

    @pytest.fixture
    async def surrealdb_adapter(self):
        """Create SurrealDB adapter."""
        adapter = SurrealDBAdapter()
        # Clean test data
        await adapter.query("USE NS archon DB main; DELETE documents WHERE source = 'pipeline_test';")
        await adapter.query("USE NS archon DB main; DELETE sources WHERE name = 'test_website';")
        return adapter

    @pytest.mark.asyncio
    async def test_full_pipeline_workflow(self, surrealdb_adapter):
        """Test the complete crawl-to-search pipeline."""

        # Step 1: Verify credentials are available
        print("\n📋 Step 1: Verifying credentials...")
        api_key = await credential_service.get_credential("OPENAI_API_KEY")
        assert api_key is not None, "API key not found"
        print(f"   ✅ API key retrieved: {api_key[:10]}...")

        # Step 2: Simulate creating a source (website crawl)
        print("\n🌐 Step 2: Creating source...")
        source_data = {
            "name": "test_website",
            "url": "https://example.com",
            "type": "website",
            "metadata": {
                "crawled_at": "2024-01-01T00:00:00Z",
                "page_count": 3
            }
        }

        success, source_result = await surrealdb_adapter.create("sources", source_data)
        assert success, f"Failed to create source: {source_result}"
        source_id = source_result["record"]["id"]
        print(f"   ✅ Source created: {source_id}")

        # Step 3: Simulate document chunks from crawl
        print("\n📄 Step 3: Creating document chunks...")
        test_documents = [
            {
                "content": "Introduction to machine learning and artificial intelligence",
                "metadata": {
                    "source": "pipeline_test",
                    "source_id": str(source_id),
                    "page_url": "https://example.com/intro",
                    "chunk_index": 0
                }
            },
            {
                "content": "Deep learning models use neural networks with multiple layers",
                "metadata": {
                    "source": "pipeline_test",
                    "source_id": str(source_id),
                    "page_url": "https://example.com/deep-learning",
                    "chunk_index": 1
                }
            },
            {
                "content": "Natural language processing enables computers to understand text",
                "metadata": {
                    "source": "pipeline_test",
                    "source_id": str(source_id),
                    "page_url": "https://example.com/nlp",
                    "chunk_index": 2
                }
            }
        ]

        # Step 4: Generate embeddings (mocked)
        print("\n🔢 Step 4: Generating embeddings...")
        with patch("src.server.services.embeddings.embedding_service.get_llm_client") as mock_get_client:
            # Mock the OpenAI client
            mock_client = AsyncMock()
            mock_client.embeddings = MagicMock()

            # Create mock embeddings with different values for each doc
            def create_mock_response(input_texts, **kwargs):
                mock_data = []
                for i, text in enumerate(input_texts if isinstance(input_texts, list) else [input_texts]):
                    # Create unique embeddings for each document
                    base_value = 0.1 * (i + 1)
                    embedding = [base_value + j * 0.01 for j in range(128)]  # 128-dim embeddings
                    mock_data.append(MagicMock(embedding=embedding))

                response = MagicMock()
                response.data = mock_data
                return response

            mock_client.embeddings.create = AsyncMock(side_effect=create_mock_response)
            mock_get_client.return_value.__aenter__.return_value = mock_client

            # Generate embeddings
            texts = [doc["content"] for doc in test_documents]
            result = await create_embeddings_batch(texts)

            assert result.success_count == len(texts), f"Failed to generate all embeddings: {result.failure_count} failed"
            print(f"   ✅ Generated {result.success_count} embeddings")

        # Step 5: Store documents with embeddings in SurrealDB
        print("\n💾 Step 5: Storing documents with embeddings...")
        stored_docs = []
        for doc, embedding in zip(test_documents, result.embeddings, strict=False):
            doc_with_embedding = {
                **doc,
                "embedding": embedding,
                "has_embedding": True
            }

            success, doc_result = await surrealdb_adapter.create("documents", doc_with_embedding)
            assert success, f"Failed to store document: {doc_result}"
            stored_docs.append(doc_result["record"])

        print(f"   ✅ Stored {len(stored_docs)} documents with embeddings")

        # Step 6: Create graph relationships
        print("\n🔗 Step 6: Creating graph relationships...")
        # Link documents to source
        for doc in stored_docs:
            relationship = {
                "from": f"documents:{doc['id'].split(':')[-1]}",
                "to": f"sources:{source_id.split(':')[-1]}",
                "type": "BELONGS_TO"
            }

            query = f"""
                USE NS archon DB main;
                RELATE {relationship['from']} -> belongs_to -> {relationship['to']};
            """

            success, _ = await surrealdb_adapter.query(query)
            assert success, "Failed to create relationship"

        print(f"   ✅ Created {len(stored_docs)} document-source relationships")

        # Step 7: Perform vector search
        print("\n🔍 Step 7: Performing vector search...")
        # Create a query embedding (similar to first document)
        query_embedding = [0.12 + j * 0.01 for j in range(128)]  # Similar to first doc

        search_success, search_results = await surrealdb_adapter.vector_search(
            "documents",
            query_embedding,
            limit=2
        )

        assert search_success, f"Vector search failed: {search_results}"
        assert len(search_results["results"]) > 0, "No search results returned"

        print(f"   ✅ Vector search returned {len(search_results['results'])} results")

        # Verify top result is relevant
        top_result = search_results["results"][0]
        assert "machine learning" in top_result["content"].lower() or \
               "artificial intelligence" in top_result["content"].lower(), \
               "Top result doesn't seem relevant"

        print(f"   📝 Top result: {top_result['content'][:50]}...")

        # Step 8: Test graph-enhanced search
        print("\n🕸️ Step 8: Testing graph-enhanced search...")
        graph_query = """
            USE NS archon DB main;
            SELECT *,
                   ->belongs_to->sources AS source_info
            FROM documents
            WHERE source = 'pipeline_test'
            LIMIT 5;
        """

        success, graph_results = await surrealdb_adapter.query(graph_query)
        assert success, "Graph query failed"

        # Parse results
        docs_with_source = []
        for stmt in graph_results.get("result", []):
            if isinstance(stmt, list):
                docs_with_source.extend(stmt)
            elif isinstance(stmt, dict):
                docs_with_source.append(stmt)

        assert len(docs_with_source) > 0, "No documents with source info found"
        print(f"   ✅ Retrieved {len(docs_with_source)} documents with source relationships")

        # Cleanup
        print("\n🧹 Cleaning up test data...")
        await surrealdb_adapter.query("USE NS archon DB main; DELETE documents WHERE source = 'pipeline_test';")
        await surrealdb_adapter.query("USE NS archon DB main; DELETE sources WHERE name = 'test_website';")

        print("\n✅ Full pipeline test completed successfully!")
        print("   - Credentials retrieved from SurrealDB")
        print("   - Source and documents created")
        print("   - Embeddings generated and stored")
        print("   - Vector search working")
        print("   - Graph relationships established")
        print("   - Graph-enhanced queries functional")

    @pytest.mark.asyncio
    async def test_batch_processing_performance(self, surrealdb_adapter):
        """Test batch processing performance with larger dataset."""
        print("\n⚡ Testing batch processing performance...")

        # Create a larger batch of documents
        num_docs = 50
        test_docs = []
        for i in range(num_docs):
            test_docs.append({
                "content": f"Document {i}: This is test content about topic {i % 10}",
                "metadata": {
                    "source": "pipeline_test",
                    "doc_index": i,
                    "topic": f"topic_{i % 10}"
                }
            })

        # Mock embeddings generation
        with patch("src.server.services.embeddings.embedding_service.get_llm_client") as mock_get_client:
            mock_client = AsyncMock()
            mock_client.embeddings = MagicMock()

            def create_batch_mock(input_texts, **kwargs):
                mock_data = []
                for i in range(len(input_texts) if isinstance(input_texts, list) else 1):
                    embedding = [0.1 * (i % 10) + j * 0.001 for j in range(128)]
                    mock_data.append(MagicMock(embedding=embedding))
                return MagicMock(data=mock_data)

            mock_client.embeddings.create = AsyncMock(side_effect=create_batch_mock)
            mock_get_client.return_value.__aenter__.return_value = mock_client

            # Process in batches
            import time
            start_time = time.time()

            texts = [doc["content"] for doc in test_docs]
            result = await create_embeddings_batch(texts)

            embedding_time = time.time() - start_time

            assert result.success_count == num_docs
            print(f"   ✅ Generated {result.success_count} embeddings in {embedding_time:.2f}s")

            # Store documents
            start_time = time.time()
            stored_count = 0

            for doc, embedding in zip(test_docs, result.embeddings, strict=False):
                doc_with_embedding = {
                    **doc,
                    "embedding": embedding
                }

                success, _ = await surrealdb_adapter.create("documents", doc_with_embedding)
                if success:
                    stored_count += 1

            storage_time = time.time() - start_time

            assert stored_count == num_docs
            print(f"   ✅ Stored {stored_count} documents in {storage_time:.2f}s")
            print(f"   📊 Average: {storage_time/num_docs:.3f}s per document")

            # Cleanup
            await surrealdb_adapter.query("USE NS archon DB main; DELETE documents WHERE source = 'pipeline_test';")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
