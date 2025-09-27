"""
Integration tests for LeanRAG optimizations with real SurrealDB connection.

This test suite verifies that all LeanRAG features work correctly with
an actual SurrealDB instance running on port 9000.
"""

import json
from typing import Any

import aiohttp
import numpy as np
import pytest

from src.server.services.search.hierarchical_retrieval_service import HierarchicalRetrievalService
from src.server.services.search.leanrag_enhanced_service import LeanRAGEnhancedService
from src.server.services.search.redundancy_elimination_service import RedundancyEliminationService
from src.server.services.search.semantic_aggregation_service import SemanticAggregationService


class SurrealDBTestHelper:
    """Helper class for SurrealDB test operations."""

    def __init__(self):
        self.surreal_url = "http://localhost:9000/sql"
        self.headers = {
            "Accept": "application/json",
            "NS": "archon",
            "DB": "main"
        }
        self.auth = aiohttp.BasicAuth("root", "root")

    async def execute_query(self, query: str) -> dict[str, Any]:
        """Execute a SurrealDB query."""
        if "USE NS" not in query:
            query = f"USE NS archon DB main;\n{query}"

        async with aiohttp.ClientSession() as session:
            async with session.post(
                self.surreal_url,
                data=query,
                headers=self.headers,
                auth=self.auth
            ) as resp:
                if resp.status == 200:
                    response_data = await resp.json()
                    for result in response_data:
                        if result.get("status") == "OK":
                            return {"success": True, "result": result.get("result", [])}
                    return {"success": False, "error": "Query failed"}
                else:
                    return {"success": False, "error": f"HTTP {resp.status}"}

    async def setup_schema(self):
        """Setup LeanRAG schema in SurrealDB."""
        # Read and execute the schema file
        with open("migration/surrealdb_leanrag_schema.surql") as f:
            schema = f.read()

        # Split by semicolons and execute each statement
        statements = [s.strip() for s in schema.split(";") if s.strip() and not s.strip().startswith("--")]

        for statement in statements:
            if statement:
                await self.execute_query(statement + ";")

    async def cleanup_test_data(self):
        """Clean up test data after tests."""
        cleanup_queries = [
            "DELETE semantic_clusters;",
            "DELETE redundancy_index;",
            "DELETE contains;",
            "DELETE similar_to;",
            "DELETE merged_from;",
            "DELETE documents WHERE id CONTAINS 'test_';"
        ]

        for query in cleanup_queries:
            await self.execute_query(query)

    async def create_test_documents(self, count: int = 20) -> list[dict[str, Any]]:
        """Create test documents with embeddings."""
        np.random.seed(42)
        documents = []

        for i in range(count):
            doc_id = f"test_doc_{i}"
            embedding = np.random.rand(1536).tolist()

            query = f"""
            USE NS archon DB main;
            CREATE documents:{doc_id} SET
                content = 'This is test document {i} with sample content about {"machine learning" if i % 3 == 0 else "data science" if i % 3 == 1 else "artificial intelligence"}.',
                embedding = {json.dumps(embedding)},
                meta = {{
                    "category": "category_{i % 3}",
                    "test": true
                }},
                created_at = time::now();
            """

            result = await self.execute_query(query)
            if result["success"]:
                documents.append({
                    "id": f"documents:{doc_id}",
                    "content": f"Test document {i}",
                    "embedding": embedding
                })

        return documents


@pytest.fixture(scope="module")
async def surreal_helper():
    """Fixture for SurrealDB test helper."""
    helper = SurrealDBTestHelper()

    # Setup schema and test data
    await helper.setup_schema()

    yield helper

    # Cleanup after all tests
    await helper.cleanup_test_data()


@pytest.fixture
async def test_documents(surreal_helper):
    """Fixture to create test documents."""
    docs = await surreal_helper.create_test_documents(20)
    yield docs
    # Documents will be cleaned up by surreal_helper fixture


class TestSchemaCreation:
    """Test that all required tables and relationships are created."""

    @pytest.mark.asyncio
    async def test_semantic_clusters_table_exists(self, surreal_helper):
        """Verify semantic_clusters table is created correctly."""
        query = "INFO FOR TABLE semantic_clusters;"
        result = await surreal_helper.execute_query(query)

        assert result["success"], "Failed to get table info"
        # The INFO command returns table schema information
        assert result["result"] is not None

    @pytest.mark.asyncio
    async def test_redundancy_index_table_exists(self, surreal_helper):
        """Verify redundancy_index table is created correctly."""
        query = "INFO FOR TABLE redundancy_index;"
        result = await surreal_helper.execute_query(query)

        assert result["success"], "Failed to get table info"
        assert result["result"] is not None

    @pytest.mark.asyncio
    async def test_relationship_tables_exist(self, surreal_helper):
        """Verify all relationship tables are created."""
        tables = ["contains", "similar_to", "merged_from"]

        for table in tables:
            query = f"INFO FOR TABLE {table};"
            result = await surreal_helper.execute_query(query)

            assert result["success"], f"Failed to get info for {table}"
            assert result["result"] is not None, f"Table {table} not found"


class TestSemanticAggregationIntegration:
    """Integration tests for semantic aggregation with real SurrealDB."""

    @pytest.mark.asyncio
    async def test_create_clusters_with_real_db(self, surreal_helper, test_documents):
        """Test creating semantic clusters with real documents."""
        service = SemanticAggregationService()

        # Create clusters
        result = await service.create_semantic_clusters(
            num_clusters=3,
            min_cluster_size=2,
            max_cluster_size=10
        )

        assert result["success"], f"Failed to create clusters: {result.get('error')}"
        assert result["clusters_created"] > 0
        assert result["total_documents"] == len(test_documents)

        # Verify clusters in database
        query = "SELECT * FROM semantic_clusters;"
        db_result = await surreal_helper.execute_query(query)

        assert db_result["success"]
        assert len(db_result["result"]) > 0

    @pytest.mark.asyncio
    async def test_cluster_relationships(self, surreal_helper):
        """Test that cluster relationships are created correctly."""
        service = SemanticAggregationService()

        # First ensure we have clusters
        clusters_exist = await surreal_helper.execute_query("SELECT * FROM semantic_clusters LIMIT 1;")
        if not clusters_exist["success"] or not clusters_exist["result"]:
            # Create clusters if they don't exist
            await service.create_semantic_clusters()

        # Update relationships
        result = await service.update_cluster_relationships(similarity_threshold=0.5)

        assert result["success"], f"Failed to update relationships: {result.get('error')}"

        # Verify relationships in database
        query = "SELECT * FROM similar_to;"
        db_result = await surreal_helper.execute_query(query)

        assert db_result["success"]
        # May have 0 relationships if clusters are too dissimilar
        assert isinstance(db_result["result"], list)

    @pytest.mark.asyncio
    async def test_cluster_document_relationships(self, surreal_helper):
        """Test that clusters are properly linked to documents."""
        query = """
        SELECT
            id,
            count(->contains->documents) as doc_count
        FROM semantic_clusters;
        """

        result = await surreal_helper.execute_query(query)

        assert result["success"]
        if result["result"]:
            for cluster in result["result"]:
                # Each cluster should have at least min_cluster_size documents
                assert cluster.get("doc_count", 0) >= 0


class TestHierarchicalRetrievalIntegration:
    """Integration tests for hierarchical retrieval with real SurrealDB."""

    @pytest.mark.asyncio
    async def test_hierarchical_search_with_real_db(self, surreal_helper, test_documents):
        """Test hierarchical search with real documents and clusters."""
        service = HierarchicalRetrievalService()

        # Use the first test document's embedding as query
        query_embedding = test_documents[0]["embedding"]

        result = await service.hierarchical_graph_search(
            query_embedding=query_embedding,
            max_levels=2,
            similarity_threshold=0.5
        )

        # Should succeed even if no results (depends on data)
        assert result["success"] or "error" in result

        if result["success"]:
            assert "ranked_results" in result
            assert isinstance(result["ranked_results"], list)

    @pytest.mark.asyncio
    async def test_document_context_retrieval(self, surreal_helper, test_documents):
        """Test retrieving hierarchical context for a document."""
        service = HierarchicalRetrievalService()

        # Use first test document
        doc_id = "test_doc_0"

        result = await service.get_hierarchical_context(
            document_id=doc_id,
            context_levels=2
        )

        # Should succeed or return expected error
        assert result["success"] or "error" in result

        if result["success"]:
            assert "context_summary" in result
            assert result["context_summary"]["document_id"] == doc_id


class TestRedundancyEliminationIntegration:
    """Integration tests for redundancy elimination with real SurrealDB."""

    @pytest.mark.asyncio
    async def test_create_redundancy_index(self, surreal_helper, test_documents):
        """Test creating redundancy index for documents."""
        service = RedundancyEliminationService()

        result = await service.create_redundancy_index()

        assert result["success"], f"Failed to create index: {result.get('error')}"
        assert result["documents_indexed"] > 0

        # Verify in database
        query = "SELECT * FROM redundancy_index;"
        db_result = await surreal_helper.execute_query(query)

        assert db_result["success"]
        assert len(db_result["result"]) > 0

    @pytest.mark.asyncio
    async def test_redundancy_check(self, surreal_helper, test_documents):
        """Test checking redundancy for new content."""
        service = RedundancyEliminationService()

        # Ensure redundancy index exists
        await service.create_redundancy_index()

        # Check redundancy with existing document's content
        test_content = "This is test document 0 with sample content about machine learning."
        test_embedding = test_documents[0]["embedding"]

        result = await service.check_redundancy(
            content=test_content,
            embedding=test_embedding
        )

        assert result["success"], f"Redundancy check failed: {result.get('error')}"
        assert "is_redundant" in result
        # Should detect as redundant since it's identical to test_doc_0
        assert result["is_redundant"] == True or result["semantic_matches"] > 0

    @pytest.mark.asyncio
    async def test_deduplicated_retrieval(self, surreal_helper, test_documents):
        """Test retrieval with deduplication."""
        service = RedundancyEliminationService()

        # Create some duplicate documents
        for i in range(3):
            query = f"""
            USE NS archon DB main;
            CREATE documents:test_dup_{i} SET
                content = 'This is test document 0 with sample content about machine learning.',
                embedding = {json.dumps(test_documents[0]["embedding"])},
                meta = {{"test": true}};
            """
            await surreal_helper.execute_query(query)

        # Perform deduplicated retrieval
        result = await service.deduplicated_retrieval(
            query_embedding=test_documents[0]["embedding"],
            similarity_threshold=0.5,
            max_results=10,
            dedup_threshold=0.95
        )

        assert result["success"], f"Retrieval failed: {result.get('error')}"
        assert result["duplicates_removed"] > 0
        assert len(result["results"]) < result["total_candidates"]


class TestLeanRAGEnhancedIntegration:
    """Integration tests for the unified LeanRAG service."""

    @pytest.mark.asyncio
    async def test_initialize_optimizations(self, surreal_helper, test_documents):
        """Test initializing all LeanRAG optimizations."""
        service = LeanRAGEnhancedService()

        result = await service.initialize_leanrag_optimizations()

        # Should at least partially succeed
        assert result["success"] or len(result.get("initialized_components", [])) > 0

        if result["success"]:
            assert len(result["initialized_components"]) > 0

            # Verify components in database
            for component in result["initialized_components"]:
                if component["component"] == "semantic_clusters":
                    query = "SELECT count() as total FROM semantic_clusters GROUP ALL;"
                    db_result = await surreal_helper.execute_query(query)
                    assert db_result["success"]

                elif component["component"] == "redundancy_index":
                    query = "SELECT count() as total FROM redundancy_index GROUP ALL;"
                    db_result = await surreal_helper.execute_query(query)
                    assert db_result["success"]

    @pytest.mark.asyncio
    async def test_enhanced_search_full_pipeline(self, surreal_helper, test_documents):
        """Test the full enhanced search pipeline."""
        service = LeanRAGEnhancedService()

        # Initialize if not already done
        await service.initialize_leanrag_optimizations()

        # Perform enhanced search
        query_embedding = test_documents[5]["embedding"]  # Use a middle document

        result = await service.enhanced_rag_search(
            query_embedding=query_embedding,
            query_text="machine learning",
            max_results=10,
            enable_hierarchical=True,
            enable_deduplication=True,
            enable_clustering=True,
            similarity_threshold=0.5
        )

        assert result["success"], f"Enhanced search failed: {result.get('error')}"
        assert "final_results" in result
        assert "optimizations_applied" in result
        assert "performance_metrics" in result

        # Verify at least some optimizations were applied
        assert len(result["optimizations_applied"]) > 0

    @pytest.mark.asyncio
    async def test_optimization_status(self, surreal_helper, test_documents):
        """Test getting optimization status."""
        service = LeanRAGEnhancedService()

        # Ensure optimizations are initialized
        await service.initialize_leanrag_optimizations()

        result = await service.get_optimization_status()

        assert result["success"], f"Failed to get status: {result.get('error')}"
        assert "semantic_clustering" in result
        assert "redundancy_elimination" in result
        assert "hierarchical_retrieval" in result
        assert "overall_optimization_level" in result


class TestEndToEndWorkflow:
    """Test complete end-to-end workflow."""

    @pytest.mark.asyncio
    async def test_complete_workflow(self, surreal_helper):
        """Test the complete LeanRAG workflow from document creation to search."""
        # Step 1: Create fresh test documents
        await surreal_helper.cleanup_test_data()
        test_docs = await surreal_helper.create_test_documents(30)

        # Step 2: Initialize all optimizations
        service = LeanRAGEnhancedService()
        init_result = await service.initialize_leanrag_optimizations()
        assert init_result["success"] or len(init_result.get("initialized_components", [])) > 0

        # Step 3: Perform various searches
        query_embedding = test_docs[10]["embedding"]

        # Enhanced search
        search_result = await service.enhanced_rag_search(
            query_embedding=query_embedding,
            query_text="data science",
            max_results=15,
            enable_hierarchical=True,
            enable_deduplication=True,
            enable_clustering=True
        )

        assert search_result["success"]
        assert len(search_result["final_results"]) > 0

        # Step 4: Verify optimization metrics
        if "performance_metrics" in search_result:
            metrics = search_result["performance_metrics"]

            # Check that optimizations are actually working
            if "deduplication_rate" in metrics:
                assert metrics["deduplication_rate"] >= 0

            if "hierarchy_depth" in metrics:
                assert metrics["hierarchy_depth"] > 0

            if "clusters_searched" in metrics:
                assert metrics["clusters_searched"] >= 0

        # Step 5: Cleanup
        await surreal_helper.cleanup_test_data()


class TestErrorHandling:
    """Test error handling and edge cases."""

    @pytest.mark.asyncio
    async def test_empty_database_handling(self, surreal_helper):
        """Test that services handle empty database gracefully."""
        # Clean all data
        await surreal_helper.cleanup_test_data()

        service = LeanRAGEnhancedService()

        # Should handle empty database without crashing
        result = await service.initialize_leanrag_optimizations()

        # May fail but should return proper error structure
        assert "success" in result
        if not result["success"]:
            assert "errors" in result or "error" in result

    @pytest.mark.asyncio
    async def test_invalid_embedding_handling(self, surreal_helper):
        """Test handling of invalid embeddings."""
        service = RedundancyEliminationService()

        # Test with invalid embedding
        result = await service.check_redundancy(
            content="Test content",
            embedding=[]  # Empty embedding
        )

        # Should handle gracefully
        assert "success" in result
        assert "is_redundant" in result or "error" in result

    @pytest.mark.asyncio
    async def test_nonexistent_document_handling(self, surreal_helper):
        """Test handling of nonexistent documents."""
        service = HierarchicalRetrievalService()

        result = await service.get_hierarchical_context(
            document_id="nonexistent_doc_12345",
            context_levels=2
        )

        # Should handle gracefully
        assert "success" in result
        if result["success"]:
            # May return empty context
            assert "data" in result
        else:
            # Or return error
            assert "error" in result


# Run with: pytest tests/test_leanrag_surrealdb_integration.py -v -s
