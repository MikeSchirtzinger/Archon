"""
SurrealDB GraphRAG Service

Advanced graph-based retrieval augmented generation using SurrealDB's native
graph capabilities for enhanced context retrieval.
"""

import json
import os
from typing import Any, Dict, List, Optional, Tuple

import aiohttp

from ...config.logfire_config import get_logger

logger = get_logger(__name__)


class SurrealDBGraphRAG:
    """
    SurrealDB-specific GraphRAG implementation with advanced graph traversal
    and community-aware context retrieval.
    """
    
    def __init__(self):
        """Initialize SurrealDB GraphRAG service."""
        self.surreal_host = "surrealdb" if os.getenv("SERVICE_DISCOVERY_MODE") == "docker_compose" else "localhost"
        self.surreal_port = "8000" if os.getenv("SERVICE_DISCOVERY_MODE") == "docker_compose" else "9000"
        self.surreal_url = f"http://{self.surreal_host}:{self.surreal_port}/sql"
        
        self.headers = {
            "Accept": "application/json",
            "NS": "archon",
            "DB": "main"
        }
        
        self.auth = aiohttp.BasicAuth("root", "root")
    
    async def _execute_query(self, query: str) -> Tuple[bool, Dict[str, Any]]:
        """Execute a SurrealDB query and parse the response."""
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.surreal_url,
                    data=query,
                    headers=self.headers,
                    auth=self.auth
                ) as resp:
                    if resp.status == 200:
                        response_data = await resp.json()
                        
                        # Parse SurrealDB response format
                        for result in response_data:
                            if result.get("status") == "OK":
                                return True, {"result": result.get("result", [])}
                        
                        return False, {"error": "Query failed", "response": response_data}
                    else:
                        error_text = await resp.text()
                        return False, {"error": f"HTTP {resp.status}: {error_text}"}
                        
        except Exception as e:
            logger.error(f"Error executing SurrealDB query: {e}")
            return False, {"error": str(e)}
    
    async def semantic_graph_search(
        self,
        query_embedding: List[float],
        similarity_threshold: float = 0.7,
        max_nodes: int = 10,
        max_hops: int = 2
    ) -> Dict[str, Any]:
        """
        Perform semantic similarity search with graph expansion.
        
        This combines vector similarity search with graph traversal to find
        semantically similar documents and their related context.
        
        Args:
            query_embedding: Query vector embedding
            similarity_threshold: Minimum similarity score
            max_nodes: Maximum number of initial nodes to retrieve
            max_hops: Maximum graph traversal depth
            
        Returns:
            Dict containing matched documents with graph context
        """
        try:
            # Step 1: Find semantically similar documents
            query = f"""
            USE NS archon DB main;
            
            -- Find documents with high semantic similarity
            LET $similar_docs = (
                SELECT *, 
                       array::similarity::cosine(embedding, {json.dumps(query_embedding)}) AS similarity
                FROM documents
                WHERE embedding IS NOT NULL
                  AND array::similarity::cosine(embedding, {json.dumps(query_embedding)}) >= {similarity_threshold}
                ORDER BY similarity DESC
                LIMIT {max_nodes}
            );
            
            -- Expand graph from similar documents
            LET $expanded_context = (
                SELECT *
                FROM $similar_docs->relates_to..{max_hops}
            );
            
            -- Return both direct matches and expanded context
            RETURN {{
                "direct_matches": $similar_docs,
                "graph_context": $expanded_context,
                "total_nodes": count($similar_docs) + count($expanded_context)
            }};
            """
            
            success, result = await self._execute_query(query)
            
            if success:
                return {
                    "success": True,
                    "data": result.get("result", [{}])[0],
                    "query_type": "semantic_graph_search"
                }
            else:
                return {
                    "success": False,
                    "error": result.get("error"),
                    "query_type": "semantic_graph_search"
                }
                
        except Exception as e:
            logger.error(f"Error in semantic_graph_search: {e}")
            return {
                "success": False,
                "error": str(e),
                "query_type": "semantic_graph_search"
            }
    
    async def community_aware_retrieval(
        self,
        query_embedding: List[float],
        community_weight: float = 0.3,
        limit: int = 20
    ) -> Dict[str, Any]:
        """
        Retrieve documents with community context awareness.
        
        This method identifies document communities (clusters) and retrieves
        context that considers the community structure.
        
        Args:
            query_embedding: Query vector embedding
            community_weight: Weight for community relevance (0-1)
            limit: Maximum number of results
            
        Returns:
            Dict containing documents grouped by communities
        """
        try:
            query = f"""
            USE NS archon DB main;
            
            -- Find initial seed documents
            LET $seeds = (
                SELECT *, 
                       array::similarity::cosine(embedding, {json.dumps(query_embedding)}) AS similarity
                FROM documents
                WHERE embedding IS NOT NULL
                ORDER BY similarity DESC
                LIMIT 5
            );
            
            -- Detect communities around seed documents
            LET $communities = (
                SELECT 
                    id,
                    ->relates_to->documents AS community_members,
                    count(->relates_to->documents) AS community_size
                FROM $seeds
                GROUP BY id
            );
            
            -- Score documents by both similarity and community relevance
            LET $ranked_docs = (
                SELECT 
                    *,
                    array::similarity::cosine(embedding, {json.dumps(query_embedding)}) AS similarity_score,
                    count(<-relates_to<-documents) AS connection_count,
                    (similarity_score * {1 - community_weight}) + 
                    (connection_count / 10.0 * {community_weight}) AS combined_score
                FROM documents
                WHERE embedding IS NOT NULL
                ORDER BY combined_score DESC
                LIMIT {limit}
            );
            
            RETURN {{
                "communities": $communities,
                "ranked_documents": $ranked_docs,
                "community_weight": {community_weight}
            }};
            """
            
            success, result = await self._execute_query(query)
            
            if success:
                return {
                    "success": True,
                    "data": result.get("result", [{}])[0],
                    "query_type": "community_aware_retrieval"
                }
            else:
                return {
                    "success": False,
                    "error": result.get("error"),
                    "query_type": "community_aware_retrieval"
                }
                
        except Exception as e:
            logger.error(f"Error in community_aware_retrieval: {e}")
            return {
                "success": False,
                "error": str(e),
                "query_type": "community_aware_retrieval"
            }
    
    async def relationship_path_search(
        self,
        start_doc_id: str,
        end_doc_id: str,
        max_path_length: int = 5,
        relationship_types: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Find relationship paths between two documents.
        
        This identifies how two documents are connected through the graph,
        useful for understanding context bridges.
        
        Args:
            start_doc_id: Starting document ID
            end_doc_id: Target document ID
            max_path_length: Maximum path length to search
            relationship_types: Optional list of relationship types to traverse
            
        Returns:
            Dict containing paths between documents
        """
        try:
            # Build relationship filter
            rel_filter = ""
            if relationship_types:
                rel_types = "|".join(relationship_types)
                rel_filter = f"[{rel_types}]"
            
            query = f"""
            USE NS archon DB main;
            
            -- Find all paths between documents
            LET $paths = (
                SELECT *
                FROM documents:{start_doc_id.replace('-', '_')}
                WHERE id = documents:{end_doc_id.replace('-', '_')}
                FETCH ->relates_to{rel_filter}..{max_path_length}->documents
            );
            
            -- Get intermediate documents in paths
            LET $intermediate_docs = (
                SELECT DISTINCT id, title, summary
                FROM $paths->relates_to->documents
                WHERE id != documents:{start_doc_id.replace('-', '_')}
                  AND id != documents:{end_doc_id.replace('-', '_')}
            );
            
            RETURN {{
                "paths": $paths,
                "intermediate_documents": $intermediate_docs,
                "start_id": "{start_doc_id}",
                "end_id": "{end_doc_id}",
                "max_path_length": {max_path_length}
            }};
            """
            
            success, result = await self._execute_query(query)
            
            if success:
                return {
                    "success": True,
                    "data": result.get("result", [{}])[0],
                    "query_type": "relationship_path_search"
                }
            else:
                return {
                    "success": False,
                    "error": result.get("error"),
                    "query_type": "relationship_path_search"
                }
                
        except Exception as e:
            logger.error(f"Error in relationship_path_search: {e}")
            return {
                "success": False,
                "error": str(e),
                "query_type": "relationship_path_search"
            }
    
    async def hierarchical_context_retrieval(
        self,
        query_embedding: List[float],
        hierarchy_levels: int = 3,
        docs_per_level: int = 5
    ) -> Dict[str, Any]:
        """
        Retrieve context in a hierarchical manner.
        
        This builds context layers starting from most relevant documents
        and expanding outward through relationships.
        
        Args:
            query_embedding: Query vector embedding
            hierarchy_levels: Number of hierarchy levels to retrieve
            docs_per_level: Documents to retrieve per level
            
        Returns:
            Dict containing hierarchical context layers
        """
        try:
            query = f"""
            USE NS archon DB main;
            
            -- Level 0: Most relevant documents
            LET $level_0 = (
                SELECT *, 
                       array::similarity::cosine(embedding, {json.dumps(query_embedding)}) AS similarity,
                       0 AS level
                FROM documents
                WHERE embedding IS NOT NULL
                ORDER BY similarity DESC
                LIMIT {docs_per_level}
            );
            """
            
            # Build additional levels dynamically
            for level in range(1, hierarchy_levels):
                query += f"""
            
            -- Level {level}: Related to previous level
            LET $level_{level} = (
                SELECT DISTINCT *, 
                       {level} AS level
                FROM $level_{level-1}->relates_to->documents
                WHERE id NOT IN $level_{level-1}.id
                LIMIT {docs_per_level}
            );
            """
            
            # Combine all levels
            query += """
            
            -- Combine all levels
            RETURN {
            """
            
            for level in range(hierarchy_levels):
                query += f"""
                "level_{level}": $level_{level},"""
            
            query += f"""
                "total_levels": {hierarchy_levels},
                "docs_per_level": {docs_per_level}
            }};
            """
            
            success, result = await self._execute_query(query)
            
            if success:
                return {
                    "success": True,
                    "data": result.get("result", [{}])[0],
                    "query_type": "hierarchical_context_retrieval"
                }
            else:
                return {
                    "success": False,
                    "error": result.get("error"),
                    "query_type": "hierarchical_context_retrieval"
                }
                
        except Exception as e:
            logger.error(f"Error in hierarchical_context_retrieval: {e}")
            return {
                "success": False,
                "error": str(e),
                "query_type": "hierarchical_context_retrieval"
            }
    
    async def topic_cluster_search(
        self,
        keywords: List[str],
        embedding: Optional[List[float]] = None,
        min_cluster_size: int = 3
    ) -> Dict[str, Any]:
        """
        Search for topic clusters based on keywords and optional embedding.
        
        This identifies groups of related documents that form topic clusters.
        
        Args:
            keywords: List of keywords to search for
            embedding: Optional embedding for semantic matching
            min_cluster_size: Minimum size for a valid cluster
            
        Returns:
            Dict containing topic clusters
        """
        try:
            # Build keyword search condition
            keyword_conditions = " OR ".join([f"content CONTAINS '{kw}'" for kw in keywords])
            
            # Build embedding condition if provided
            embedding_condition = ""
            if embedding:
                embedding_condition = f"""
                    AND array::similarity::cosine(embedding, {json.dumps(embedding)}) >= 0.6
                """
            
            query = f"""
            USE NS archon DB main;
            
            -- Find documents matching keywords
            LET $keyword_docs = (
                SELECT *
                FROM documents
                WHERE ({keyword_conditions})
                {embedding_condition}
            );
            
            -- Find clusters around keyword documents
            LET $clusters = (
                SELECT 
                    id AS cluster_center,
                    ->relates_to->documents AS cluster_members,
                    count(->relates_to->documents) AS cluster_size,
                    array::distinct(->relates_to->documents.tags) AS cluster_tags
                FROM $keyword_docs
                WHERE count(->relates_to->documents) >= {min_cluster_size}
                GROUP BY id
                ORDER BY cluster_size DESC
            );
            
            -- Get cluster statistics
            LET $cluster_stats = (
                SELECT 
                    count() AS total_clusters,
                    math::mean(cluster_size) AS avg_cluster_size,
                    math::max(cluster_size) AS max_cluster_size
                FROM $clusters
            );
            
            RETURN {{
                "clusters": $clusters,
                "statistics": $cluster_stats,
                "keywords": {json.dumps(keywords)},
                "min_cluster_size": {min_cluster_size}
            }};
            """
            
            success, result = await self._execute_query(query)
            
            if success:
                return {
                    "success": True,
                    "data": result.get("result", [{}])[0],
                    "query_type": "topic_cluster_search"
                }
            else:
                return {
                    "success": False,
                    "error": result.get("error"),
                    "query_type": "topic_cluster_search"
                }
                
        except Exception as e:
            logger.error(f"Error in topic_cluster_search: {e}")
            return {
                "success": False,
                "error": str(e),
                "query_type": "topic_cluster_search"
            }
    
    async def temporal_graph_search(
        self,
        query_embedding: List[float],
        time_window: Optional[str] = None,
        temporal_weight: float = 0.2
    ) -> Dict[str, Any]:
        """
        Search with temporal awareness in the graph.
        
        This considers the temporal aspects of documents and relationships
        for time-sensitive context retrieval.
        
        Args:
            query_embedding: Query vector embedding
            time_window: Optional time window (e.g., "7d", "1m")
            temporal_weight: Weight for temporal relevance
            
        Returns:
            Dict containing temporally-aware results
        """
        try:
            # Build time condition
            time_condition = ""
            if time_window:
                time_condition = f"AND created_at >= time::now() - {time_window}"
            
            query = f"""
            USE NS archon DB main;
            
            -- Find recent relevant documents
            LET $recent_docs = (
                SELECT *,
                       array::similarity::cosine(embedding, {json.dumps(query_embedding)}) AS similarity,
                       time::unix(created_at) AS timestamp,
                       time::unix(time::now()) - time::unix(created_at) AS age_seconds
                FROM documents
                WHERE embedding IS NOT NULL
                {time_condition}
            );
            
            -- Calculate temporal scores
            LET $temporal_scored = (
                SELECT *,
                       similarity AS content_score,
                       1.0 / (1.0 + age_seconds / 86400.0) AS recency_score,
                       (content_score * {1 - temporal_weight}) + 
                       (recency_score * {temporal_weight}) AS temporal_score
                FROM $recent_docs
                ORDER BY temporal_score DESC
                LIMIT 20
            );
            
            -- Get temporal relationships
            LET $temporal_relations = (
                SELECT *
                FROM $temporal_scored->relates_to->documents
                WHERE created_at >= time::now() - 30d
            );
            
            RETURN {{
                "temporal_results": $temporal_scored,
                "recent_relations": $temporal_relations,
                "time_window": "{time_window or 'all'}",
                "temporal_weight": {temporal_weight}
            }};
            """
            
            success, result = await self._execute_query(query)
            
            if success:
                return {
                    "success": True,
                    "data": result.get("result", [{}])[0],
                    "query_type": "temporal_graph_search"
                }
            else:
                return {
                    "success": False,
                    "error": result.get("error"),
                    "query_type": "temporal_graph_search"
                }
                
        except Exception as e:
            logger.error(f"Error in temporal_graph_search: {e}")
            return {
                "success": False,
                "error": str(e),
                "query_type": "temporal_graph_search"
            }


# Singleton instance
surrealdb_graphrag = SurrealDBGraphRAG()