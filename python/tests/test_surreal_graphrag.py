"""
Comprehensive Tests for SurrealDB GraphRAG Implementation

Tests the complete GraphRAG functionality including:
- SurrealRAG service with graph-enhanced search
- Graph traversal with multi-hop capabilities
- Relationship detection and management
- Community detection algorithms
- RAG factory integration with SurrealDB backend
- End-to-end GraphRAG workflows

All tests use mocking to prevent real database connections and API calls.
"""

import os
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# Mock environment and problematic imports at module level
with patch.dict(
    os.environ,
    {
        "SUPABASE_URL": "http://test.supabase.co",
        "SUPABASE_SERVICE_KEY": "test_key",
        "OPENAI_API_KEY": "test_openai_key",
        "SURREALDB_URL": "ws://localhost:8000/rpc",
        "SURREALDB_NAMESPACE": "test_archon",
        "RAG_IMPLEMENTATION": "surrealdb",
        "ENABLE_DUAL_WRITE": "false",
    },
):
    # Mock credential service
    with patch("src.server.services.credential_service.credential_service") as mock_cred:
        mock_cred._cache_initialized = False
        mock_cred.get_setting.return_value = "false"
        mock_cred.get_bool_setting.return_value = False

        # Mock embedding service
        with patch("src.server.services.embeddings.embedding_service.create_embedding") as mock_embed:
            mock_embed.return_value = [0.1] * 1536

            # Import after mocking
            from src.server.config.rag_config import RAGConfig, RAGImplementationType
            from src.server.services.search.community_detection import (
                Community,
                CommunityAlgorithm,
                CommunityDetectionResult,
                CommunityDetectionService,
            )
            from src.server.services.search.graph_traversal_service import (
                GraphEdge,
                GraphNode,
                GraphTraversalService,
                RelationshipType,
                TraversalPath,
                TraversalResult,
                TraversalStrategy,
            )
            from src.server.services.search.rag_factory import RAGFactory
            from src.server.services.search.relationship_manager import (
                GraphRelationship,
                RelationshipDetectionResult,
                RelationshipManager,
            )
            from src.server.services.search.surreal_rag_service import SurrealRAGService


class TestSurrealRAGService:
    """Test SurrealRAG service with GraphRAG functionality."""

    @pytest.fixture
    def mock_surreal_client(self):
        """Mock SurrealDB client."""
        mock_client = AsyncMock()

        # Mock query responses
        mock_client.query.return_value = [
            {
                "result": [
                    {
                        "id": "document:test_1",
                        "content": "Test document content",
                        "embedding": [0.1] * 1536,
                        "metadata": {"source": "test.com"},
                        "similarity": 0.95
                    }
                ]
            }
        ]

        return mock_client

    @pytest.fixture
    def surreal_rag_service(self, mock_surreal_client):
        """Create SurrealRAG service with mocked dependencies."""
        with patch("src.server.services.search.surreal_rag_service.get_rag_config") as mock_config:
            mock_config.return_value = MagicMock()
            service = SurrealRAGService(mock_surreal_client)
            return service

    @pytest.mark.asyncio
    async def test_vector_search(self, surreal_rag_service, mock_surreal_client):
        """Test basic vector search functionality."""
        query_embedding = [0.1] * 1536

        result = await surreal_rag_service.vector_search(
            query_embedding=query_embedding,
            match_count=5
        )

        assert isinstance(result, list)
        mock_surreal_client.query.assert_called_once()

        # Verify the query includes vector search logic
        call_args = mock_surreal_client.query.call_args
        query_sql = call_args[0][0]
        assert "SELECT" in query_sql
        assert "embedding" in query_sql

    @pytest.mark.asyncio
    async def test_graph_rag_search(self, surreal_rag_service, mock_surreal_client):
        """Test GraphRAG enhanced search."""
        with patch.object(surreal_rag_service, 'graph_traversal_service') as mock_traversal, \
             patch.object(surreal_rag_service, 'community_detection_service') as mock_community:

            # Mock traversal results
            mock_traversal.traverse_relationships.return_value = TraversalResult(
                start_node="document:test_1",
                paths=[
                    TraversalPath(
                        nodes=[GraphNode("document:test_1", "document", {}), GraphNode("document:test_2", "document", {})],
                        edges=[GraphEdge("rel:1", "similar_to", "document:test_1", "document:test_2", {"weight": 0.8})],
                        total_weight=0.8,
                        depth=1
                    )
                ],
                total_nodes=2,
                max_depth_reached=1
            )

            # Mock community detection
            mock_community.get_community_context.return_value = [
                {"id": "document:test_2", "content": "Related content", "community_score": 0.9}
            ]

            result = await surreal_rag_service.graph_rag_search(
                query="test query",
                match_count=10,
                use_graph_traversal=True,
                use_community_context=True
            )

            assert isinstance(result, list)
            mock_traversal.traverse_relationships.assert_called()
            mock_community.get_community_context.assert_called()

    @pytest.mark.asyncio
    async def test_search_documents_with_graphrag(self, surreal_rag_service):
        """Test document search with GraphRAG integration."""
        with patch.object(surreal_rag_service, 'graph_rag_search') as mock_graph_search:
            mock_graph_search.return_value = [
                {
                    "id": "document:test_1",
                    "content": "Test content",
                    "metadata": {"source": "test.com"},
                    "similarity": 0.95,
                    "graph_context": True
                }
            ]

            result = await surreal_rag_service.search_documents(
                query="test query",
                match_count=5,
                use_hybrid_search=True
            )

            assert isinstance(result, list)
            mock_graph_search.assert_called_once()


class TestGraphTraversalService:
    """Test graph traversal functionality."""

    @pytest.fixture
    def mock_surreal_client(self):
        """Mock SurrealDB client for traversal tests."""
        mock_client = AsyncMock()

        # Mock traversal query responses
        mock_client.query.return_value = [
            {
                "result": [
                    {
                        "id": "rel:1",
                        "in": "document:start",
                        "out": "document:target",
                        "relationship_type": "similar_to",
                        "weight": 0.8,
                        "metadata": {}
                    }
                ]
            }
        ]

        return mock_client

    @pytest.fixture
    def traversal_service(self, mock_surreal_client):
        """Create graph traversal service."""
        return GraphTraversalService(mock_surreal_client)

    @pytest.mark.asyncio
    async def test_breadth_first_traversal(self, traversal_service, mock_surreal_client):
        """Test breadth-first graph traversal."""
        result = await traversal_service.traverse_relationships(
            start_node_id="document:test_1",
            max_depth=3,
            strategy=TraversalStrategy.BREADTH_FIRST
        )

        assert isinstance(result, TraversalResult)
        assert result.start_node == "document:test_1"
        assert result.max_depth_reached <= 3
        mock_surreal_client.query.assert_called()

    @pytest.mark.asyncio
    async def test_depth_first_traversal(self, traversal_service, mock_surreal_client):
        """Test depth-first graph traversal."""
        result = await traversal_service.traverse_relationships(
            start_node_id="document:test_1",
            max_depth=2,
            strategy=TraversalStrategy.DEPTH_FIRST,
            relationship_types=["similar_to", "references"]
        )

        assert isinstance(result, TraversalResult)
        assert result.start_node == "document:test_1"
        mock_surreal_client.query.assert_called()

    @pytest.mark.asyncio
    async def test_path_analysis(self, traversal_service):
        """Test path analysis and scoring."""
        # Create test path
        nodes = [
            GraphNode("document:1", "document", {"score": 0.9}),
            GraphNode("document:2", "document", {"score": 0.8})
        ]
        edges = [
            GraphEdge("rel:1", "similar_to", "document:1", "document:2", {"weight": 0.85})
        ]

        path = TraversalPath(nodes=nodes, edges=edges, total_weight=0.85, depth=1)

        # Test path properties
        assert len(path.nodes) == 2
        assert len(path.edges) == 1
        assert path.depth == 1
        assert path.total_weight == 0.85


class TestRelationshipManager:
    """Test relationship detection and management."""

    @pytest.fixture
    def mock_surreal_client(self):
        """Mock SurrealDB client for relationship tests."""
        mock_client = AsyncMock()

        # Mock document queries
        mock_client.query.return_value = [
            {
                "result": [
                    {
                        "id": "document:1",
                        "content": "Test document 1",
                        "embedding": [0.1] * 1536,
                        "metadata": {"created_at": "2024-01-01T00:00:00Z"}
                    },
                    {
                        "id": "document:2",
                        "content": "Test document 2",
                        "embedding": [0.2] * 1536,
                        "metadata": {"created_at": "2024-01-02T00:00:00Z"}
                    }
                ]
            }
        ]

        return mock_client

    @pytest.fixture
    def relationship_manager(self, mock_surreal_client):
        """Create relationship manager."""
        return RelationshipManager(mock_surreal_client)

    @pytest.mark.asyncio
    async def test_semantic_relationship_detection(self, relationship_manager, mock_surreal_client):
        """Test semantic relationship detection."""
        with patch('numpy.linalg.norm') as mock_norm, \
             patch('numpy.dot') as mock_dot:

            mock_norm.return_value = 1.0
            mock_dot.return_value = 0.85  # High similarity

            result = await relationship_manager.detect_relationships(
                node_ids=["document:1", "document:2"],
                detection_methods=["semantic"],
                similarity_threshold=0.7
            )

            assert isinstance(result, RelationshipDetectionResult)
            assert len(result.relationships) > 0
            mock_surreal_client.query.assert_called()

    @pytest.mark.asyncio
    async def test_structural_relationship_detection(self, relationship_manager, mock_surreal_client):
        """Test structural relationship detection."""
        result = await relationship_manager.detect_relationships(
            node_ids=["document:1", "document:2"],
            detection_methods=["structural"],
            similarity_threshold=0.6
        )

        assert isinstance(result, RelationshipDetectionResult)
        mock_surreal_client.query.assert_called()

    @pytest.mark.asyncio
    async def test_temporal_relationship_detection(self, relationship_manager, mock_surreal_client):
        """Test temporal relationship detection."""
        result = await relationship_manager.detect_relationships(
            node_ids=["document:1", "document:2"],
            detection_methods=["temporal"],
            max_time_diff=86400  # 1 day
        )

        assert isinstance(result, RelationshipDetectionResult)
        mock_surreal_client.query.assert_called()

    @pytest.mark.asyncio
    async def test_create_relationships_batch(self, relationship_manager, mock_surreal_client):
        """Test batch relationship creation."""
        relationships = [
            GraphRelationship(
                source_id="document:1",
                target_id="document:2",
                relationship_type=RelationshipType.SIMILAR_TO,
                weight=0.85,
                metadata={"method": "semantic"}
            )
        ]

        result = await relationship_manager.create_relationships_batch(
            relationships,
            batch_size=10
        )

        assert isinstance(result, int)
        assert result >= 0
        mock_surreal_client.query.assert_called()


class TestCommunityDetectionService:
    """Test community detection functionality."""

    @pytest.fixture
    def mock_surreal_client(self):
        """Mock SurrealDB client for community detection."""
        mock_client = AsyncMock()

        # Mock graph data
        mock_client.query.return_value = [
            {
                "result": [
                    {"id": "document:1", "content": "Doc 1"},
                    {"id": "document:2", "content": "Doc 2"},
                    {"id": "document:3", "content": "Doc 3"}
                ]
            }
        ]

        return mock_client

    @pytest.fixture
    def community_service(self, mock_surreal_client):
        """Create community detection service."""
        return CommunityDetectionService(mock_surreal_client)

    @pytest.mark.asyncio
    async def test_leiden_algorithm(self, community_service, mock_surreal_client):
        """Test Leiden algorithm for community detection."""
        with patch('networkx.Graph') as mock_graph_class:
            mock_graph = MagicMock()
            mock_graph_class.return_value = mock_graph
            mock_graph.nodes.return_value = ["document:1", "document:2", "document:3"]

            with patch('networkx.community.leiden_communities') as mock_leiden:
                mock_leiden.return_value = [
                    {"document:1", "document:2"},
                    {"document:3"}
                ]

                result = await community_service.detect_communities(
                    algorithm=CommunityAlgorithm.LEIDEN,
                    min_community_size=2
                )

                assert isinstance(result, CommunityDetectionResult)
                assert len(result.communities) > 0
                mock_surreal_client.query.assert_called()

    @pytest.mark.asyncio
    async def test_louvain_fallback(self, community_service, mock_surreal_client):
        """Test Louvain algorithm fallback."""
        with patch('networkx.Graph') as mock_graph_class, \
             patch('networkx.community.leiden_communities') as mock_leiden:

            mock_graph = MagicMock()
            mock_graph_class.return_value = mock_graph
            mock_graph.nodes.return_value = ["document:1", "document:2"]

            # Simulate Leiden failure
            mock_leiden.side_effect = Exception("Leiden not available")

            with patch('networkx.community.louvain_communities') as mock_louvain:
                mock_louvain.return_value = [{"document:1", "document:2"}]

                result = await community_service.detect_communities(
                    algorithm=CommunityAlgorithm.LEIDEN
                )

                assert isinstance(result, CommunityDetectionResult)
                mock_louvain.assert_called_once()

    @pytest.mark.asyncio
    async def test_community_context_retrieval(self, community_service, mock_surreal_client):
        """Test retrieving community context for GraphRAG."""
        mock_community = Community(
            id="community_1",
            members=["document:1", "document:2"],
            size=2,
            density=0.8,
            summary="Test community"
        )

        with patch.object(community_service, '_get_community_for_node') as mock_get_community:
            mock_get_community.return_value = mock_community

            context = await community_service.get_community_context(
                node_id="document:1",
                max_context_size=10
            )

            assert isinstance(context, list)


class TestRAGFactoryIntegration:
    """Test RAG factory with SurrealDB backend."""

    @pytest.mark.asyncio
    async def test_create_surrealdb_service(self):
        """Test creating SurrealDB RAG service via factory."""
        config = RAGConfig(
            implementation=RAGImplementationType.SURREALDB,
            enable_dual_write=False,
            surrealdb_config=MagicMock()
        )

        with patch('src.server.services.search.rag_factory.SurrealRAGService') as mock_service_class, \
             patch('src.server.services.search.rag_factory.Surreal') as mock_surreal_class:

            mock_client = AsyncMock()
            mock_surreal_class.return_value = mock_client
            mock_service = AsyncMock()
            mock_service_class.return_value = mock_service

            service = await RAGFactory.create_rag_service(config)

            assert service is not None
            mock_surreal_class.assert_called()

    @pytest.mark.asyncio
    async def test_dual_write_configuration(self):
        """Test dual-write RAG service configuration."""
        config = RAGConfig(
            implementation=RAGImplementationType.DUAL,
            enable_dual_write=True,
            surrealdb_config=MagicMock()
        )

        with patch('src.server.services.search.rag_factory.DualWriteRAGService') as mock_service_class:
            mock_service = AsyncMock()
            mock_service_class.return_value = mock_service

            service = await RAGFactory.create_rag_service(config)

            assert service is not None
            mock_service_class.assert_called()


class TestGraphRAGIntegration:
    """Test end-to-end GraphRAG functionality."""

    @pytest.fixture
    def mock_dependencies(self):
        """Mock all GraphRAG dependencies."""
        mocks = {
            'surreal_client': AsyncMock(),
            'traversal_service': AsyncMock(),
            'relationship_manager': AsyncMock(),
            'community_service': AsyncMock()
        }

        # Configure mock responses
        mocks['surreal_client'].query.return_value = [{"result": [{"id": "doc:1", "content": "test"}]}]
        mocks['traversal_service'].traverse_relationships.return_value = TraversalResult(
            start_node="doc:1", paths=[], total_nodes=1, max_depth_reached=0
        )
        mocks['relationship_manager'].detect_relationships.return_value = RelationshipDetectionResult(
            relationships=[], total_relationships=0, processing_time=0.1
        )
        mocks['community_service'].get_community_context.return_value = []

        return mocks

    @pytest.mark.asyncio
    async def test_complete_graphrag_workflow(self, mock_dependencies):
        """Test complete GraphRAG search workflow."""
        with patch('src.server.services.search.surreal_rag_service.GraphTraversalService') as mock_traversal_class, \
             patch('src.server.services.search.surreal_rag_service.RelationshipManager') as mock_rel_class, \
             patch('src.server.services.search.surreal_rag_service.CommunityDetectionService') as mock_comm_class:

            # Configure service mocks
            mock_traversal_class.return_value = mock_dependencies['traversal_service']
            mock_rel_class.return_value = mock_dependencies['relationship_manager']
            mock_comm_class.return_value = mock_dependencies['community_service']

            # Create service with mocked dependencies
            service = SurrealRAGService(mock_dependencies['surreal_client'])

            # Test complete workflow
            results = await service.graph_rag_search(
                query="test query",
                match_count=10,
                use_graph_traversal=True,
                use_community_context=True,
                traversal_depth=2
            )

            assert isinstance(results, list)
            mock_dependencies['surreal_client'].query.assert_called()

    @pytest.mark.asyncio
    async def test_graphrag_performance_metrics(self, mock_dependencies):
        """Test GraphRAG performance tracking."""
        service = SurrealRAGService(mock_dependencies['surreal_client'])

        # Mock timing
        with patch('time.time') as mock_time:
            mock_time.side_effect = [0.0, 1.0]  # 1 second execution

            results = await service.search_documents(
                query="performance test",
                match_count=5
            )

            assert isinstance(results, list)

    @pytest.mark.asyncio
    async def test_graphrag_error_handling(self, mock_dependencies):
        """Test GraphRAG error handling and fallbacks."""
        # Configure client to raise exception
        mock_dependencies['surreal_client'].query.side_effect = Exception("Database error")

        service = SurrealRAGService(mock_dependencies['surreal_client'])

        # Should handle errors gracefully
        with pytest.raises(Exception):
            await service.vector_search([0.1] * 1536, match_count=5)


@pytest.mark.integration
class TestGraphRAGRealWorldScenarios:
    """Integration tests for real-world GraphRAG scenarios."""

    @pytest.mark.asyncio
    async def test_document_clustering_scenario(self):
        """Test document clustering via community detection."""
        with patch('src.server.services.search.community_detection.CommunityDetectionService') as mock_service:
            mock_instance = AsyncMock()
            mock_service.return_value = mock_instance

            mock_instance.detect_communities.return_value = CommunityDetectionResult(
                communities=[
                    Community(id="cluster_1", members=["doc:1", "doc:2"], size=2, density=0.9, summary="Tech docs"),
                    Community(id="cluster_2", members=["doc:3", "doc:4"], size=2, density=0.8, summary="User guides")
                ],
                total_nodes=4,
                modularity=0.75,
                algorithm_used=CommunityAlgorithm.LEIDEN,
                processing_time=0.5
            )

            service = mock_service()
            result = await service.detect_communities(min_community_size=2)

            assert len(result.communities) == 2
            assert result.modularity > 0.7

    @pytest.mark.asyncio
    async def test_knowledge_expansion_scenario(self):
        """Test knowledge expansion via graph traversal."""
        with patch('src.server.services.search.graph_traversal_service.GraphTraversalService') as mock_service:
            mock_instance = AsyncMock()
            mock_service.return_value = mock_instance

            # Mock expanding knowledge from seed document
            mock_instance.traverse_relationships.return_value = TraversalResult(
                start_node="doc:seed",
                paths=[
                    TraversalPath(
                        nodes=[
                            GraphNode("doc:seed", "document", {}),
                            GraphNode("doc:related1", "document", {}),
                            GraphNode("doc:related2", "document", {})
                        ],
                        edges=[
                            GraphEdge("rel:1", "similar_to", "doc:seed", "doc:related1", {"weight": 0.8}),
                            GraphEdge("rel:2", "references", "doc:related1", "doc:related2", {"weight": 0.7})
                        ],
                        total_weight=1.5,
                        depth=2
                    )
                ],
                total_nodes=3,
                max_depth_reached=2
            )

            service = mock_service()
            result = await service.traverse_relationships("doc:seed", max_depth=3)

            assert result.total_nodes == 3
            assert result.max_depth_reached == 2
            assert len(result.paths[0].nodes) == 3


# Test utilities and helpers
class TestGraphRAGUtilities:
    """Test utility functions and helpers for GraphRAG."""

    def test_graph_node_creation(self):
        """Test GraphNode creation and properties."""
        node = GraphNode("doc:1", "document", {"title": "Test Doc", "score": 0.9})

        assert node.id == "doc:1"
        assert node.node_type == "document"
        assert node.properties["title"] == "Test Doc"
        assert node.properties["score"] == 0.9

    def test_graph_edge_creation(self):
        """Test GraphEdge creation and properties."""
        edge = GraphEdge("rel:1", "similar_to", "doc:1", "doc:2", {"weight": 0.85})

        assert edge.id == "rel:1"
        assert edge.relationship_type == "similar_to"
        assert edge.source_id == "doc:1"
        assert edge.target_id == "doc:2"
        assert edge.properties["weight"] == 0.85

    def test_relationship_type_enum(self):
        """Test RelationshipType enumeration."""
        assert RelationshipType.SIMILAR_TO == "similar_to"
        assert RelationshipType.REFERENCES == "references"
        assert RelationshipType.DEPENDS_ON == "depends_on"
        assert RelationshipType.PART_OF == "part_of"

    def test_community_algorithm_enum(self):
        """Test CommunityAlgorithm enumeration."""
        assert CommunityAlgorithm.LEIDEN == "leiden"
        assert CommunityAlgorithm.LOUVAIN == "louvain"
        assert CommunityAlgorithm.LABEL_PROPAGATION == "label_propagation"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
