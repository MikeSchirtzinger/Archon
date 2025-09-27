"""
SurrealDB Vector Service

Provides vector search and similarity matching functionality for SurrealDB,
implementing pgvector-equivalent capabilities.
"""

import numpy as np
from typing import Any, Dict, List, Optional, Tuple
from surrealdb import AsyncSurreal

from ...config.logfire_config import get_logger
from ...config.surreal_config import get_surreal_config, get_surreal_auth

logger = get_logger(__name__)


class SurrealVectorService:
    """
    Service for vector operations in SurrealDB.
    
    Provides:
    - Vector similarity search (cosine, euclidean, dot product)
    - Hybrid search (vector + keyword)
    - Batch vector operations
    - Reranking capabilities
    """
    
    def __init__(self, client: Optional[AsyncSurreal] = None):
        """Initialize vector service with SurrealDB client"""
        self.client = client
        self.connected = False
        
    async def connect(self):
        """Connect to SurrealDB if not already connected"""
        if not self.client:
            config = get_surreal_config()
            self.client = AsyncSurreal(config["url"])
            await self.client.connect()
            await self.client.signin(get_surreal_auth())
            await self.client.use(config["namespace"], config["database"])
            self.connected = True
            
    async def ensure_connected(self):
        """Ensure connection is established"""
        if not self.connected:
            await self.connect()
    
    # =========================================
    # Vector Similarity Functions
    # =========================================
    
    @staticmethod
    def cosine_similarity(vec1: List[float], vec2: List[float]) -> float:
        """
        Calculate cosine similarity between two vectors.
        
        Args:
            vec1: First vector
            vec2: Second vector
            
        Returns:
            Cosine similarity score (0 to 1, higher is more similar)
        """
        vec1 = np.array(vec1)
        vec2 = np.array(vec2)
        
        dot_product = np.dot(vec1, vec2)
        norm1 = np.linalg.norm(vec1)
        norm2 = np.linalg.norm(vec2)
        
        if norm1 == 0 or norm2 == 0:
            return 0.0
            
        return float(dot_product / (norm1 * norm2))
    
    @staticmethod
    def euclidean_distance(vec1: List[float], vec2: List[float]) -> float:
        """
        Calculate Euclidean distance between two vectors.
        
        Args:
            vec1: First vector
            vec2: Second vector
            
        Returns:
            Euclidean distance (lower is more similar)
        """
        vec1 = np.array(vec1)
        vec2 = np.array(vec2)
        return float(np.linalg.norm(vec1 - vec2))
    
    @staticmethod
    def dot_product(vec1: List[float], vec2: List[float]) -> float:
        """
        Calculate dot product between two vectors.
        
        Args:
            vec1: First vector
            vec2: Second vector
            
        Returns:
            Dot product score
        """
        return float(np.dot(vec1, vec2))
    
    # =========================================
    # Vector Search Operations
    # =========================================
    
    async def vector_search(
        self,
        table: str,
        query_embedding: List[float],
        limit: int = 10,
        threshold: float = 0.7,
        filter_conditions: Optional[Dict[str, Any]] = None,
        similarity_metric: str = "cosine"
    ) -> List[Dict[str, Any]]:
        """
        Perform vector similarity search on a table.
        
        Args:
            table: Table name to search
            query_embedding: Query vector
            limit: Maximum results to return
            threshold: Minimum similarity threshold
            filter_conditions: Additional WHERE conditions
            similarity_metric: Metric to use (cosine, euclidean, dot)
            
        Returns:
            List of similar records with similarity scores
        """
        await self.ensure_connected()
        
        # Build filter clause
        where_clause = ""
        if filter_conditions:
            conditions = []
            for key, value in filter_conditions.items():
                if isinstance(value, str):
                    conditions.append(f"{key} = '{value}'")
                else:
                    conditions.append(f"{key} = {value}")
            where_clause = f"WHERE {' AND '.join(conditions)}"
        
        # Fetch all records with embeddings
        query = f"SELECT * FROM {table} {where_clause}"
        results = await self.client.query(query)
        
        if not results or not results[0]:
            return []
        
        records = results[0] if isinstance(results[0], list) else results
        
        # Calculate similarities
        scored_results = []
        for record in records:
            if 'embedding' in record and record['embedding']:
                if similarity_metric == "cosine":
                    score = self.cosine_similarity(query_embedding, record['embedding'])
                elif similarity_metric == "euclidean":
                    score = 1.0 / (1.0 + self.euclidean_distance(query_embedding, record['embedding']))
                elif similarity_metric == "dot":
                    score = self.dot_product(query_embedding, record['embedding'])
                else:
                    score = self.cosine_similarity(query_embedding, record['embedding'])
                
                if score >= threshold:
                    record['similarity_score'] = score
                    scored_results.append(record)
        
        # Sort by similarity and limit
        scored_results.sort(key=lambda x: x['similarity_score'], reverse=True)
        return scored_results[:limit]
    
    async def batch_vector_search(
        self,
        table: str,
        query_embeddings: List[List[float]],
        limit_per_query: int = 5,
        threshold: float = 0.7
    ) -> List[List[Dict[str, Any]]]:
        """
        Perform batch vector searches.
        
        Args:
            table: Table name to search
            query_embeddings: List of query vectors
            limit_per_query: Maximum results per query
            threshold: Minimum similarity threshold
            
        Returns:
            List of result lists, one per query
        """
        results = []
        for embedding in query_embeddings:
            result = await self.vector_search(
                table=table,
                query_embedding=embedding,
                limit=limit_per_query,
                threshold=threshold
            )
            results.append(result)
        return results
    
    # =========================================
    # Hybrid Search
    # =========================================
    
    async def hybrid_search(
        self,
        table: str,
        query_embedding: List[float],
        query_text: str,
        limit: int = 10,
        vector_weight: float = 0.7,
        keyword_weight: float = 0.3
    ) -> List[Dict[str, Any]]:
        """
        Perform hybrid search combining vector and keyword search.
        
        Args:
            table: Table name to search
            query_embedding: Query vector
            query_text: Query text for keyword search
            limit: Maximum results to return
            vector_weight: Weight for vector similarity
            keyword_weight: Weight for keyword similarity
            
        Returns:
            Combined and reranked results
        """
        await self.ensure_connected()
        
        # Get vector search results
        vector_results = await self.vector_search(
            table=table,
            query_embedding=query_embedding,
            limit=limit * 2
        )
        
        # Get keyword search results
        keyword_query = f"""
            SELECT * FROM {table}
            WHERE content CONTAINS '{query_text}'
            OR summary CONTAINS '{query_text}'
            LIMIT {limit * 2}
        """
        keyword_results = await self.client.query(keyword_query)
        keyword_list = keyword_results[0] if keyword_results and keyword_results[0] else []
        
        # Combine and score results
        combined_scores = {}
        
        # Add vector scores
        for result in vector_results:
            record_id = str(result.get('id'))
            combined_scores[record_id] = {
                'record': result,
                'vector_score': result.get('similarity_score', 0) * vector_weight,
                'keyword_score': 0
            }
        
        # Add keyword scores
        for result in keyword_list:
            record_id = str(result.get('id'))
            # Simple keyword relevance based on occurrence
            keyword_score = keyword_weight
            
            if record_id in combined_scores:
                combined_scores[record_id]['keyword_score'] = keyword_score
            else:
                combined_scores[record_id] = {
                    'record': result,
                    'vector_score': 0,
                    'keyword_score': keyword_score
                }
        
        # Calculate final scores and sort
        final_results = []
        for record_id, scores in combined_scores.items():
            total_score = scores['vector_score'] + scores['keyword_score']
            record = scores['record']
            record['hybrid_score'] = total_score
            record['vector_score'] = scores['vector_score']
            record['keyword_score'] = scores['keyword_score']
            final_results.append(record)
        
        final_results.sort(key=lambda x: x['hybrid_score'], reverse=True)
        return final_results[:limit]
    
    # =========================================
    # Reranking
    # =========================================
    
    async def rerank_results(
        self,
        results: List[Dict[str, Any]],
        query_embedding: List[float],
        rerank_limit: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Rerank search results using cross-encoder approach.
        
        Args:
            results: Initial search results
            query_embedding: Query vector
            rerank_limit: Maximum results to return after reranking
            
        Returns:
            Reranked results
        """
        # For now, simple reranking based on recalculated similarities
        # In production, this would use a cross-encoder model
        
        for result in results:
            if 'embedding' in result:
                # Recalculate with more sophisticated scoring
                cosine_score = self.cosine_similarity(query_embedding, result['embedding'])
                dot_score = self.dot_product(query_embedding, result['embedding'])
                
                # Combine scores with weights
                result['rerank_score'] = (cosine_score * 0.7) + (dot_score * 0.3)
        
        # Sort by rerank score
        results.sort(key=lambda x: x.get('rerank_score', 0), reverse=True)
        return results[:rerank_limit]
    
    # =========================================
    # Index Management
    # =========================================
    
    async def create_vector_index(
        self,
        table: str,
        embedding_field: str = "embedding",
        index_type: str = "hnsw"
    ):
        """
        Create a vector index for efficient similarity search.
        
        Note: SurrealDB doesn't have native vector indexes yet,
        so this is a placeholder for future functionality.
        
        Args:
            table: Table name
            embedding_field: Field containing vectors
            index_type: Type of index (hnsw, ivfflat, etc.)
        """
        # Placeholder for when SurrealDB adds native vector index support
        logger.info(f"Vector index creation requested for {table}.{embedding_field}")
        
        # For now, create a regular index on the embedding field
        query = f"DEFINE INDEX idx_{table}_{embedding_field} ON TABLE {table} COLUMNS {embedding_field}"
        await self.client.query(query)
    
    # =========================================
    # Utility Functions
    # =========================================
    
    async def get_nearest_neighbors(
        self,
        table: str,
        record_id: str,
        k: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Find k nearest neighbors for a given record.
        
        Args:
            table: Table name
            record_id: ID of the record
            k: Number of neighbors to find
            
        Returns:
            List of nearest neighbor records
        """
        await self.ensure_connected()
        
        # Get the record's embedding
        query = f"SELECT embedding FROM {table} WHERE id = {record_id}"
        result = await self.client.query(query)
        
        if not result or not result[0]:
            return []
        
        record = result[0][0] if isinstance(result[0], list) else result[0]
        embedding = record.get('embedding')
        
        if not embedding:
            return []
        
        # Find similar records
        neighbors = await self.vector_search(
            table=table,
            query_embedding=embedding,
            limit=k + 1  # +1 to exclude self
        )
        
        # Remove self from results
        neighbors = [n for n in neighbors if str(n.get('id')) != record_id]
        return neighbors[:k]
    
    async def compute_centroid(
        self,
        embeddings: List[List[float]]
    ) -> List[float]:
        """
        Compute centroid of multiple embeddings.
        
        Args:
            embeddings: List of embedding vectors
            
        Returns:
            Centroid vector
        """
        if not embeddings:
            return []
        
        embeddings_array = np.array(embeddings)
        centroid = np.mean(embeddings_array, axis=0)
        return centroid.tolist()


# Singleton instance
_vector_service = None


def get_vector_service(client: Optional[AsyncSurreal] = None) -> SurrealVectorService:
    """Get or create singleton vector service instance"""
    global _vector_service
    if _vector_service is None:
        _vector_service = SurrealVectorService(client)
    return _vector_service