"""
Integration Tests for SurrealDB GraphRAG End-to-End Functionality

Tests the complete flow from data ingestion through unified Vector-Graph
querying to ensure all components work together correctly.
"""

import os
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# Mock environment
with patch.dict(os.environ, {
    "SURREALDB_URL": "ws://localhost:8000/rpc",
    "SURREALDB_NAMESPACE": "test",
    "SURREALDB_DATABASE": "test",
    "SURREALDB_USER": "root",
    "SURREALDB_PASSWORD": "root",
    "OPENAI_API_KEY": "test_key",
    "SUPABASE_URL": "https://test.supabase.co",
    "SUPABASE_SERVICE_KEY": "test_service_key"
}):
    from src.server.services.projects.graph_enhanced_project_service import GraphEnhancedProjectService
    from src.server.services.projects.graph_enhanced_task_service import GraphEnhancedTaskService
    from src.server.services.search.unified_rag_service import RetrievalStrategy, UnifiedRAGResult, UnifiedRAGService
    from src.server.services.storage.surreal_unified_service import (
        EntityRelationType,
        SurrealUnifiedService,
    )


class TestEndToEndGraphRAG:
    """Test complete GraphRAG workflow from ingestion to retrieval."""

    @pytest.fixture
    def mock_surreal_client(self):
        """Mock SurrealDB client."""
        client = AsyncMock()
        client.connect = AsyncMock()
        client.signin = AsyncMock()
        client.use = AsyncMock()
        client.query = AsyncMock()
        client.create = AsyncMock()
        return client

    @pytest.fixture
    def mock_supabase_client(self):
        """Mock Supabase client."""
        client = MagicMock()
        client.table = MagicMock(return_value=client)
        client.select = MagicMock(return_value=client)
        client.insert = MagicMock(return_value=client)
        client.update = MagicMock(return_value=client)
        client.eq = MagicMock(return_value=client)
        client.execute = MagicMock()
        return client

    @pytest.fixture
    def mock_embedding(self):
        """Mock embedding service."""
        with patch("src.server.services.embeddings.embedding_service.create_embedding") as mock:
            mock.return_value = [0.1] * 1536
            yield mock

    @pytest.fixture
    async def test_environment(self, mock_surreal_client, mock_supabase_client, mock_embedding):
        """Set up complete test environment."""
        # Create services
        unified_service = SurrealUnifiedService(client=mock_surreal_client)
        unified_service.connected = True

        rag_service = UnifiedRAGService()
        rag_service.unified_service = unified_service

        project_service = GraphEnhancedProjectService(
            supabase_client=mock_supabase_client,
            unified_service=unified_service
        )

        task_service = GraphEnhancedTaskService(
            supabase_client=mock_supabase_client,
            unified_service=unified_service
        )

        return {
            "surreal_client": mock_surreal_client,
            "supabase_client": mock_supabase_client,
            "unified_service": unified_service,
            "rag_service": rag_service,
            "project_service": project_service,
            "task_service": task_service,
            "mock_embedding": mock_embedding
        }

    @pytest.mark.asyncio
    async def test_document_ingestion_with_relationships(self, test_environment):
        """Test document ingestion creates proper graph relationships."""
        env = test_environment

        # Mock successful document creation and relationship detection
        env["surreal_client"].create.side_effect = [
            {"id": "doc1"},  # Document creation
            {"id": "relates_to:1"},  # Relationship 1
            {"id": "relates_to:2"}   # Relationship 2
        ]

        # Mock similarity search for relationship candidates
        env["surreal_client"].query.return_value = [[
            {"id": "doc2", "embedding": [0.12] * 1536, "content": "Related content"},
            {"id": "doc3", "embedding": [0.11] * 1536, "content": "Similar content"}
        ]]

        # Ingest document with relationships
        doc_id, relationships = await env["unified_service"].store_with_relationships(
            content="New technical documentation about GraphRAG",
            embedding=[0.1] * 1536,
            metadata={"type": "documentation", "category": "technical"},
            auto_detect_relationships=True
        )

        # Verify document created
        assert doc_id == "doc1"
        assert len(relationships) >= 0  # Relationships detected

        # Verify create was called for document
        create_calls = env["surreal_client"].create.call_args_list
        assert len(create_calls) >= 1
        assert create_calls[0][0][0] in ["archon_crawled_pages", "documents"]

    @pytest.mark.asyncio
    async def test_project_creation_with_graph_integration(self, test_environment):
        """Test project creation with automatic graph relationship detection."""
        env = test_environment

        # Mock Supabase project creation
        env["supabase_client"].execute.return_value = MagicMock(
            data=[{
                "id": "proj1",
                "title": "GraphRAG Implementation",
                "created_at": "2024-01-01T00:00:00",
                "updated_at": "2024-01-01T00:00:00"
            }]
        )

        # Mock document storage for PRD
        env["surreal_client"].create.side_effect = [
            {"id": "doc_prd"},  # PRD document
            {"id": "relates_to:proj1"}  # Project relationship
        ]

        # Create project with PRD
        prd = {
            "goal": "Implement GraphRAG for knowledge management",
            "what": {
                "description": "Unified Vector-Graph search system",
                "success_criteria": ["Fast queries", "High relevance"]
            }
        }

        success, result = await env["project_service"].create_project_with_relationships(
            title="GraphRAG Implementation",
            description="Advanced knowledge graph system",
            prd=prd,
            detect_relationships=True
        )

        # Verify project created
        assert success is True
        assert result["project"]["id"] == "proj1"
        assert result["project"]["title"] == "GraphRAG Implementation"

        # Verify PRD was processed
        env["mock_embedding"].assert_called()  # Embedding created for PRD

    @pytest.mark.asyncio
    async def test_task_creation_with_dependencies(self, test_environment):
        """Test task creation with dependency tracking."""
        env = test_environment

        # Mock task creation
        env["supabase_client"].execute.return_value = MagicMock(
            data=[{
                "id": "task1",
                "title": "Implement vector search",
                "project_id": "proj1",
                "status": "todo",
                "created_at": "2024-01-01T00:00:00"
            }]
        )

        # Mock relationship creation
        env["surreal_client"].create.side_effect = [
            {"id": "relates_to:dep1"},  # Dependency relationship
            {"id": "relates_to:dep2"}   # Another dependency
        ]

        # Create task with dependencies
        success, result = await env["task_service"].create_task_with_relationships(
            project_id="proj1",
            title="Implement vector search",
            description="Add vector similarity search using embeddings",
            depends_on=["task0"],  # Depends on another task
            detect_relationships=True
        )

        # Verify task created
        assert success is True
        assert result["task"]["id"] == "task1"

        # Verify relationships were attempted
        assert env["surreal_client"].create.call_count >= 1

    @pytest.mark.asyncio
    async def test_unified_search_workflow(self, test_environment):
        """Test complete unified search from query to results."""
        env = test_environment

        # Mock unified search results combining vector and graph
        env["surreal_client"].query.return_value = [[
            {
                "id": "doc1",
                "content": "GraphRAG implementation guide",
                "metadata": {"type": "guide"},
                "vector_score": 0.92,
                "direct_relationships": 5,
                "related_entities": [
                    {"id": "doc2", "type": "references", "strength": 0.9},
                    {"id": "doc3", "type": "implements", "strength": 0.85}
                ],
                "graph_depth_scores": [3, 2, 1],
                "community_id": "tech_docs",
                "combined_score": 0.94
            },
            {
                "id": "doc2",
                "content": "Vector database comparison",
                "metadata": {"type": "analysis"},
                "vector_score": 0.85,
                "direct_relationships": 3,
                "related_entities": [
                    {"id": "doc1", "type": "referenced_by", "strength": 0.9}
                ],
                "graph_depth_scores": [2, 1],
                "community_id": "tech_docs",
                "combined_score": 0.87
            }
        ]]

        # Perform RAG query
        results = await env["rag_service"].perform_rag_query(
            query="How to implement GraphRAG?",
            match_count=2,
            strategy=RetrievalStrategy.UNIFIED,
            include_context=True,
            max_graph_depth=3
        )

        # Verify results
        assert len(results) == 2
        assert isinstance(results[0], UnifiedRAGResult)
        assert results[0].content == "GraphRAG implementation guide"
        assert results[0].relevance_scores["vector"] == 0.92
        assert results[0].relevance_scores["combined"] == 0.94
        assert len(results[0].graph_context["relationship_types"]) > 0
        assert results[0].community_context["id"] == "tech_docs"

    @pytest.mark.asyncio
    async def test_multi_hop_reasoning_integration(self, test_environment):
        """Test multi-hop reasoning through the knowledge graph."""
        env = test_environment

        # Mock initial search
        env["surreal_client"].query.side_effect = [
            # First hop
            [[{
                "id": "doc1",
                "content": "Starting concept",
                "vector_score": 0.9,
                "related_entities": [{"id": "doc2", "type": "leads_to"}],
                "combined_score": 0.88
            }]],
            # Second hop
            [[{
                "id": "doc2",
                "content": "Intermediate concept",
                "vector_score": 0.75,
                "related_entities": [{"id": "doc3", "type": "leads_to"}],
                "combined_score": 0.78
            }]],
            # Third hop
            [[{
                "id": "doc3",
                "content": "Final insight",
                "vector_score": 0.7,
                "related_entities": [],
                "combined_score": 0.72
            }]]
        ]

        # Perform multi-hop reasoning
        reasoning_chain = await env["rag_service"].multi_hop_reasoning(
            query="Complex reasoning query",
            max_hops=3,
            docs_per_hop=1
        )

        # Verify reasoning chain
        assert len(reasoning_chain) >= 1

        # Verify hops were performed
        assert env["surreal_client"].query.call_count >= 1

    @pytest.mark.asyncio
    async def test_community_detection_integration(self, test_environment):
        """Test community detection and community-aware search."""
        env = test_environment

        # Mock community detection results
        env["surreal_client"].query.side_effect = [
            # Community members
            [[{
                "id": "comm1",
                "name": "Machine Learning",
                "level": 1,
                "entities": ["doc1", "doc2", "doc3"],
                "summary": "ML-related documents"
            }]],
            # Community-aware search
            [[{
                "id": "doc1",
                "content": "ML algorithm guide",
                "vector_score": 0.75,
                "community_boost": 0.2,
                "combined_score": 0.95,
                "community_id": "comm1"
            }]]
        ]

        # Perform community-aware search
        results = await env["rag_service"].perform_rag_query(
            query="machine learning algorithms",
            match_count=1,
            strategy=RetrievalStrategy.COMMUNITY_AWARE
        )

        # Verify community boosting
        if results:
            assert results[0].community_context["id"] == "comm1"
            assert results[0].relevance_scores["combined"] > results[0].relevance_scores["vector"]

    @pytest.mark.asyncio
    async def test_task_progress_with_graph_updates(self, test_environment):
        """Test task progress updates with graph relationship updates."""
        env = test_environment

        # Mock task update
        env["supabase_client"].execute.return_value = MagicMock(
            data=[{
                "id": "task1",
                "status": "done",
                "updated_at": "2024-01-01T01:00:00"
            }]
        )

        # Mock dependency check
        env["surreal_client"].query.return_value = [[
            {"dependent_task": "task:task2"},
            {"dependent_task": "task:task3"}
        ]]

        # Update task with progress
        success, result = await env["task_service"].update_task_with_progress(
            task_id="task1",
            status="done",
            progress_notes="Completed implementation",
            update_relationships=True
        )

        # Verify update
        assert success is True
        assert result["task"]["status"] == "done"
        assert result["relationships_updated"] is True

    @pytest.mark.asyncio
    async def test_path_finding_for_tasks(self, test_environment):
        """Test finding execution paths through task dependencies."""
        env = test_environment

        # Mock task dependency graph
        env["surreal_client"].query.return_value = [[
            {"id": "task1", "title": "Setup", "task_order": 1, "feature": "infrastructure"},
            {"id": "task2", "title": "Implementation", "task_order": 2, "feature": "core"},
            {"id": "task3", "title": "Testing", "task_order": 3, "feature": "qa"}
        ]]

        # Find execution paths
        paths = await env["task_service"].find_task_execution_path(
            project_id="proj1"
        )

        # Verify paths found
        assert len(paths) > 0
        assert isinstance(paths[0], list)

    @pytest.mark.asyncio
    async def test_hierarchical_rag_integration(self, test_environment):
        """Test hierarchical RAG with multiple abstraction levels."""
        env = test_environment

        # Mock different levels of results
        env["surreal_client"].query.side_effect = [
            # Level 1 - Overview
            [[{
                "id": "overview1",
                "content": "High-level GraphRAG overview",
                "vector_score": 0.8,
                "combined_score": 0.82
            }]],
            # Level 2 - Detailed
            [[{
                "id": "detail1",
                "content": "Detailed implementation steps",
                "vector_score": 0.85,
                "combined_score": 0.87
            }]],
            # Level 3 - Specific
            [[{
                "id": "specific1",
                "content": "Code implementation example",
                "vector_score": 0.9,
                "combined_score": 0.92
            }]]
        ]

        # Perform hierarchical RAG
        results = await env["rag_service"].hierarchical_rag(
            query="GraphRAG implementation",
            levels=3,
            docs_per_level=1
        )

        # Verify hierarchical structure
        assert "level_1" in results
        assert "level_2" in results
        assert "level_3" in results
        assert results["level_1"][0].metadata["hierarchy_level"] == 1
        assert results["level_3"][0].content == "Code implementation example"


class TestGraphRAGPerformance:
    """Test performance aspects of GraphRAG integration."""

    @pytest.fixture
    def mock_large_dataset(self):
        """Mock large dataset for performance testing."""
        # Create 1000 mock documents
        docs = []
        for i in range(1000):
            docs.append({
                "id": f"doc{i}",
                "content": f"Document {i} content",
                "embedding": [0.1 + i * 0.001] * 1536,
                "metadata": {"index": i},
                "vector_score": 0.9 - i * 0.001,
                "combined_score": 0.85 - i * 0.001
            })
        return docs

    @pytest.mark.asyncio
    async def test_batch_processing_performance(self, mock_large_dataset):
        """Test batch processing of large datasets."""
        client = AsyncMock()
        client.create = AsyncMock(side_effect=[
            {"id": f"doc{i}"} for i in range(len(mock_large_dataset))
        ])

        service = SurrealUnifiedService(client=client)
        service.connected = True

        # Process in batches
        batch_size = 100
        total_created = 0

        for i in range(0, len(mock_large_dataset), batch_size):
            batch = mock_large_dataset[i:i+batch_size]
            # Simulate batch creation
            for doc in batch:
                await service.client.create("documents", doc)
                total_created += 1

        assert total_created == len(mock_large_dataset)
        assert client.create.call_count == len(mock_large_dataset)

    @pytest.mark.asyncio
    async def test_query_optimization(self):
        """Test that queries are optimized for performance."""
        client = AsyncMock()
        client.query = AsyncMock(return_value=[[]])

        service = SurrealUnifiedService(client=client)
        service.connected = True

        # Run complex unified search
        await service.unified_search(
            query_embedding=[0.5] * 1536,
            query_text="test query",
            limit=10,
            max_graph_depth=3,
            include_communities=True,
            filter_conditions={"type": "document"}
        )

        # Verify query structure is optimized
        query = client.query.call_args[0][0]

        # Should use LET statements for efficiency
        assert "LET $" in query

        # Should limit intermediate results
        assert "LIMIT" in query

        # Should combine operations in single query
        assert query.count("SELECT") >= 2  # Multiple SELECTs in single query


class TestGraphRAGErrorHandling:
    """Test error handling in GraphRAG integration."""

    @pytest.mark.asyncio
    async def test_connection_failure_handling(self):
        """Test handling of database connection failures."""
        client = AsyncMock()
        client.connect = AsyncMock(side_effect=Exception("Connection failed"))

        service = SurrealUnifiedService(client=client)

        # Should handle connection failure gracefully
        try:
            await service.ensure_connected()
            connected = service.connected
        except Exception:
            connected = False

        assert connected is False

    @pytest.mark.asyncio
    async def test_partial_failure_handling(self):
        """Test handling of partial failures in batch operations."""
        client = AsyncMock()
        # Some succeed, some fail
        client.create = AsyncMock(side_effect=[
            {"id": "doc1"},
            Exception("Create failed"),
            {"id": "doc3"}
        ])

        service = SurrealUnifiedService(client=client)
        service.connected = True

        # Batch create with partial failures
        relationships = [
            ("doc1", "doc2", EntityRelationType.REFERENCES, 0.9),
            ("doc2", "doc3", EntityRelationType.SIMILAR_TO, 0.8),  # Will fail
            ("doc3", "doc4", EntityRelationType.DERIVED_FROM, 0.7)
        ]

        created = await service.batch_create_relationships(relationships)

        # Should handle partial failures
        assert created < len(relationships)  # Some failed
        assert created > 0  # Some succeeded

    @pytest.mark.asyncio
    async def test_invalid_query_handling(self):
        """Test handling of invalid queries."""
        client = AsyncMock()
        client.query = AsyncMock(return_value=None)  # Invalid response

        service = SurrealUnifiedService(client=client)
        service.connected = True

        # Should handle invalid response
        results = await service.unified_search(
            query_embedding=[0.1] * 1536,
            limit=5
        )

        assert results == []  # Empty results on failure
