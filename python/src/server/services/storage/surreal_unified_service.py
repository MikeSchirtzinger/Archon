"""
SurrealDB Unified Vector-Graph Service

Provides unified querying that combines vector similarity search with graph traversal
in single, optimized queries. This service is the foundation for true GraphRAG
where vector embeddings and graph relationships work together seamlessly.

Key Features:
- Single queries that combine vector similarity and graph relationships
- Entity relationship tracking for all storage operations
- Unified scoring that weights both similarity and relationships
- Optimized SurrealQL queries for performance
- Support for multi-hop traversal with vector weighting
"""

import asyncio
import numpy as np
from typing import Any, Dict, List, Optional, Tuple, Set
from datetime import datetime
from dataclasses import dataclass
from enum import Enum

from surrealdb import AsyncSurreal
from ...config.logfire_config import get_logger, safe_span
from ...config.surreal_config import get_surreal_config, get_surreal_auth
from .surreal_vector_service import SurrealVectorService

logger = get_logger(__name__)


class EntityRelationType(Enum):
    """Enhanced entity relationship types for comprehensive tracking."""
    
    # Content relationships
    REFERENCES = "references"
    SIMILAR_TO = "similar_to"
    DERIVED_FROM = "derived_from"
    VERSION_OF = "version_of"
    MENTIONS = "mentions"
    COVERS = "covers"
    EXTENDS = "extends"
    
    # Code relationships
    IMPLEMENTS = "implements"
    TESTS = "tests"
    DEPENDS_ON = "depends_on"
    IMPORTS = "imports"
    CALLS = "calls"
    
    # Authorship & ownership
    AUTHORED_BY = "authored_by"
    REVIEWED_BY = "reviewed_by"
    APPROVED_BY = "approved_by"
    
    # Project relationships
    USED_IN_PROJECT = "used_in_project"
    REQUIRED_BY_TASK = "required_by_task"
    LINKED_TO_FEATURE = "linked_to_feature"
    
    # Temporal relationships
    PRECEDED_BY = "preceded_by"
    FOLLOWED_BY = "followed_by"
    REPLACES = "replaces"
    
    # Structural relationships
    PARENT_OF = "parent_of"
    CHILD_OF = "child_of"
    SIBLING_OF = "sibling_of"


@dataclass
class UnifiedSearchResult:
    """Result from unified vector-graph search."""
    
    id: str
    content: str
    metadata: Dict[str, Any]
    vector_score: float  # Cosine similarity score
    graph_score: float   # Graph relationship score
    combined_score: float  # Weighted combination
    relationships: List[Dict[str, Any]]  # Related entities
    path_from_query: Optional[List[str]] = None  # Graph path
    community_id: Optional[str] = None  # Community membership
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "id": self.id,
            "content": self.content,
            "metadata": self.metadata,
            "scores": {
                "vector": self.vector_score,
                "graph": self.graph_score,
                "combined": self.combined_score
            },
            "relationships": self.relationships,
            "path": self.path_from_query,
            "community": self.community_id
        }


class SurrealUnifiedService:
    """
    Unified service for vector and graph operations in SurrealDB.
    
    This service provides the core functionality for GraphRAG by combining
    vector similarity search with graph traversal in single, optimized queries.
    """
    
    def __init__(self, client: Optional[AsyncSurreal] = None):
        """Initialize unified service with SurrealDB client."""
        self.client = client
        self.connected = False
        self.vector_service = SurrealVectorService(client)
        
        # Weights for combining scores
        self.default_weights = {
            "vector": 0.6,
            "graph": 0.4
        }
        
    async def connect(self):
        """Connect to SurrealDB if not already connected."""
        if not self.client:
            config = get_surreal_config()
            self.client = AsyncSurreal(config["url"])
            await self.client.connect()
            await self.client.signin(get_surreal_auth())
            await self.client.use(config["namespace"], config["database"])
            self.connected = True
            self.vector_service.client = self.client
            self.vector_service.connected = True
    
    async def ensure_connected(self):
        """Ensure connection is established."""
        if not self.connected:
            await self.connect()
    
    # =========================================
    # Unified Vector-Graph Search
    # =========================================
    
    async def unified_search(
        self,
        query_embedding: List[float],
        query_text: Optional[str] = None,
        limit: int = 10,
        max_graph_depth: int = 2,
        relationship_types: Optional[List[EntityRelationType]] = None,
        vector_weight: float = 0.6,
        graph_weight: float = 0.4,
        include_communities: bool = True,
        filter_conditions: Optional[Dict[str, Any]] = None
    ) -> List[UnifiedSearchResult]:
        """
        Perform unified vector-graph search in a single optimized query.
        
        This is the core method that combines vector similarity with graph
        relationships to provide context-aware search results.
        
        Args:
            query_embedding: Query vector for similarity search
            query_text: Optional text for keyword matching
            limit: Maximum results to return
            max_graph_depth: Maximum graph traversal depth
            relationship_types: Types of relationships to follow
            vector_weight: Weight for vector similarity (0-1)
            graph_weight: Weight for graph relationships (0-1)
            include_communities: Include community information
            filter_conditions: Additional filter conditions
            
        Returns:
            List of unified search results with combined scoring
        """
        await self.ensure_connected()
        
        # Build relationship filter
        rel_types = relationship_types or [
            EntityRelationType.REFERENCES,
            EntityRelationType.SIMILAR_TO,
            EntityRelationType.DERIVED_FROM
        ]
        rel_type_strings = [r.value for r in rel_types]
        
        # Build the unified SurrealQL query
        query = f"""
        -- Step 1: Vector similarity search with initial candidates
        LET $candidates = (
            SELECT *,
                   vector::similarity::cosine(embedding, $query_embedding) AS vector_score
            FROM archon_crawled_pages
            WHERE vector_score > 0.5
            {"AND " + self._build_filter_clause(filter_conditions) if filter_conditions else ""}
            ORDER BY vector_score DESC
            LIMIT {limit * 3}
        );
        
        -- Step 2: Graph traversal from candidates
        LET $graph_enhanced = (
            SELECT id, content, metadata, vector_score,
                   (
                       SELECT VALUE count()
                       FROM ->relates_to[WHERE type IN {rel_type_strings}]->archon_crawled_pages
                   ) AS direct_relationships,
                   (
                       SELECT id, type, strength
                       FROM ->relates_to[WHERE type IN {rel_type_strings}]->archon_crawled_pages
                       LIMIT 5
                   ) AS related_entities,
                   (
                       -- Multi-hop traversal with depth control
                       SELECT VALUE array::len(path)
                       FROM (
                           TRAVERSE ->relates_to->archon_crawled_pages
                           FROM $parent.id
                           DEPTH 1..{max_graph_depth}
                           STRATEGY BREADTH
                       )
                   ) AS graph_depth_scores
            FROM $candidates
        );
        
        -- Step 3: Community detection (if enabled)
        {"LET $with_communities = (SELECT *, (SELECT VALUE community_id FROM ->belongs_to->community LIMIT 1) AS community_id FROM $graph_enhanced);" if include_communities else "LET $with_communities = $graph_enhanced;"}
        
        -- Step 4: Calculate combined scores
        LET $scored = (
            SELECT *,
                   vector_score * {vector_weight} AS weighted_vector,
                   (array::len(direct_relationships) * 0.3 + 
                    array::sum(graph_depth_scores) * 0.2) * {graph_weight} AS graph_score,
                   (vector_score * {vector_weight} + 
                    (array::len(direct_relationships) * 0.3 + 
                     array::sum(graph_depth_scores) * 0.2) * {graph_weight}) AS combined_score
            FROM $with_communities
        );
        
        -- Step 5: Keyword boost (if query text provided)
        {"LET $final = (SELECT *, IF content CONTAINS $query_text THEN combined_score * 1.2 ELSE combined_score END AS combined_score FROM $scored);" if query_text else "LET $final = $scored;"}
        
        -- Final: Return top results
        SELECT * FROM $final
        ORDER BY combined_score DESC
        LIMIT {limit};
        """
        
        # Execute the unified query
        params = {
            "query_embedding": query_embedding,
        }
        if query_text:
            params["query_text"] = query_text
            
        results = await self.client.query(query, params)
        
        # Parse and return results
        return self._parse_unified_results(results, vector_weight, graph_weight)
    
    # =========================================
    # Entity Relationship Management
    # =========================================
    
    async def create_relationship(
        self,
        from_id: str,
        to_id: str,
        relationship_type: EntityRelationType,
        strength: float = 1.0,
        metadata: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        Create a relationship between two entities.
        
        Args:
            from_id: Source entity ID
            to_id: Target entity ID
            relationship_type: Type of relationship
            strength: Relationship strength (0-1)
            metadata: Additional relationship metadata
            
        Returns:
            Success status
        """
        await self.ensure_connected()
        
        # Use CREATE method for SCHEMAFULL tables
        relationship_data = {
            "in": from_id,
            "out": to_id,
            "type": relationship_type.value,
            "strength": strength,
            "metadata": metadata or {},
            "created_at": datetime.utcnow().isoformat()
        }
        
        result = await self.client.create("relates_to", relationship_data)
        return bool(result)
    
    async def detect_relationships(
        self,
        entity_id: str,
        candidate_ids: List[str],
        threshold: float = 0.7
    ) -> List[Tuple[str, EntityRelationType, float]]:
        """
        Automatically detect relationships between an entity and candidates.
        
        Uses embedding similarity and content analysis to detect relationships.
        
        Args:
            entity_id: Source entity ID
            candidate_ids: List of candidate entity IDs
            threshold: Minimum similarity threshold
            
        Returns:
            List of (target_id, relationship_type, strength) tuples
        """
        await self.ensure_connected()
        
        # Get entity embedding
        entity_query = f"SELECT embedding, content, metadata FROM archon_crawled_pages WHERE id = '{entity_id}'"
        entity_result = await self.client.query(entity_query)
        
        if not entity_result or not entity_result[0]:
            return []
        
        entity = entity_result[0][0] if isinstance(entity_result[0], list) else entity_result[0]
        entity_embedding = entity.get("embedding")
        entity_content = entity.get("content", "")
        
        relationships = []
        
        # Check each candidate
        for candidate_id in candidate_ids:
            # Get candidate data
            cand_query = f"SELECT embedding, content, metadata FROM archon_crawled_pages WHERE id = '{candidate_id}'"
            cand_result = await self.client.query(cand_query)
            
            if not cand_result or not cand_result[0]:
                continue
            
            candidate = cand_result[0][0] if isinstance(cand_result[0], list) else cand_result[0]
            cand_embedding = candidate.get("embedding")
            cand_content = candidate.get("content", "")
            
            if not cand_embedding:
                continue
            
            # Calculate similarity
            similarity = self.vector_service.cosine_similarity(entity_embedding, cand_embedding)
            
            if similarity >= threshold:
                # Determine relationship type based on similarity and content
                rel_type, strength = self._infer_relationship_type(
                    entity_content, cand_content, similarity
                )
                relationships.append((candidate_id, rel_type, strength))
        
        return relationships
    
    async def batch_create_relationships(
        self,
        relationships: List[Tuple[str, str, EntityRelationType, float]]
    ) -> int:
        """
        Create multiple relationships in batch.
        
        Args:
            relationships: List of (from_id, to_id, type, strength) tuples
            
        Returns:
            Number of relationships created
        """
        await self.ensure_connected()
        
        created = 0
        for from_id, to_id, rel_type, strength in relationships:
            success = await self.create_relationship(
                from_id, to_id, rel_type, strength
            )
            if success:
                created += 1
        
        return created
    
    # =========================================
    # Graph-Enhanced Storage
    # =========================================
    
    async def store_with_relationships(
        self,
        content: str,
        embedding: List[float],
        metadata: Dict[str, Any],
        table: str = "archon_crawled_pages",
        auto_detect_relationships: bool = True,
        relationship_candidates: Optional[int] = 10
    ) -> Tuple[str, List[Tuple[str, EntityRelationType, float]]]:
        """
        Store content with automatic relationship detection and creation.
        
        Args:
            content: Content to store
            embedding: Content embedding
            metadata: Content metadata
            table: Target table
            auto_detect_relationships: Automatically detect and create relationships
            relationship_candidates: Number of candidates to check for relationships
            
        Returns:
            Tuple of (document_id, created_relationships)
        """
        await self.ensure_connected()
        
        # Store the document
        doc_data = {
            "content": content,
            "embedding": embedding,
            "metadata": metadata,
            "created_at": datetime.utcnow().isoformat()
        }
        
        result = await self.client.create(table, doc_data)
        doc_id = str(result.get("id")) if isinstance(result, dict) else str(result)
        
        created_relationships = []
        
        if auto_detect_relationships:
            # Find similar documents for relationship detection
            similar = await self.vector_service.vector_search(
                table=table,
                query_embedding=embedding,
                limit=relationship_candidates + 1  # +1 to exclude self
            )
            
            # Remove self from results
            candidate_ids = [
                str(s.get("id")) for s in similar 
                if str(s.get("id")) != doc_id
            ]
            
            # Detect and create relationships
            relationships = await self.detect_relationships(
                doc_id, candidate_ids
            )
            
            for target_id, rel_type, strength in relationships:
                success = await self.create_relationship(
                    doc_id, target_id, rel_type, strength
                )
                if success:
                    created_relationships.append((target_id, rel_type, strength))
        
        return doc_id, created_relationships
    
    # =========================================
    # Advanced Query Patterns
    # =========================================
    
    async def community_aware_search(
        self,
        query_embedding: List[float],
        limit: int = 10,
        community_weight: float = 0.3
    ) -> List[UnifiedSearchResult]:
        """
        Search with community awareness for better context.
        
        Leverages community detection to boost results from relevant
        knowledge communities.
        
        Args:
            query_embedding: Query vector
            limit: Maximum results
            community_weight: Weight for community membership
            
        Returns:
            Community-aware search results
        """
        await self.ensure_connected()
        
        # First find most relevant communities
        community_query = """
        LET $community_scores = (
            SELECT id, name,
                   vector::similarity::cosine(summary_embedding, $query_embedding) AS relevance
            FROM community
            WHERE summary_embedding != NONE
            ORDER BY relevance DESC
            LIMIT 3
        );
        
        -- Get documents from relevant communities with boost
        LET $community_docs = (
            SELECT doc.*,
                   vector::similarity::cosine(doc.embedding, $query_embedding) AS vector_score,
                   com.relevance * $community_weight AS community_boost
            FROM $community_scores AS com
            JOIN archon_crawled_pages AS doc ON doc.community_id = com.id
        );
        
        -- Also get non-community documents
        LET $regular_docs = (
            SELECT *,
                   vector::similarity::cosine(embedding, $query_embedding) AS vector_score,
                   0 AS community_boost
            FROM archon_crawled_pages
            WHERE community_id = NONE
            AND vector_score > 0.5
            LIMIT $limit
        );
        
        -- Combine and score
        SELECT *,
               vector_score + community_boost AS combined_score
        FROM (
            SELECT * FROM $community_docs
            UNION
            SELECT * FROM $regular_docs
        )
        ORDER BY combined_score DESC
        LIMIT $limit;
        """
        
        params = {
            "query_embedding": query_embedding,
            "community_weight": community_weight,
            "limit": limit
        }
        
        results = await self.client.query(community_query, params)
        return self._parse_unified_results(results, 0.7, 0.3)
    
    async def path_aware_search(
        self,
        start_id: str,
        target_embedding: List[float],
        max_depth: int = 3,
        limit: int = 5
    ) -> List[List[str]]:
        """
        Find paths from a starting document to documents similar to target.
        
        Useful for understanding how knowledge connects.
        
        Args:
            start_id: Starting document ID
            target_embedding: Target embedding to find
            max_depth: Maximum path depth
            limit: Maximum paths to return
            
        Returns:
            List of paths (each path is a list of document IDs)
        """
        await self.ensure_connected()
        
        query = f"""
        -- Find target documents similar to embedding
        LET $targets = (
            SELECT id
            FROM archon_crawled_pages
            WHERE vector::similarity::cosine(embedding, $target_embedding) > 0.8
            LIMIT 5
        );
        
        -- Find paths from start to targets
        LET $paths = (
            SELECT path
            FROM (
                TRAVERSE ->relates_to->archon_crawled_pages
                FROM '{start_id}'
                TO $targets
                DEPTH 1..{max_depth}
                STRATEGY SHORTEST
            )
            LIMIT {limit}
        );
        
        RETURN $paths;
        """
        
        params = {"target_embedding": target_embedding}
        results = await self.client.query(query, params)
        
        # Extract paths
        paths = []
        if results and results[0]:
            for path_result in results[0]:
                if isinstance(path_result, dict) and "path" in path_result:
                    paths.append(path_result["path"])
        
        return paths
    
    # =========================================
    # Helper Methods
    # =========================================
    
    def _build_filter_clause(self, conditions: Dict[str, Any]) -> str:
        """Build WHERE clause from filter conditions."""
        clauses = []
        for key, value in conditions.items():
            if isinstance(value, str):
                clauses.append(f"{key} = '{value}'")
            elif isinstance(value, (list, tuple)):
                values = ", ".join(f"'{v}'" if isinstance(v, str) else str(v) for v in value)
                clauses.append(f"{key} IN [{values}]")
            else:
                clauses.append(f"{key} = {value}")
        return " AND ".join(clauses)
    
    def _infer_relationship_type(
        self,
        content1: str,
        content2: str,
        similarity: float
    ) -> Tuple[EntityRelationType, float]:
        """
        Infer relationship type from content and similarity.
        
        This is a simplified version - in production, use NLP/LLM for better inference.
        """
        content1_lower = content1.lower()
        content2_lower = content2.lower()
        
        # Check for specific patterns
        if "test" in content1_lower and "test" not in content2_lower:
            return EntityRelationType.TESTS, similarity * 0.9
        elif "implement" in content1_lower:
            return EntityRelationType.IMPLEMENTS, similarity * 0.8
        elif "version" in content1_lower or "v2" in content1_lower:
            return EntityRelationType.VERSION_OF, similarity * 0.85
        elif similarity > 0.9:
            return EntityRelationType.SIMILAR_TO, similarity
        elif similarity > 0.8:
            return EntityRelationType.REFERENCES, similarity * 0.9
        else:
            return EntityRelationType.MENTIONS, similarity * 0.7
    
    def _parse_unified_results(
        self,
        raw_results: List[Any],
        vector_weight: float,
        graph_weight: float
    ) -> List[UnifiedSearchResult]:
        """Parse raw query results into UnifiedSearchResult objects."""
        results = []
        
        if not raw_results or not raw_results[0]:
            return results
        
        result_list = raw_results[0] if isinstance(raw_results[0], list) else [raw_results[0]]
        
        for item in result_list:
            if not isinstance(item, dict):
                continue
            
            result = UnifiedSearchResult(
                id=str(item.get("id", "")),
                content=item.get("content", ""),
                metadata=item.get("metadata", {}),
                vector_score=float(item.get("vector_score", 0.0)),
                graph_score=float(item.get("graph_score", 0.0)),
                combined_score=float(item.get("combined_score", 0.0)),
                relationships=item.get("related_entities", []),
                path_from_query=item.get("path", None),
                community_id=item.get("community_id", None)
            )
            results.append(result)
        
        return results


# Singleton instance
_unified_service = None


def get_unified_service(client: Optional[AsyncSurreal] = None) -> SurrealUnifiedService:
    """Get or create singleton unified service instance."""
    global _unified_service
    if _unified_service is None:
        _unified_service = SurrealUnifiedService(client)
    return _unified_service