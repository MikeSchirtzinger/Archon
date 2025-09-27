"""
Real SurrealDB Connection Tests

These tests connect to an actual SurrealDB instance running on port 9000
to validate all database operations and GraphRAG functionality.

Prerequisites:
- SurrealDB must be running on localhost:9000
- Default credentials: root/root
"""

import uuid

import pytest

from src.server.services.database.surrealdb_adapter import SurrealDBAdapter


class TestSurrealDBRealConnection:
    """Test suite for real SurrealDB connections on port 9000."""

    @pytest.fixture
    async def surrealdb_adapter(self):
        """Create a real SurrealDB adapter."""
        adapter = SurrealDBAdapter()
        # Ensure we're using port 9000
        assert "9000" in adapter.surreal_url or "surrealdb" in adapter.surreal_url
        return adapter

    @pytest.fixture
    async def test_namespace(self):
        """Use a test namespace to avoid conflicts."""
        return f"test_{uuid.uuid4().hex[:8]}"

    @pytest.mark.asyncio
    async def test_connection_health(self, surrealdb_adapter):
        """Test that we can connect to SurrealDB on port 9000."""
        success, result = await surrealdb_adapter.health_check()

        assert success, f"Failed to connect to SurrealDB: {result}"
        assert result["status"] == "healthy"
        assert result["backend"] == "surrealdb"
        print(f"✅ Connected to SurrealDB: {result}")

    @pytest.mark.asyncio
    async def test_create_and_read_document(self, surrealdb_adapter):
        """Test creating and reading a document."""
        # Create a test document
        test_doc = {
            "content": "This is a test document for GraphRAG",
            "metadata": {
                "source": "test",
                "created_at": "2024-01-20T10:00:00Z"
            },
            "embedding": [0.1] * 4  # 4-dimensional embedding for testing
        }

        # Create document
        success, create_result = await surrealdb_adapter.create("documents", test_doc)
        assert success, f"Failed to create document: {create_result}"

        created_doc = create_result.get("record")
        assert created_doc is not None
        doc_id = created_doc.get("id")

        # Read it back
        if ":" in str(doc_id):
            # Extract just the ID part after the colon
            doc_id = str(doc_id).split(":")[-1]

        success, read_result = await surrealdb_adapter.read("documents", doc_id)
        assert success, f"Failed to read document: {read_result}"

        read_doc = read_result.get("record")
        assert read_doc["content"] == test_doc["content"]
        print(f"✅ Document created and read successfully: {doc_id}")

    @pytest.mark.asyncio
    async def test_update_document(self, surrealdb_adapter):
        """Test updating a document."""
        # Create initial document
        initial_doc = {
            "content": "Initial content",
            "version": 1
        }

        success, create_result = await surrealdb_adapter.create("documents", initial_doc)
        assert success

        doc_id = create_result["record"]["id"]
        if ":" in str(doc_id):
            doc_id = str(doc_id).split(":")[-1]

        # Update document
        updates = {
            "content": "Updated content",
            "version": 2,
            "updated_at": "2024-01-20T11:00:00Z"
        }

        success, update_result = await surrealdb_adapter.update("documents", doc_id, updates)
        assert success, f"Failed to update document: {update_result}"

        updated_doc = update_result.get("record")
        assert updated_doc["content"] == "Updated content"
        assert updated_doc["version"] == 2
        print(f"✅ Document updated successfully: {doc_id}")

    @pytest.mark.asyncio
    async def test_vector_search(self, surrealdb_adapter):
        """Test vector similarity search."""
        # Create multiple documents with embeddings
        docs = [
            {
                "content": "Machine learning and AI",
                "embedding": [0.9, 0.1, 0.1, 0.1]
            },
            {
                "content": "Database systems",
                "embedding": [0.1, 0.9, 0.1, 0.1]
            },
            {
                "content": "Graph databases and relationships",
                "embedding": [0.1, 0.1, 0.9, 0.1]
            },
            {
                "content": "Vector embeddings and similarity",
                "embedding": [0.8, 0.2, 0.1, 0.1]  # Similar to first doc
            }
        ]

        # Create all documents
        created_ids = []
        for doc in docs:
            success, result = await surrealdb_adapter.create("documents", doc)
            assert success
            created_ids.append(result["record"]["id"])

        # Search with a query embedding similar to the first document
        query_embedding = [0.85, 0.15, 0.1, 0.1]

        success, search_result = await surrealdb_adapter.vector_search(
            "documents",
            query_embedding,
            limit=3
        )

        assert success, f"Vector search failed: {search_result}"
        results = search_result.get("results", [])
        assert len(results) > 0, "No results returned from vector search"

        # Check that results are ordered by similarity
        if results and "similarity" in results[0]:
            similarities = [r.get("similarity", 0) for r in results]
            assert similarities == sorted(similarities, reverse=True), "Results not ordered by similarity"

        print(f"✅ Vector search returned {len(results)} results")

    @pytest.mark.asyncio
    async def test_graph_relationships(self, surrealdb_adapter):
        """Test creating and traversing graph relationships."""
        # Create source documents
        doc1 = await surrealdb_adapter.create("documents", {"content": "Document 1", "type": "source"})
        doc2 = await surrealdb_adapter.create("documents", {"content": "Document 2", "type": "related"})
        doc3 = await surrealdb_adapter.create("documents", {"content": "Document 3", "type": "related"})

        assert doc1[0] and doc2[0] and doc3[0]

        doc1_id = doc1[1]["record"]["id"]
        doc2_id = doc2[1]["record"]["id"]
        doc3_id = doc3[1]["record"]["id"]

        # Extract IDs
        if ":" in str(doc1_id):
            doc1_id = str(doc1_id).split(":")[-1]
        if ":" in str(doc2_id):
            doc2_id = str(doc2_id).split(":")[-1]
        if ":" in str(doc3_id):
            doc3_id = str(doc3_id).split(":")[-1]

        # Create relationships
        rel1_success, rel1 = await surrealdb_adapter.create_relationship(
            "documents", doc1_id,
            "documents", doc2_id,
            "relates_to",
            {"strength": 0.8}
        )

        rel2_success, rel2 = await surrealdb_adapter.create_relationship(
            "documents", doc2_id,
            "documents", doc3_id,
            "relates_to",
            {"strength": 0.6}
        )

        assert rel1_success, f"Failed to create relationship 1: {rel1}"
        assert rel2_success, f"Failed to create relationship 2: {rel2}"

        # Traverse graph from doc1
        traverse_success, traverse_result = await surrealdb_adapter.traverse_graph(
            doc1_id,
            relationship_type="relates_to",
            max_depth=2
        )

        assert traverse_success, f"Graph traversal failed: {traverse_result}"
        traversal = traverse_result.get("traversal", [])

        print(f"✅ Created graph with {len(traversal)} connected nodes")

    @pytest.mark.asyncio
    async def test_batch_operations(self, surrealdb_adapter):
        """Test batch creation of records."""
        # Create batch of documents
        batch_docs = [
            {"content": f"Batch document {i}", "index": i}
            for i in range(10)
        ]

        success, batch_result = await surrealdb_adapter.batch_create("documents", batch_docs)

        assert success, f"Batch creation failed: {batch_result}"
        created = batch_result.get("records", [])
        assert len(created) == 10, f"Expected 10 records, got {len(created)}"

        print(f"✅ Batch created {len(created)} documents")

    @pytest.mark.asyncio
    async def test_complex_query(self, surrealdb_adapter):
        """Test complex SurrealQL queries."""
        # Create test data
        await surrealdb_adapter.create("documents", {
            "content": "GraphRAG paper",
            "category": "research",
            "score": 95
        })
        await surrealdb_adapter.create("documents", {
            "content": "Database tutorial",
            "category": "tutorial",
            "score": 80
        })
        await surrealdb_adapter.create("documents", {
            "content": "Advanced GraphRAG",
            "category": "research",
            "score": 98
        })

        # Complex query with filtering and aggregation
        query = """
        USE NS archon DB main;
        SELECT category, COUNT() as count, math::mean(score) as avg_score
        FROM documents
        WHERE category IS NOT NULL
        GROUP BY category;
        """

        success, query_result = await surrealdb_adapter.query(query)

        assert success, f"Complex query failed: {query_result}"
        results = query_result.get("result", [])

        print(f"✅ Complex query returned {len(results)} aggregated results")

    @pytest.mark.asyncio
    async def test_delete_operations(self, surrealdb_adapter):
        """Test deletion of records."""
        # Create a document to delete
        doc = await surrealdb_adapter.create("documents", {"content": "To be deleted"})
        assert doc[0]

        doc_id = doc[1]["record"]["id"]
        if ":" in str(doc_id):
            doc_id = str(doc_id).split(":")[-1]

        # Delete the document
        success, delete_result = await surrealdb_adapter.delete("documents", doc_id)
        assert success, f"Delete failed: {delete_result}"

        # Verify it's deleted
        read_success, read_result = await surrealdb_adapter.read("documents", doc_id)
        assert not read_success or not read_result.get("record"), "Document still exists after deletion"

        print(f"✅ Document deleted successfully: {doc_id}")


class TestGraphRAGIntegration:
    """Test GraphRAG functionality with real SurrealDB."""

    @pytest.fixture
    async def surrealdb_adapter(self):
        """Create a real SurrealDB adapter."""
        adapter = SurrealDBAdapter()
        # Ensure we're using port 9000
        assert "9000" in adapter.surreal_url or "surrealdb" in adapter.surreal_url
        return adapter

    @pytest.fixture
    async def setup_graph_data(self, surrealdb_adapter):
        """Setup a knowledge graph for testing."""
        # Create main documents
        docs = {
            "main": await surrealdb_adapter.create("documents", {
                "content": "Main research paper on GraphRAG",
                "type": "paper",
                "embedding": [0.9, 0.8, 0.7, 0.6]
            }),
            "ref1": await surrealdb_adapter.create("documents", {
                "content": "Referenced paper 1",
                "type": "reference",
                "embedding": [0.8, 0.7, 0.6, 0.5]
            }),
            "ref2": await surrealdb_adapter.create("documents", {
                "content": "Referenced paper 2",
                "type": "reference",
                "embedding": [0.7, 0.6, 0.5, 0.4]
            }),
            "note": await surrealdb_adapter.create("documents", {
                "content": "Notes on implementation",
                "type": "note",
                "embedding": [0.6, 0.5, 0.4, 0.3]
            })
        }

        # Extract IDs
        doc_ids = {}
        for key, (success, result) in docs.items():
            assert success
            doc_id = result["record"]["id"]
            if ":" in str(doc_id):
                doc_id = str(doc_id).split(":")[-1]
            doc_ids[key] = doc_id

        # Create relationships
        await surrealdb_adapter.create_relationship(
            "documents", doc_ids["main"],
            "documents", doc_ids["ref1"],
            "cites",
            {"weight": 0.9}
        )

        await surrealdb_adapter.create_relationship(
            "documents", doc_ids["main"],
            "documents", doc_ids["ref2"],
            "cites",
            {"weight": 0.7}
        )

        await surrealdb_adapter.create_relationship(
            "documents", doc_ids["note"],
            "documents", doc_ids["main"],
            "describes",
            {"relevance": 0.95}
        )

        return doc_ids, surrealdb_adapter

    @pytest.mark.asyncio
    async def test_multi_hop_traversal(self, setup_graph_data):
        """Test multi-hop graph traversal."""
        doc_ids, adapter = setup_graph_data

        # Traverse from notes through main to references
        success, result = await adapter.traverse_graph(
            doc_ids["note"],
            max_depth=3
        )

        assert success, f"Multi-hop traversal failed: {result}"
        traversal = result.get("traversal", [])

        print(f"✅ Multi-hop traversal found {len(traversal)} connected documents")

    @pytest.mark.asyncio
    async def test_community_detection(self, surrealdb_adapter):
        """Test community detection in document graph."""
        # Create clusters of related documents
        clusters = [
            # ML cluster
            [
                {"content": "Deep learning basics", "topic": "ml", "embedding": [0.9, 0.1, 0.0]},
                {"content": "Neural networks", "topic": "ml", "embedding": [0.85, 0.15, 0.0]},
                {"content": "Transformers", "topic": "ml", "embedding": [0.88, 0.12, 0.0]}
            ],
            # Database cluster
            [
                {"content": "SQL fundamentals", "topic": "db", "embedding": [0.1, 0.9, 0.0]},
                {"content": "NoSQL systems", "topic": "db", "embedding": [0.15, 0.85, 0.0]},
                {"content": "Graph databases", "topic": "db", "embedding": [0.12, 0.88, 0.0]}
            ]
        ]

        # Create documents and relationships within clusters
        for cluster in clusters:
            cluster_docs = []
            for doc in cluster:
                success, result = await surrealdb_adapter.create("documents", doc)
                assert success
                cluster_docs.append(result["record"]["id"])

            # Create relationships within cluster
            for i in range(len(cluster_docs) - 1):
                doc1_id = str(cluster_docs[i]).split(":")[-1] if ":" in str(cluster_docs[i]) else cluster_docs[i]
                doc2_id = str(cluster_docs[i+1]).split(":")[-1] if ":" in str(cluster_docs[i+1]) else cluster_docs[i+1]

                await surrealdb_adapter.create_relationship(
                    "documents", doc1_id,
                    "documents", doc2_id,
                    "similar_to",
                    {"similarity": 0.9}
                )

        # Query to detect communities
        query = """
        USE NS archon DB main;
        SELECT topic, COUNT() as size
        FROM documents
        WHERE topic IS NOT NULL
        GROUP BY topic
        ORDER BY size DESC;
        """

        success, result = await surrealdb_adapter.query(query)
        assert success

        communities = result.get("result", [])
        assert len(communities) >= 2, "Should detect at least 2 communities"

        print(f"✅ Detected {len(communities)} communities in the graph")


if __name__ == "__main__":
    # Run tests with real SurrealDB connection
    pytest.main([__file__, "-v", "--tb=short"])
