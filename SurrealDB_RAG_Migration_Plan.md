# SurrealDB RAG & GraphRAG Migration Plan for Archon

## Executive Summary

This document outlines the migration strategy for transitioning Archon's current PostgreSQL/pgvector-based RAG implementation to SurrealDB, while adding GraphRAG capabilities for enhanced knowledge retrieval through graph relationships.

## Current Architecture Analysis

### Existing RAG Stack
- **Database**: PostgreSQL with pgvector extension
- **Embeddings**: OpenAI text-embedding-3-small (1536 dimensions)
- **Search Strategies**:
  - Base vector similarity search (cosine distance)
  - Hybrid search (vector + keyword)
  - Reranking with CrossEncoder
  - Contextual embeddings enhancement
  - Agentic RAG for code examples

### Current Data Model
```sql
-- Sources table
archon_sources (
  source_id TEXT PRIMARY KEY,
  summary TEXT,
  title TEXT,
  metadata JSONB
)

-- Document chunks with embeddings
archon_crawled_pages (
  id BIGSERIAL PRIMARY KEY,
  url VARCHAR,
  chunk_number INTEGER,
  content TEXT,
  metadata JSONB,
  source_id TEXT,
  embedding VECTOR(1536)
)

-- Code examples with embeddings
archon_code_examples (
  id BIGSERIAL PRIMARY KEY,
  url VARCHAR,
  chunk_number INTEGER,
  content TEXT,
  summary TEXT,
  metadata JSONB,
  source_id TEXT,
  embedding VECTOR(1536)
)
```

## SurrealDB Architecture Design

### Core Benefits of Migration
1. **Unified Multi-Model**: Combine document, graph, and vector search in single queries
2. **Native Graph Support**: Built-in RELATE statements for knowledge graph relationships
3. **Real-time Updates**: LIVE queries for reactive knowledge base updates
4. **Schemaless Flexibility**: Easier adaptation to varying document structures
5. **Embedded Option**: Can run in-process for development/testing

### Proposed SurrealDB Schema

```surreal
-- Define namespace and database
USE NS archon DB knowledge;

-- ============================================
-- SOURCES TABLE (Knowledge Sources)
-- ============================================
DEFINE TABLE source SCHEMAFULL
  PERMISSIONS
    FOR select WHERE true
    FOR create, update, delete WHERE $auth.role = "admin";

DEFINE FIELD source_id ON source TYPE string;
DEFINE FIELD title ON source TYPE string;
DEFINE FIELD summary ON source TYPE option<string>;
DEFINE FIELD total_word_count ON source TYPE number DEFAULT 0;
DEFINE FIELD knowledge_type ON source TYPE string 
  ASSERT $value IN ["documentation", "tutorial", "api_reference", "blog", "research", "code"];
DEFINE FIELD tags ON source TYPE set<string>;
DEFINE FIELD metadata ON source TYPE object;
DEFINE FIELD created_at ON source VALUE time::now() READONLY;
DEFINE FIELD updated_at ON source VALUE time::now();

DEFINE INDEX idx_source_id ON source FIELDS source_id UNIQUE;
DEFINE INDEX idx_source_type ON source FIELDS knowledge_type;
DEFINE INDEX idx_source_tags ON source FIELDS tags;

-- ============================================
-- DOCUMENT CHUNKS TABLE
-- ============================================
DEFINE TABLE document SCHEMAFULL
  PERMISSIONS
    FOR select WHERE true
    FOR create, update, delete WHERE $auth.role = "admin";

DEFINE FIELD url ON document TYPE string;
DEFINE FIELD chunk_number ON document TYPE number;
DEFINE FIELD content ON document TYPE string;
DEFINE FIELD content_length ON document VALUE string::len(content);
DEFINE FIELD embedding ON document TYPE array<float>;
DEFINE FIELD embedding_model ON document TYPE string DEFAULT "text-embedding-3-small";
DEFINE FIELD metadata ON document TYPE object;
DEFINE FIELD contextual_embedding ON document TYPE option<bool>;
DEFINE FIELD created_at ON document VALUE time::now() READONLY;

-- Source relationship
DEFINE FIELD source ON document TYPE record<source>;

-- Vector search index (when SurrealDB adds native vector index support)
-- For now, we'll implement custom vector search functions
DEFINE INDEX idx_document_url ON document FIELDS url;
DEFINE INDEX idx_document_source ON document FIELDS source;

-- ============================================
-- CODE EXAMPLES TABLE
-- ============================================
DEFINE TABLE code_example SCHEMAFULL
  PERMISSIONS
    FOR select WHERE true
    FOR create, update, delete WHERE $auth.role = "admin";

DEFINE FIELD url ON code_example TYPE string;
DEFINE FIELD chunk_number ON code_example TYPE number;
DEFINE FIELD content ON code_example TYPE string;
DEFINE FIELD language ON code_example TYPE option<string>;
DEFINE FIELD summary ON code_example TYPE option<string>;
DEFINE FIELD function_names ON code_example TYPE set<string>;
DEFINE FIELD class_names ON code_example TYPE set<string>;
DEFINE FIELD imports ON code_example TYPE set<string>;
DEFINE FIELD embedding ON code_example TYPE array<float>;
DEFINE FIELD metadata ON code_example TYPE object;
DEFINE FIELD created_at ON code_example VALUE time::now() READONLY;

-- Source relationship
DEFINE FIELD source ON code_example TYPE record<source>;

DEFINE INDEX idx_code_url ON code_example FIELDS url;
DEFINE INDEX idx_code_language ON code_example FIELDS language;
DEFINE INDEX idx_code_functions ON code_example FIELDS function_names;

-- ============================================
-- GRAPH RELATIONSHIPS (GraphRAG)
-- ============================================

-- Document References (document cites/references another)
DEFINE TABLE references TYPE RELATION 
  IN document OUT document
  PERMISSIONS
    FOR select WHERE true
    FOR create, update, delete WHERE $auth.role = "admin";

DEFINE FIELD reference_type ON references TYPE string 
  ASSERT $value IN ["cites", "extends", "implements", "uses", "related"];
DEFINE FIELD confidence ON references TYPE float DEFAULT 1.0;
DEFINE FIELD context ON references TYPE option<string>;
DEFINE FIELD created_at ON references VALUE time::now() READONLY;

-- Code Dependencies (code example uses/imports from another)
DEFINE TABLE depends_on TYPE RELATION
  IN code_example OUT code_example
  PERMISSIONS
    FOR select WHERE true
    FOR create, update, delete WHERE $auth.role = "admin";

DEFINE FIELD dependency_type ON depends_on TYPE string
  ASSERT $value IN ["imports", "extends", "implements", "calls", "instantiates"];
DEFINE FIELD symbols ON depends_on TYPE set<string>;
DEFINE FIELD created_at ON depends_on VALUE time::now() READONLY;

-- Topic Relationships (document/code belongs to topic)
DEFINE TABLE topic SCHEMALESS
  PERMISSIONS
    FOR select WHERE true
    FOR create, update, delete WHERE $auth.role = "admin";

DEFINE FIELD name ON topic TYPE string;
DEFINE FIELD description ON topic TYPE option<string>;
DEFINE FIELD parent_topic ON topic TYPE option<record<topic>>;
DEFINE FIELD keywords ON topic TYPE set<string>;

DEFINE INDEX idx_topic_name ON topic FIELDS name UNIQUE;

-- Document/Code to Topic relationships
DEFINE TABLE covers TYPE RELATION
  IN record<document | code_example> OUT topic;

DEFINE FIELD relevance ON covers TYPE float DEFAULT 1.0;
DEFINE FIELD primary ON covers TYPE bool DEFAULT false;

-- Semantic Similarity Relationships (for GraphRAG traversal)
DEFINE TABLE similar_to TYPE RELATION
  IN record<document | code_example> OUT record<document | code_example>
  PERMISSIONS
    FOR select WHERE true
    FOR create, update, delete WHERE $auth.role = "admin";

DEFINE FIELD similarity_score ON similar_to TYPE float;
DEFINE FIELD similarity_type ON similar_to TYPE string 
  ASSERT $value IN ["semantic", "structural", "topical"];
DEFINE FIELD created_at ON similar_to VALUE time::now() READONLY;

-- ============================================
-- VECTOR SEARCH FUNCTIONS
-- ============================================

-- Custom function for cosine similarity (until native support)
DEFINE FUNCTION fn::cosine_similarity($vec1: array, $vec2: array) {
  // This will be implemented in SurrealDB's embedded functions
  // For now, we'll handle this in the application layer
  // or wait for native vector index support
};

-- Function to find similar documents
DEFINE FUNCTION fn::search_documents(
  $query_embedding: array,
  $limit: number,
  $threshold: float
) {
  // Implementation will use native vector search when available
  // For now, we implement in application layer
};

-- ============================================
-- GRAPH TRAVERSAL QUERIES FOR GraphRAG
-- ============================================

-- Example: Find related documents through graph relationships
-- This combines vector similarity with graph traversal
/*
SELECT 
  *,
  ->references->document AS cited_docs,
  ->covers->topic<-covers<-document AS topic_related,
  ->similar_to(WHERE similarity_score > 0.8)->document AS similar_docs
FROM document
WHERE vector::similarity(embedding, $query_embedding) > 0.7
LIMIT 10;
*/

-- ============================================
-- PROJECTS & TASKS INTEGRATION
-- ============================================

DEFINE TABLE project SCHEMAFULL;

DEFINE FIELD title ON project TYPE string;
DEFINE FIELD description ON project TYPE option<string>;
DEFINE FIELD github_repo ON project TYPE option<string>;
DEFINE FIELD docs ON project TYPE array DEFAULT [];
DEFINE FIELD features ON project TYPE array DEFAULT [];
DEFINE FIELD created_at ON project VALUE time::now() READONLY;
DEFINE FIELD updated_at ON project VALUE time::now();

-- Project uses sources relationship
DEFINE TABLE uses_source TYPE RELATION
  IN project OUT source;

DEFINE FIELD linked_at ON uses_source VALUE time::now() READONLY;
DEFINE FIELD notes ON uses_source TYPE option<string>;

-- Task references documents/code
DEFINE TABLE task SCHEMAFULL;

DEFINE FIELD title ON task TYPE string;
DEFINE FIELD description ON task TYPE option<string>;
DEFINE FIELD status ON task TYPE string 
  ASSERT $value IN ["todo", "doing", "review", "done"];
DEFINE FIELD assignee ON task TYPE string DEFAULT "User";
DEFINE FIELD project ON task TYPE record<project>;

-- Task references documents/code for context
DEFINE TABLE references_content TYPE RELATION
  IN task OUT record<document | code_example>;

DEFINE FIELD reference_reason ON references_content TYPE string;
DEFINE FIELD added_at ON references_content VALUE time::now() READONLY;
```

## Migration Implementation Strategy

### Phase 1: Infrastructure Setup
1. **SurrealDB Deployment**
   - Set up SurrealDB in Docker alongside existing PostgreSQL
   - Configure embedded mode for development
   - Set up distributed mode for production

2. **Connection Layer**
   ```python
   # python/src/server/services/database/surreal_client.py
   from surrealdb import Surreal
   
   class SurrealDBClient:
       def __init__(self, url="ws://localhost:8000/rpc"):
           self.client = Surreal(url)
           
       async def connect(self):
           await self.client.signin({
               "user": "root",
               "pass": "root"
           })
           await self.client.use("archon", "knowledge")
   ```

### Phase 2: Data Migration Services

```python
# python/src/server/services/migration/surreal_migration.py

class SurrealMigrationService:
    """Migrate data from PostgreSQL to SurrealDB"""
    
    async def migrate_sources(self):
        """Migrate archon_sources to source table"""
        sources = await self.pg_client.table("archon_sources").select("*").execute()
        
        for source in sources.data:
            await self.surreal_client.create("source", {
                "source_id": source["source_id"],
                "title": source["title"],
                "summary": source["summary"],
                "metadata": source["metadata"],
                "knowledge_type": source["metadata"].get("knowledge_type", "documentation"),
                "tags": source["metadata"].get("tags", [])
            })
    
    async def migrate_documents_with_embeddings(self):
        """Migrate documents preserving embeddings"""
        # Batch process documents to maintain embeddings
        pass
    
    async def create_graph_relationships(self):
        """Build graph relationships from content analysis"""
        # Analyze documents for references and create RELATE statements
        pass
```

### Phase 3: Enhanced RAG Services

```python
# python/src/server/services/search/surreal_rag_service.py

class SurrealRAGService:
    """Enhanced RAG with GraphRAG capabilities"""
    
    async def hybrid_graph_search(
        self,
        query: str,
        query_embedding: list[float],
        use_graph: bool = True,
        graph_depth: int = 2
    ):
        """
        Combine vector search with graph traversal
        """
        # 1. Initial vector similarity search
        initial_docs = await self.vector_search(query_embedding)
        
        if not use_graph:
            return initial_docs
        
        # 2. Graph expansion from initial results
        expanded_results = []
        for doc in initial_docs:
            # Traverse relationships
            related = await self.surreal_client.query(f"""
                SELECT 
                  *,
                  ->references->document AS cited,
                  ->similar_to->document AS similar,
                  ->covers->topic<-covers<-document AS topic_related
                FROM document:{doc['id']}
                LIMIT {graph_depth}
            """)
            expanded_results.extend(related)
        
        # 3. Re-rank combined results
        return self.rerank_results(expanded_results, query)
    
    async def build_knowledge_graph(self, content: str, doc_id: str):
        """
        Analyze content and create graph relationships
        """
        # Extract entities and references
        entities = self.extract_entities(content)
        references = self.extract_references(content)
        
        # Create topic relationships
        for topic in entities['topics']:
            await self.surreal_client.query(f"""
                RELATE {doc_id}->covers->topic:{topic} 
                SET relevance = {entities['relevance']}
            """)
        
        # Create reference relationships
        for ref in references:
            await self.surreal_client.query(f"""
                RELATE {doc_id}->references->{ref['target']}
                SET reference_type = '{ref['type']}'
            """)
```

### Phase 4: GraphRAG Query Patterns

```python
# Example GraphRAG queries

# 1. Find documents through multi-hop relationships
async def find_related_through_graph(doc_id: str, max_depth: int = 3):
    query = f"""
        SELECT 
          *,
          ->references(->document)*{max_depth} AS reference_chain,
          ->covers->topic<-covers<-document AS shared_topics
        FROM document:{doc_id}
        FETCH reference_chain, shared_topics
    """
    return await surreal_client.query(query)

# 2. Topic-aware search with graph context
async def topic_aware_search(query_embedding: list, topic: str):
    query = f"""
        SELECT *
        FROM document
        WHERE ->covers->topic.name = '{topic}'
        AND vector::similarity(embedding, {query_embedding}) > 0.7
        FETCH ->references->document, ->similar_to->document
    """
    return await surreal_client.query(query)

# 3. Code dependency graph traversal
async def find_code_dependencies(code_id: str):
    query = f"""
        SELECT 
          *,
          ->depends_on->code_example AS direct_deps,
          ->depends_on->code_example->depends_on->code_example AS transitive_deps
        FROM code_example:{code_id}
    """
    return await surreal_client.query(query)
```

## Implementation Roadmap

### Week 1-2: Foundation
- [ ] Set up SurrealDB infrastructure
- [ ] Create SurrealDB connection services
- [ ] Implement basic CRUD operations
- [ ] Create migration scripts

### Week 3-4: Data Migration
- [ ] Migrate sources table
- [ ] Migrate documents with embeddings
- [ ] Migrate code examples
- [ ] Preserve all existing embeddings

### Week 5-6: Graph Construction
- [ ] Implement content analysis for relationships
- [ ] Build document reference graph
- [ ] Create topic hierarchy
- [ ] Establish similarity relationships

### Week 7-8: RAG Enhancement
- [ ] Implement vector search in SurrealDB
- [ ] Add graph traversal to search
- [ ] Integrate GraphRAG into existing search strategies
- [ ] Update MCP RAG module

### Week 9-10: Testing & Optimization
- [ ] Performance benchmarking
- [ ] A/B testing against PostgreSQL
- [ ] Query optimization
- [ ] Index tuning

### Week 11-12: Production Rollout
- [ ] Gradual migration strategy
- [ ] Dual-write period
- [ ] Verification and validation
- [ ] Complete cutover

## Key Advantages of SurrealDB GraphRAG

### 1. Unified Queries
```surreal
-- Single query combining vector, graph, and traditional search
SELECT 
  *,
  vector::similarity(embedding, $query_embedding) AS vector_score,
  ->references->document AS citations,
  ->similar_to(WHERE similarity_score > 0.8) AS related
FROM document
WHERE content CONTAINS $keyword
  AND ->covers->topic.name = $topic
ORDER BY vector_score DESC
LIMIT 10;
```

### 2. Real-time Knowledge Updates
```surreal
-- Live query for knowledge base changes
LIVE SELECT * FROM document 
WHERE source.knowledge_type = "documentation"
  AND created_at > time::now() - 1d;
```

### 3. Relationship-Aware Retrieval
```surreal
-- Find documents connected through multiple relationship types
SELECT *
FROM document
WHERE id IN (
  SELECT ->references->document.id
  UNION
  SELECT ->similar_to->document.id
  UNION  
  SELECT ->covers->topic<-covers<-document.id
)
AND vector::similarity(embedding, $query_embedding) > 0.5;
```

### 4. Contextual Graph Expansion
```python
async def contextual_graph_search(query: str, context_docs: list[str]):
    """
    Search with graph context from previous documents
    """
    # Build context graph
    context_graph = await surreal_client.query(f"""
        SELECT 
          ->references->document AS refs,
          ->covers->topic AS topics
        FROM document
        WHERE id IN {context_docs}
    """)
    
    # Search within context
    results = await surreal_client.query(f"""
        SELECT *
        FROM document
        WHERE (
          id IN {context_graph['refs']} OR
          ->covers->topic IN {context_graph['topics']}
        )
        AND vector::similarity(embedding, $query_embedding) > 0.6
    """)
    
    return results
```

## Performance Considerations

### 1. Embedding Storage
- SurrealDB stores arrays natively, no special vector type needed
- Consider compression for 1536-dim vectors
- Implement batch embedding updates

### 2. Graph Traversal Optimization
- Limit traversal depth for real-time queries
- Pre-compute common graph paths
- Cache frequently accessed subgraphs

### 3. Hybrid Query Performance
- Use indexes on all relationship types
- Implement query result caching
- Consider materialized views for complex patterns

## Monitoring & Observability

### Metrics to Track
1. Query latency comparison (PostgreSQL vs SurrealDB)
2. Graph traversal depth vs result relevance
3. Memory usage for graph operations
4. Embedding computation time
5. Relationship creation rate

### Logging
```python
import structlog

logger = structlog.get_logger()

async def log_graph_query(query_id: str, metrics: dict):
    logger.info(
        "graph_rag_query",
        query_id=query_id,
        vector_results=metrics['vector_count'],
        graph_expansion=metrics['expanded_count'],
        traversal_depth=metrics['depth'],
        total_time_ms=metrics['duration']
    )
```

## Rollback Strategy

1. **Dual Database Period**: Run both PostgreSQL and SurrealDB in parallel
2. **Feature Flags**: Toggle between implementations
3. **Data Sync**: Maintain bidirectional sync during transition
4. **Verification**: Compare results between systems
5. **Quick Rollback**: One-flag switch back to PostgreSQL if issues arise

## Success Criteria

1. **Performance**: 20% improvement in query latency
2. **Relevance**: 15% improvement in search result relevance
3. **Relationships**: Successfully traverse 3+ hop relationships in <100ms
4. **Scale**: Handle 10x current document volume
5. **Developer Experience**: Reduce code complexity by 30%

## Next Steps

1. Review and approve migration plan
2. Set up SurrealDB development environment
3. Create proof-of-concept with subset of data
4. Benchmark performance comparisons
5. Begin phased implementation

## Appendix: SurrealDB Installation

```bash
# Docker setup
docker run -d \
  --name archon-surrealdb \
  -p 8000:8000 \
  -v ./data:/data \
  surrealdb/surrealdb:latest \
  start --user root --pass root \
  --bind 0.0.0.0:8000 \
  file:/data/archon.db

# Or embedded mode for development
surreal start memory --bind 0.0.0.0:8000 --user root --pass root
```

## References

- [SurrealDB Documentation](https://surrealdb.com/docs)
- [GraphRAG Paper](https://arxiv.org/abs/2404.16130)
- [Vector Search in SurrealDB](https://surrealdb.com/docs/surrealql/functions/vector)
- [Archon Current Architecture](../docs/architecture.mdx)