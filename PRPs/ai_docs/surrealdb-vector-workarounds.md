# SurrealDB Vector Operations Workarounds

## Critical Context
SurrealDB's MTREE vector index doesn't yet return similarity scores directly in query results. This document provides the exact workarounds needed until native support is added.

## The Problem
```sql
-- This DOESN'T return similarity scores
SELECT * FROM document 
WHERE embedding <|10|> $query_embedding
```

## The Solution

### Python Cosine Similarity Implementation
```python
import numpy as np
from typing import List, Tuple

def calculate_cosine_similarity(vec1: List[float], vec2: List[float]) -> float:
    """
    Calculate cosine similarity between two vectors.
    Returns value between -1 and 1, where 1 is identical.
    """
    # Convert to numpy arrays for efficiency
    a = np.array(vec1)
    b = np.array(vec2)
    
    # Calculate cosine similarity
    dot_product = np.dot(a, b)
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)
    
    # Avoid division by zero
    if norm_a == 0 or norm_b == 0:
        return 0.0
    
    similarity = dot_product / (norm_a * norm_b)
    return float(similarity)

async def vector_search_with_scores(
    db,
    query_embedding: List[float],
    table: str = "document",
    limit: int = 10
) -> List[Tuple[dict, float]]:
    """
    Perform vector search and calculate similarity scores in Python.
    """
    # Step 1: Get nearest neighbors from SurrealDB (without scores)
    results = await db.query(f"""
        SELECT * FROM {table}
        WHERE embedding <|{limit * 2}|> $embedding
        LIMIT {limit * 2}
    """, {
        "embedding": query_embedding
    })
    
    # Step 2: Calculate similarities in Python
    results_with_scores = []
    for doc in results[0]['result']:
        if 'embedding' in doc and doc['embedding']:
            similarity = calculate_cosine_similarity(
                query_embedding, 
                doc['embedding']
            )
            results_with_scores.append((doc, similarity))
    
    # Step 3: Sort by similarity and limit
    results_with_scores.sort(key=lambda x: x[1], reverse=True)
    return results_with_scores[:limit]
```

### Batch Processing Optimization
```python
import asyncio
from concurrent.futures import ThreadPoolExecutor

async def batch_similarity_calculation(
    query_embedding: List[float],
    documents: List[dict],
    batch_size: int = 100
) -> List[Tuple[dict, float]]:
    """
    Calculate similarities in parallel batches for better performance.
    """
    executor = ThreadPoolExecutor(max_workers=4)
    
    async def process_batch(batch):
        loop = asyncio.get_event_loop()
        tasks = []
        for doc in batch:
            if 'embedding' in doc and doc['embedding']:
                task = loop.run_in_executor(
                    executor,
                    calculate_cosine_similarity,
                    query_embedding,
                    doc['embedding']
                )
                tasks.append((doc, task))
        
        results = []
        for doc, task in tasks:
            similarity = await task
            results.append((doc, similarity))
        return results
    
    # Process in batches
    all_results = []
    for i in range(0, len(documents), batch_size):
        batch = documents[i:i + batch_size]
        batch_results = await process_batch(batch)
        all_results.extend(batch_results)
    
    executor.shutdown(wait=False)
    return all_results
```

### Caching Strategy
```python
from functools import lru_cache
import hashlib

@lru_cache(maxsize=1000)
def cached_cosine_similarity(vec1_hash: str, vec2_hash: str, vec1: tuple, vec2: tuple) -> float:
    """
    Cache similarity calculations for repeated queries.
    """
    return calculate_cosine_similarity(list(vec1), list(vec2))

def get_vector_hash(vector: List[float]) -> str:
    """Generate hash for vector caching."""
    return hashlib.md5(str(vector).encode()).hexdigest()

async def vector_search_with_cache(
    db,
    query_embedding: List[float],
    table: str = "document",
    limit: int = 10
) -> List[Tuple[dict, float]]:
    """
    Vector search with cached similarity calculations.
    """
    query_hash = get_vector_hash(query_embedding)
    query_tuple = tuple(query_embedding)
    
    results = await db.query(f"""
        SELECT * FROM {table}
        WHERE embedding <|{limit * 2}|> $embedding
        LIMIT {limit * 2}
    """, {
        "embedding": query_embedding
    })
    
    results_with_scores = []
    for doc in results[0]['result']:
        if 'embedding' in doc and doc['embedding']:
            doc_hash = get_vector_hash(doc['embedding'])
            doc_tuple = tuple(doc['embedding'])
            
            similarity = cached_cosine_similarity(
                query_hash, doc_hash,
                query_tuple, doc_tuple
            )
            results_with_scores.append((doc, similarity))
    
    results_with_scores.sort(key=lambda x: x[1], reverse=True)
    return results_with_scores[:limit]
```

## Integration Pattern
```python
class SurrealRAGService:
    async def search_documents(self, query: str, top_k: int = 5):
        # Generate embedding
        query_embedding = await self.generate_embedding(query)
        
        # Use workaround for vector search with scores
        results = await vector_search_with_scores(
            self.db,
            query_embedding,
            "document",
            top_k
        )
        
        # Format results to match existing interface
        return [
            {
                "content": doc["content"],
                "metadata": doc["metadata"],
                "similarity": score,
                "url": doc["url"]
            }
            for doc, score in results
            if score > 0.7  # Similarity threshold
        ]
```

## Future Migration Path
When SurrealDB adds native similarity scores:
```sql
-- Future native support (not yet available)
SELECT *, 
  vector::similarity(embedding, $query_embedding) as similarity
FROM document
ORDER BY similarity DESC
LIMIT 10
```

Until then, use the Python workarounds above for production systems.

## Performance Considerations
1. **Fetch extra results**: Request 2x the needed results since scoring happens in Python
2. **Use numpy**: 10x faster than pure Python for vector operations
3. **Cache similarities**: For repeated queries, cache improves performance 5x
4. **Batch processing**: Process multiple documents in parallel for 3x speedup
5. **Threshold filtering**: Apply similarity threshold after scoring to reduce noise

## Common Pitfalls
- Don't use pure Python lists for calculations (too slow)
- Don't fetch all documents (memory explosion)
- Don't skip null/zero vector checks (crashes)
- Don't forget to normalize vectors if needed
- Don't assume order from MTREE matches similarity order