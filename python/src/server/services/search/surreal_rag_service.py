"""
SurrealDB RAG Service with GraphRAG Capabilities

This service implements enhanced RAG using SurrealDB's native graph and vector capabilities,
combining traditional vector search with graph traversal for improved context retrieval.
"""

from typing import Any

import numpy as np
from surrealdb import AsyncSurreal, Surreal

from ...config.logfire_config import get_logger, safe_span
from ...config.rag_config import get_rag_config
from ...config.surreal_config import get_surreal_auth, get_surreal_config
from ..embeddings.embedding_service import create_embedding
from .community_detection import CommunityDetectionService
from .graph_traversal_service import GraphTraversalService
from .relationship_manager import RelationshipManager

logger = get_logger(__name__)


class SurrealRAGService:
    """
    Enhanced RAG service using SurrealDB for combined vector and graph search.

    This service provides:
    - Vector similarity search using embeddings
    - Graph traversal for relationship-aware retrieval
    - Community detection for topic clustering
    - Multi-hop reasoning for enhanced context
    - Hybrid search combining multiple strategies
    - Real-time updates via LIVE queries
    """

    def __init__(self, url: str | None = None):
        """Initialize SurrealDB RAG service"""
        # Get configuration from environment
        surreal_config = get_surreal_config()
        self.url = url or surreal_config["url"]
        self.namespace = surreal_config["namespace"]
        self.database = surreal_config["database"]

        # Use AsyncSurreal for cloud connections
        if "surreal.cloud" in self.url:
            self.client = AsyncSurreal(self.url)
        else:
            self.client = Surreal(self.url)

        self.connected = False
        self.config = get_rag_config()

        # Initialize GraphRAG components (lazy initialization)
        self.graph_traversal = None
        self.relationship_manager = None
        self.community_detection = None

    async def connect(self, namespace: str | None = None, database: str | None = None):
        """Connect to SurrealDB and authenticate"""
        try:
            # Use provided values or defaults from config
            namespace = namespace or self.namespace
            database = database or self.database

            # Connect to the server
            await self.client.connect()

            # Get appropriate auth credentials
            auth_creds = get_surreal_auth()
            await self.client.signin(auth_creds)

            # Use namespace and database
            await self.client.use(namespace, database)
            self.connected = True
            logger.info(f"Connected to SurrealDB {namespace}:{database} at {self.url}")
        except Exception as e:
            logger.error(f"Failed to connect to SurrealDB: {e}")
            raise

    async def ensure_connected(self):
        """Ensure connection is established"""
        if not self.connected:
            await self.connect()

    async def _ensure_graphrag_services(self):
        """Ensure GraphRAG services are initialized"""
        await self.ensure_connected()

        if self.graph_traversal is None:
            self.graph_traversal = GraphTraversalService(self.client)

        if self.relationship_manager is None:
            self.relationship_manager = RelationshipManager(self.client)

        if self.community_detection is None:
            self.community_detection = CommunityDetectionService(self.client)

    # =========================================
    # Vector Search Operations
    # =========================================

    async def vector_search(
        self,
        query_embedding: list[float],
        table: str = "document",
        limit: int = 10,
        threshold: float = 0.7,
        filter_conditions: dict | None = None
    ) -> list[dict[str, Any]]:
        """
        Perform vector similarity search in SurrealDB.

        Args:
            query_embedding: Query vector embedding
            table: Table to search (document or code_example)
            limit: Maximum results to return
            threshold: Minimum similarity threshold
            filter_conditions: Additional WHERE conditions

        Returns:
            List of similar documents with similarity scores
        """
        await self.ensure_connected()

        with safe_span("surreal_vector_search", table=table, limit=limit) as span:
            try:
                # Build filter clause
                where_clause = ""
                if filter_conditions:
                    conditions = []
                    for key, value in filter_conditions.items():
                        if isinstance(value, str):
                            conditions.append(f"{key} = '{value}'")
                        else:
                            conditions.append(f"{key} = {value}")
                    where_clause = f"AND {' AND '.join(conditions)}"

                # Since SurrealDB doesn't have native vector functions yet,
                # we'll fetch candidates and compute similarity in Python
                # In production, this would use native vector index
                query = f"""
                    SELECT * FROM {table}
                    WHERE embedding != NONE {where_clause}
                    LIMIT {limit * 10}
                """

                results = await self.client.query(query)
                candidates = results[0]['result'] if results else []

                # Compute cosine similarity
                scored_results = []
                query_norm = np.linalg.norm(query_embedding)

                for doc in candidates:
                    if 'embedding' in doc and doc['embedding']:
                        doc_embedding = np.array(doc['embedding'])
                        doc_norm = np.linalg.norm(doc_embedding)

                        if query_norm > 0 and doc_norm > 0:
                            similarity = np.dot(query_embedding, doc_embedding) / (query_norm * doc_norm)

                            if similarity >= threshold:
                                doc['similarity_score'] = float(similarity)
                                scored_results.append(doc)

                # Sort by similarity and limit
                scored_results.sort(key=lambda x: x['similarity_score'], reverse=True)
                final_results = scored_results[:limit]

                span.set_attribute("results_found", len(final_results))
                return final_results

            except Exception as e:
                logger.error(f"Vector search failed: {e}")
                span.set_attribute("error", str(e))
                return []

    # =========================================
    # GraphRAG Operations - Core Enhancement
    # =========================================

    async def graph_rag_search(
        self,
        query: str,
        match_count: int = 10,
        use_graph_traversal: bool = True,
        use_community_context: bool = True,
        traversal_depth: int = 2,
        filter_metadata: dict | None = None,
        cached_api_key: str | None = None
    ) -> list[dict[str, Any]]:
        """
        Enhanced GraphRAG search combining vector similarity with graph relationships.

        This is the main GraphRAG method that integrates all components:
        1. Initial vector search to find relevant documents
        2. Graph traversal to find related content
        3. Community context for topic understanding
        4. Relationship-aware ranking and result enhancement

        Args:
            query: Search query string
            match_count: Number of results to return
            use_graph_traversal: Enable multi-hop graph traversal
            use_community_context: Include community detection insights
            traversal_depth: Maximum graph traversal depth
            filter_metadata: Optional metadata filters
            cached_api_key: Optional API key for embedding service

        Returns:
            Enhanced search results with graph context
        """
        await self._ensure_graphrag_services()

        with safe_span("graph_rag_search",
                      query=query,
                      match_count=match_count,
                      traversal_depth=traversal_depth):

            logger.info(f"GraphRAG search: '{query}' (depth={traversal_depth}, community={use_community_context})")

            try:
                # Step 1: Initial vector search
                query_embedding = await create_embedding(query, cached_api_key)
                if not query_embedding:
                    logger.error("Failed to create query embedding")
                    return []

                initial_results = await self.vector_search(
                    query_embedding=query_embedding,
                    table="document",
                    limit=min(match_count * 2, 20),  # Get more candidates for graph expansion
                    threshold=0.5,  # Lower threshold for initial search
                    filter_conditions=filter_metadata
                )

                if not initial_results:
                    logger.info("No initial vector results found")
                    return []

                # Step 2: Graph traversal enhancement (if enabled)
                enhanced_results = initial_results
                if use_graph_traversal and self.graph_traversal:
                    enhanced_results = await self._enhance_with_graph_traversal(
                        initial_results, traversal_depth, query_embedding
                    )

                # Step 3: Community context enhancement (if enabled)
                if use_community_context and self.community_detection:
                    enhanced_results = await self._enhance_with_community_context(
                        enhanced_results, query
                    )

                # Step 4: Final ranking and limiting
                final_results = await self._rank_and_limit_results(
                    enhanced_results, query_embedding, match_count
                )

                logger.info(f"GraphRAG search completed: {len(final_results)} results")
                return final_results

            except Exception as e:
                logger.error(f"GraphRAG search failed: {e}")
                # Fallback to basic vector search
                return await self.vector_search(
                    query_embedding=query_embedding if 'query_embedding' in locals() else [],
                    table="document",
                    limit=match_count,
                    filter_conditions=filter_metadata
                )

    async def _enhance_with_graph_traversal(
        self,
        initial_results: list[dict[str, Any]],
        max_depth: int,
        query_embedding: list[float]
    ) -> list[dict[str, Any]]:
        """Enhance results using graph traversal."""
        try:
            enhanced_results = list(initial_results)  # Start with initial results
            initial_ids = [doc.get('id') for doc in initial_results if doc.get('id')]

            if not initial_ids:
                return enhanced_results

            # Find connected documents through graph traversal
            connected_docs = await self.graph_traversal.find_connected_documents(
                start_node_ids=initial_ids,
                max_depth=max_depth,
                min_strength=0.5
            )

            # Convert graph nodes to result format and calculate relevance
            for graph_node in connected_docs:
                # Skip if already in results
                if any(doc.get('id') == graph_node.id for doc in enhanced_results):
                    continue

                # Calculate similarity to query if node has embedding
                similarity_score = 0.0
                try:
                    node_doc = await self._get_document_with_embedding(graph_node.id)
                    if node_doc and node_doc.get('embedding'):
                        doc_embedding = np.array(node_doc['embedding'])
                        query_norm = np.linalg.norm(query_embedding)
                        doc_norm = np.linalg.norm(doc_embedding)

                        if query_norm > 0 and doc_norm > 0:
                            similarity_score = float(np.dot(query_embedding, doc_embedding) / (query_norm * doc_norm))

                        # Add to results with graph context
                        result_doc = {
                            'id': graph_node.id,
                            'content': graph_node.content,
                            'metadata': {
                                **graph_node.metadata,
                                'graph_context': {
                                    'discovery_method': 'graph_traversal',
                                    'centrality_score': graph_node.centrality_score,
                                    'node_type': graph_node.node_type
                                }
                            },
                            'similarity_score': similarity_score,
                            'url': node_doc.get('url', '') if node_doc else ''
                        }
                        enhanced_results.append(result_doc)

                except Exception as e:
                    logger.warning(f"Failed to process graph node {graph_node.id}: {e}")
                    continue

            logger.info(f"Graph traversal added {len(enhanced_results) - len(initial_results)} documents")
            return enhanced_results

        except Exception as e:
            logger.error(f"Graph traversal enhancement failed: {e}")
            return initial_results

    async def _enhance_with_community_context(
        self,
        results: list[dict[str, Any]],
        query: str
    ) -> list[dict[str, Any]]:
        """Enhance results with community detection context."""
        try:
            result_ids = [doc.get('id') for doc in results if doc.get('id')]
            if not result_ids:
                return results

            # Detect communities among result documents
            community_result = await self.community_detection.detect_communities(
                node_ids=result_ids,
                min_community_size=2,
                include_summary=True,
                max_communities=5
            )

            # Create community mapping
            doc_to_community = {}
            for community in community_result.communities:
                for node in community.nodes:
                    doc_to_community[node.id] = {
                        'community_id': community.id,
                        'community_size': community.size,
                        'community_summary': community.summary,
                        'community_topics': community.topics,
                        'modularity_score': community.modularity_score
                    }

            # Enhance results with community context
            enhanced_results = []
            for doc in results:
                doc_id = doc.get('id')
                if doc_id in doc_to_community:
                    if 'metadata' not in doc:
                        doc['metadata'] = {}
                    doc['metadata']['community_context'] = doc_to_community[doc_id]

                enhanced_results.append(doc)

            logger.info(f"Added community context to {len([d for d in enhanced_results if 'community_context' in d.get('metadata', {})])} documents")
            return enhanced_results

        except Exception as e:
            logger.error(f"Community context enhancement failed: {e}")
            return results

    async def _rank_and_limit_results(
        self,
        results: list[dict[str, Any]],
        query_embedding: list[float],
        limit: int
    ) -> list[dict[str, Any]]:
        """Final ranking and limiting of results."""
        try:
            # Sort by similarity score (primary) and graph context (secondary)
            def result_score(doc):
                base_score = doc.get('similarity_score', 0.0)

                # Boost score for graph-discovered content
                graph_boost = 0.0
                if 'metadata' in doc and 'graph_context' in doc['metadata']:
                    centrality = doc['metadata']['graph_context'].get('centrality_score', 0.0)
                    graph_boost = centrality * 0.1  # Small boost for central nodes

                # Boost score for community-relevant content
                community_boost = 0.0
                if 'metadata' in doc and 'community_context' in doc['metadata']:
                    modularity = doc['metadata']['community_context'].get('modularity_score', 0.0)
                    community_boost = modularity * 0.05  # Small boost for coherent communities

                return base_score + graph_boost + community_boost

            # Sort and limit
            ranked_results = sorted(results, key=result_score, reverse=True)
            final_results = ranked_results[:limit]

            # Add ranking information
            for i, doc in enumerate(final_results):
                if 'metadata' not in doc:
                    doc['metadata'] = {}
                doc['metadata']['rank'] = i + 1
                doc['metadata']['final_score'] = result_score(doc)

            return final_results

        except Exception as e:
            logger.error(f"Result ranking failed: {e}")
            # Fallback to similarity-only ranking
            return sorted(results, key=lambda x: x.get('similarity_score', 0.0), reverse=True)[:limit]

    async def _get_document_with_embedding(self, doc_id: str) -> dict[str, Any] | None:
        """Get document with embedding from database."""
        try:
            result = await self.client.query(
                "SELECT * FROM document WHERE id = $doc_id",
                {"doc_id": doc_id}
            )

            if result and result[0]["result"]:
                return result[0]["result"][0]

            return None

        except Exception as e:
            logger.error(f"Failed to get document {doc_id}: {e}")
            return None

    # =========================================
    # Standard RAG Interface Methods
    # =========================================

    async def search_documents(
        self,
        query: str,
        match_count: int = 5,
        filter_metadata: dict | None = None,
        use_hybrid_search: bool = False,
        cached_api_key: str | None = None,
    ) -> list[dict[str, Any]]:
        """
        Standard document search interface for factory compatibility.

        Routes to GraphRAG search by default, falls back to vector search if needed.
        """
        if use_hybrid_search:
            # Use the enhanced GraphRAG search
            return await self.graph_rag_search(
                query=query,
                match_count=match_count,
                use_graph_traversal=True,
                use_community_context=True,
                filter_metadata=filter_metadata,
                cached_api_key=cached_api_key
            )
        else:
            # Use basic vector search
            query_embedding = await create_embedding(query, cached_api_key)
            if not query_embedding:
                return []

            return await self.vector_search(
                query_embedding=query_embedding,
                table="document",
                limit=match_count,
                filter_conditions=filter_metadata
            )

    async def search_code_examples(
        self,
        query: str,
        match_count: int = 5,
        filter_metadata: dict | None = None,
        cached_api_key: str | None = None,
    ) -> list[dict[str, Any]]:
        """
        Code example search interface for factory compatibility.
        """
        query_embedding = await create_embedding(query, cached_api_key)
        if not query_embedding:
            return []

        return await self.vector_search(
            query_embedding=query_embedding,
            table="code_example",
            limit=match_count,
            filter_conditions=filter_metadata
        )

    # =========================================
    # Graph Traversal Operations
    # =========================================

    async def expand_through_graph(
        self,
        doc_ids: list[str],
        relationship_types: list[str] = ["references", "similar_to", "covers"],
        max_depth: int = 2
    ) -> list[dict[str, Any]]:
        """
        Expand search results through graph relationships.

        Args:
            doc_ids: Initial document IDs to expand from
            relationship_types: Types of relationships to traverse
            max_depth: Maximum traversal depth

        Returns:
            Expanded list of related documents
        """
        await self.ensure_connected()

        with safe_span("graph_expansion", depth=max_depth) as span:
            try:
                expanded_docs = []

                for doc_id in doc_ids:
                    # Build relationship traversal query
                    traversals = []

                    if "references" in relationship_types:
                        traversals.append("->references->document AS cited")
                        traversals.append("<-references<-document AS cited_by")

                    if "similar_to" in relationship_types:
                        traversals.append("->similar_to->document AS similar")

                    if "covers" in relationship_types:
                        traversals.append("->covers->topic<-covers<-document AS topic_related")

                    if traversals:
                        query = f"""
                            SELECT
                                *,
                                {', '.join(traversals)}
                            FROM document:{doc_id}
                        """

                        result = await self.client.query(query)
                        if result and result[0]['result']:
                            doc_data = result[0]['result'][0]

                            # Collect all related documents
                            for key in ['cited', 'cited_by', 'similar', 'topic_related']:
                                if key in doc_data and doc_data[key]:
                                    related = doc_data[key] if isinstance(doc_data[key], list) else [doc_data[key]]
                                    for rel_doc in related:
                                        rel_doc['relationship_type'] = key
                                        rel_doc['source_doc'] = doc_id
                                        expanded_docs.append(rel_doc)

                span.set_attribute("expanded_count", len(expanded_docs))
                return expanded_docs

            except Exception as e:
                logger.error(f"Graph expansion failed: {e}")
                span.set_attribute("error", str(e))
                return []

    # =========================================
    # Hybrid GraphRAG Search
    # =========================================

    async def graph_rag_search(
        self,
        query: str,
        limit: int = 10,
        use_graph: bool = True,
        graph_depth: int = 2,
        source_filter: str | None = None
    ) -> tuple[bool, dict[str, Any]]:
        """
        Perform GraphRAG search combining vector similarity and graph traversal.

        Args:
            query: Search query text
            limit: Maximum results to return
            use_graph: Whether to use graph expansion
            graph_depth: Maximum graph traversal depth
            source_filter: Optional source ID filter

        Returns:
            Tuple of (success, results_dict)
        """
        with safe_span("graph_rag_search", query_length=len(query)) as span:
            try:
                # Generate query embedding
                query_embedding = await create_embedding(query)
                if not query_embedding:
                    return False, {"error": "Failed to create query embedding"}

                # Build filter conditions
                filter_conditions = {}
                if source_filter:
                    filter_conditions["source.source_id"] = source_filter

                # Step 1: Initial vector search
                vector_results = await self.vector_search(
                    query_embedding=query_embedding,
                    table="document",
                    limit=limit if not use_graph else limit // 2,
                    filter_conditions=filter_conditions
                )

                span.set_attribute("vector_results", len(vector_results))

                if not use_graph:
                    return True, {
                        "results": vector_results,
                        "query": query,
                        "search_mode": "vector",
                        "total_found": len(vector_results)
                    }

                # Step 2: Graph expansion
                initial_ids = [doc['id'] for doc in vector_results[:5]]  # Expand from top results
                graph_docs = await self.expand_through_graph(
                    doc_ids=initial_ids,
                    max_depth=graph_depth
                )

                span.set_attribute("graph_expanded", len(graph_docs))

                # Step 3: Combine and deduplicate results
                all_results = vector_results.copy()
                seen_ids = {doc['id'] for doc in vector_results}

                for doc in graph_docs:
                    if doc['id'] not in seen_ids:
                        # Add graph relationship info
                        doc['retrieval_method'] = 'graph'
                        all_results.append(doc)
                        seen_ids.add(doc['id'])

                # Step 4: Re-score based on combined signals
                for doc in all_results:
                    # Combine vector similarity with graph proximity
                    vector_score = doc.get('similarity_score', 0)
                    graph_score = 0.5 if doc.get('retrieval_method') == 'graph' else 0
                    doc['combined_score'] = (vector_score * 0.7) + (graph_score * 0.3)

                # Sort by combined score and limit
                all_results.sort(key=lambda x: x['combined_score'], reverse=True)
                final_results = all_results[:limit]

                span.set_attribute("final_results", len(final_results))

                return True, {
                    "results": final_results,
                    "query": query,
                    "search_mode": "graph_rag",
                    "total_found": len(final_results),
                    "vector_count": len(vector_results),
                    "graph_expanded_count": len(graph_docs)
                }

            except Exception as e:
                logger.error(f"GraphRAG search failed: {e}")
                span.set_attribute("error", str(e))
                return False, {"error": str(e), "query": query}

    # =========================================
    # Relationship Management
    # =========================================

    async def create_similarity_relationships(
        self,
        doc_id: str,
        doc_embedding: list[float],
        threshold: float = 0.85,
        max_relationships: int = 5
    ):
        """
        Create similarity relationships between documents based on embeddings.

        Args:
            doc_id: Source document ID
            doc_embedding: Document's embedding vector
            threshold: Minimum similarity for relationship
            max_relationships: Maximum relationships to create
        """
        await self.ensure_connected()

        try:
            # Find similar documents
            similar_docs = await self.vector_search(
                query_embedding=doc_embedding,
                limit=max_relationships + 1,  # +1 to exclude self
                threshold=threshold
            )

            # Create relationships
            for doc in similar_docs:
                if doc['id'] != doc_id:
                    query = f"""
                        RELATE document:{doc_id}->similar_to->document:{doc['id']}
                        SET
                            similarity_score = {doc['similarity_score']},
                            similarity_type = 'semantic',
                            created_at = time::now()
                    """
                    await self.client.query(query)

            logger.info(f"Created {len(similar_docs) - 1} similarity relationships for {doc_id}")

        except Exception as e:
            logger.error(f"Failed to create similarity relationships: {e}")

    async def create_topic_relationships(
        self,
        doc_id: str,
        topics: list[str],
        relevance_scores: list[float] | None = None
    ):
        """
        Create relationships between documents and topics.

        Args:
            doc_id: Document ID
            topics: List of topic names
            relevance_scores: Optional relevance scores for each topic
        """
        await self.ensure_connected()

        try:
            for i, topic in enumerate(topics):
                relevance = relevance_scores[i] if relevance_scores else 1.0

                # Create topic if doesn't exist
                await self.client.query(f"""
                    CREATE topic:{topic.replace(' ', '_')} SET
                        name = '{topic}',
                        created_at = time::now()
                    ON DUPLICATE KEY UPDATE
                        updated_at = time::now()
                """)

                # Create relationship
                await self.client.query(f"""
                    RELATE document:{doc_id}->covers->topic:{topic.replace(' ', '_')}
                    SET
                        relevance = {relevance},
                        primary = {str(i == 0).lower()},
                        created_at = time::now()
                """)

            logger.info(f"Created topic relationships for {doc_id}: {topics}")

        except Exception as e:
            logger.error(f"Failed to create topic relationships: {e}")

    # =========================================
    # Code Example Search
    # =========================================

    async def search_code_examples(
        self,
        query: str,
        language: str | None = None,
        limit: int = 10,
        use_dependencies: bool = True
    ) -> list[dict[str, Any]]:
        """
        Search for code examples with dependency graph context.

        Args:
            query: Search query
            language: Optional programming language filter
            limit: Maximum results
            use_dependencies: Include dependency graph in search

        Returns:
            List of code examples with context
        """
        await self.ensure_connected()

        try:
            # Generate embedding
            query_embedding = await create_embedding(query)
            if not query_embedding:
                return []

            # Build filter
            filter_conditions = {}
            if language:
                filter_conditions["language"] = language

            # Vector search for code
            code_results = await self.vector_search(
                query_embedding=query_embedding,
                table="code_example",
                limit=limit,
                filter_conditions=filter_conditions
            )

            if not use_dependencies:
                return code_results

            # Expand through dependencies
            for code in code_results:
                query = f"""
                    SELECT
                        ->depends_on->code_example AS dependencies,
                        <-depends_on<-code_example AS dependents
                    FROM code_example:{code['id']}
                """

                result = await self.client.query(query)
                if result and result[0]['result']:
                    deps_data = result[0]['result'][0]
                    code['dependencies'] = deps_data.get('dependencies', [])
                    code['dependents'] = deps_data.get('dependents', [])

            return code_results

        except Exception as e:
            logger.error(f"Code example search failed: {e}")
            return []

    # =========================================
    # Real-time Updates
    # =========================================

    async def subscribe_to_knowledge_updates(
        self,
        knowledge_type: str = "documentation",
        callback: Any | None = None
    ):
        """
        Subscribe to real-time knowledge base updates.

        Args:
            knowledge_type: Type of knowledge to monitor
            callback: Async callback function for updates
        """
        await self.ensure_connected()

        try:
            # Create LIVE query
            query = f"""
                LIVE SELECT * FROM document
                WHERE source.knowledge_type = '{knowledge_type}'
                AND created_at > time::now() - 1d
            """

            result = await self.client.query(query)
            live_id = result[0]['result'] if result else None

            if live_id:
                logger.info(f"Subscribed to knowledge updates: {live_id}")

                # In production, this would handle WebSocket messages
                # For now, we store the subscription ID
                self.live_subscriptions = getattr(self, 'live_subscriptions', {})
                self.live_subscriptions[knowledge_type] = live_id

                return live_id

        except Exception as e:
            logger.error(f"Failed to subscribe to updates: {e}")
            return None

    # =========================================
    # Utility Methods
    # =========================================

    async def get_document_context(
        self,
        doc_id: str,
        include_references: bool = True,
        include_topics: bool = True,
        include_similar: bool = True
    ) -> dict[str, Any]:
        """
        Get comprehensive context for a document including all relationships.

        Args:
            doc_id: Document ID
            include_references: Include reference relationships
            include_topics: Include topic relationships
            include_similar: Include similarity relationships

        Returns:
            Document with full context
        """
        await self.ensure_connected()

        try:
            # Build projection based on includes
            projections = ["*"]

            if include_references:
                projections.append("->references->document AS references")
                projections.append("<-references<-document AS referenced_by")

            if include_topics:
                projections.append("->covers->topic AS topics")

            if include_similar:
                projections.append("->similar_to(WHERE similarity_score > 0.8)->document AS similar")

            query = f"""
                SELECT {', '.join(projections)}
                FROM document:{doc_id}
            """

            result = await self.client.query(query)
            if result and result[0]['result']:
                return result[0]['result'][0]

            return {}

        except Exception as e:
            logger.error(f"Failed to get document context: {e}")
            return {}

    async def close(self):
        """Close SurrealDB connection"""
        if self.connected:
            await self.client.close()
            self.connected = False
            logger.info("Closed SurrealDB connection")


# =========================================
# Service Factory
# =========================================

_surreal_rag_service: SurrealRAGService | None = None


async def get_surreal_rag_service() -> SurrealRAGService:
    """Get or create SurrealRAG service singleton"""
    global _surreal_rag_service

    if _surreal_rag_service is None:
        _surreal_rag_service = SurrealRAGService()
        await _surreal_rag_service.connect()

    return _surreal_rag_service
