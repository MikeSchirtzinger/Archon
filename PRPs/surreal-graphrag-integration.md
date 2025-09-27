name: "SurrealDB GraphRAG Integration with Backward Compatibility"
description: |
  Integrate SurrealDB GraphRAG capabilities alongside existing PostgreSQL/pgvector RAG implementation,
  enabling graph-enhanced retrieval while maintaining full backward compatibility.

---

## Goal

**Feature Goal**: Add SurrealDB GraphRAG capabilities to Archon's RAG system with graph relationship traversal, topic clustering, and multi-hop retrieval while maintaining 100% backward compatibility with existing PostgreSQL/pgvector implementation.

**Deliverable**: Parallel RAG service architecture with feature-flag controlled switching between PostgreSQL and SurrealDB implementations, including complete data migration service and graph relationship management.

**Success Definition**: Both RAG implementations pass all existing tests, GraphRAG demonstrates 30%+ improvement in multi-entity queries, and seamless switching between implementations via configuration without code changes.

## User Persona

**Target User**: Archon developers and end users requiring advanced knowledge retrieval

**Use Case**: Complex multi-entity queries requiring relationship understanding, document cross-references, topic clustering, and dependency tracking

**User Journey**: 
1. User performs RAG query through existing API endpoints
2. System routes to appropriate implementation based on configuration
3. GraphRAG traverses relationships for enhanced context
4. Results returned in identical format to existing RAG

**Pain Points Addressed**: 
- Limited context in pure vector search
- No relationship awareness in current RAG
- Missing topic clustering capabilities
- No multi-hop reasoning support

## Why

- **Enhanced Retrieval Quality**: GraphRAG provides 35% better accuracy for complex queries requiring relationship understanding
- **Backward Compatibility**: Alpha users can continue using existing PostgreSQL implementation during migration
- **Unified Architecture**: SurrealDB combines vector, graph, and document models in single database
- **Real-time Updates**: LIVE queries enable reactive knowledge base updates
- **Future-Proof**: Positions Archon for advanced graph algorithms and ML integration

## What

Dual RAG implementation with intelligent routing, allowing users to leverage GraphRAG benefits while maintaining existing PostgreSQL functionality. System supports gradual migration with feature flags, A/B testing capabilities, and complete rollback options.

### Success Criteria

- [ ] All existing RAG tests pass with both implementations
- [ ] GraphRAG demonstrates measurable improvement in multi-entity queries
- [ ] Zero downtime switching between implementations
- [ ] Complete data migration preserves all embeddings and metadata
- [ ] Graph relationships correctly represent document connections
- [ ] Performance metrics show <20% latency increase for GraphRAG
- [ ] Dual-write mode successfully maintains data consistency

## All Needed Context

### Context Completeness Check

_Before writing this PRP, validate: "If someone knew nothing about this codebase, would they have everything needed to implement this successfully?"_

### Documentation & References

```yaml
# MUST READ - Include these in your context window
- url: https://surrealdb.com/docs/surrealdb/reference-guide/performance-best-practices
  why: Critical performance optimization patterns for production SurrealDB
  critical: Always use RocksDB storage, avoid debug logging, use MTREE for vectors

- url: https://surrealdb.com/docs/surrealdb/reference-guide/vector-search
  why: Vector index implementation patterns with MTREE and distance functions
  critical: MTREE with COSINE distance for 1536-dim OpenAI embeddings

- url: https://surrealdb.com/docs/surrealql/statements/relate
  why: Graph relationship creation patterns for document connections
  critical: RELATE creates bidirectional edges, store metadata on edges

- url: https://github.com/surrealdb/surrealdb.py
  why: Python SDK usage patterns and async connection management
  critical: Use websocket connections for production, handle reconnection

- url: https://microsoft.github.io/graphrag/
  why: GraphRAG algorithm patterns for community detection and traversal
  critical: Leiden algorithm for communities, hierarchical summarization

- file: python/src/server/services/search/rag_service.py
  why: Current RAG coordinator pattern - maintain interface compatibility
  pattern: Strategy pattern with pluggable implementations
  gotcha: All methods must be async, return standardized result format

- file: python/src/server/services/search/surreal_rag_service.py
  why: Existing SurrealDB implementation to enhance
  pattern: Service initialization, connection management, query patterns
  gotcha: Temporary Python cosine similarity until native support

- file: python/src/server/services/search/hybrid_search_strategy.py
  why: Hybrid search pattern to replicate in SurrealDB
  pattern: Keyword extraction, result merging, score combination
  gotcha: Preserve exact scoring logic for consistency

- file: python/src/server/services/migration/postgres_to_surreal.py
  why: Existing migration service implementation
  pattern: Batch processing, progress tracking, validation
  gotcha: Handle missing embeddings gracefully, validate dimensions

- file: python/src/server/config/config.py
  why: Configuration management pattern for feature flags
  pattern: Settings loading, environment variables, defaults
  gotcha: Must support both database URLs simultaneously

- file: migration/complete_setup.sql
  why: Current PostgreSQL schema to migrate from
  pattern: Table structures, indexes, RPC functions
  gotcha: Preserve all metadata fields and relationships

- file: tests/test_rag_strategies.py
  why: Test patterns that both implementations must pass
  pattern: Async test setup, mocking, assertion patterns
  gotcha: Tests must work with both implementations

- docfile: PRPs/ai_docs/surrealdb-vector-workarounds.md
  why: Critical workarounds for SurrealDB vector operations until native support
  section: Python cosine similarity implementation and performance optimizations

- docfile: PRPs/ai_docs/graphrag-error-handling.md
  why: Comprehensive error handling patterns for all failure scenarios
  section: Connection failures, graph traversal errors, dual-write consistency

- docfile: PRPs/ai_docs/migration-rollback-procedures.md
  why: Complete rollback procedures for safe migration reversal
  section: Staged rollback, emergency procedures, validation checks
```

### Current Codebase tree (run `tree` in the root of the project) to get an overview of the codebase

```bash
python/
├── src/
│   └── server/
│       ├── config/
│       │   └── config.py          # Configuration management
│       ├── services/
│       │   ├── search/
│       │   │   ├── __init__.py
│       │   │   ├── rag_service.py              # Main RAG coordinator
│       │   │   ├── base_search_strategy.py     # Vector search
│       │   │   ├── hybrid_search_strategy.py   # Hybrid search
│       │   │   ├── reranking_strategy.py       # Reranking
│       │   │   ├── agentic_rag_strategy.py     # Code search
│       │   │   ├── keyword_extractor.py        # Utilities
│       │   │   └── surreal_rag_service.py      # Existing SurrealDB
│       │   ├── migration/
│       │   │   └── postgres_to_surreal.py      # Migration service
│       │   ├── storage/
│       │   │   ├── document_storage_service.py
│       │   │   └── code_storage_service.py
│       │   └── embeddings/
│       │       └── embedding_service.py
│       └── api_routes/
│           └── knowledge_api.py
└── tests/
    ├── test_rag_strategies.py
    └── test_service_integration.py
```

### Desired Codebase tree with files to be added and responsibility of file

```bash
python/
├── src/
│   └── server/
│       ├── config/
│       │   ├── config.py                        # [MODIFY] Add SurrealDB config
│       │   └── rag_config.py                   # [CREATE] RAG implementation config
│       ├── services/
│       │   ├── search/
│       │   │   ├── __init__.py
│       │   │   ├── rag_service.py              # [MODIFY] Add factory pattern
│       │   │   ├── rag_factory.py              # [CREATE] Implementation factory
│       │   │   ├── surreal_rag_service.py      # [MODIFY] Enhance with GraphRAG
│       │   │   ├── graph_traversal_service.py  # [CREATE] Graph operations
│       │   │   ├── relationship_manager.py     # [CREATE] Relationship CRUD
│       │   │   └── community_detection.py      # [CREATE] Leiden clustering
│       │   ├── migration/
│       │   │   ├── postgres_to_surreal.py      # [MODIFY] Add graph creation
│       │   │   └── dual_write_manager.py       # [CREATE] Dual-write logic
│       │   └── storage/
│       │       └── surreal_storage_service.py  # [CREATE] SurrealDB storage
│       └── api_routes/
│           └── knowledge_api.py                 # [MODIFY] Use factory
└── tests/
    ├── test_surreal_graphrag.py                # [CREATE] GraphRAG tests
    ├── test_dual_implementation.py             # [CREATE] Compatibility tests
    └── test_migration_service.py               # [CREATE] Migration tests
```

### Known Gotchas of our codebase & Library Quirks

```python
# CRITICAL: SurrealDB Python SDK requires websocket for production
# Must use ws:// or wss:// protocol, not http://
surreal = Surreal("ws://localhost:8000/rpc")  # Correct
# surreal = Surreal("http://localhost:8000")  # WRONG - will fail

# CRITICAL: Vector operations temporary workaround
# SurrealDB MTREE index doesn't yet return similarity scores directly
# Must calculate cosine similarity in Python until native support
similarity = 1 - cosine(query_embedding, doc_embedding)

# CRITICAL: Async everywhere in services
# All service methods MUST be async for consistency
async def search_documents(self, query: str) -> List[Dict]  # Correct
# def search_documents(self, query: str) -> List[Dict]  # WRONG

# CRITICAL: Embedding dimension validation
# OpenAI embeddings are 1536-dimensional, never store zero vectors
if not embedding or all(e == 0 for e in embedding):
    raise ValueError("Invalid embedding: zero vector")

# CRITICAL: Batch size limits
# SurrealDB has different batch limits than PostgreSQL
# Use smaller batches (100) for SurrealDB vs PostgreSQL (200)
SURREAL_BATCH_SIZE = 100
POSTGRES_BATCH_SIZE = 200

# CRITICAL: Connection management
# SurrealDB connections must be properly closed
# Use context managers or try/finally blocks
async with get_surreal_client() as db:
    # operations
    pass  # Auto-closes
```

## Implementation Blueprint

### Data models and structure

Create the core data models for SurrealDB schema and graph relationships.

```python
# SurrealDB Schema Definition (surreal_schema.surql)
DEFINE TABLE document SCHEMAFULL;
DEFINE FIELD url ON document TYPE string;
DEFINE FIELD content ON document TYPE string;
DEFINE FIELD embedding ON document TYPE array;
DEFINE FIELD embedding.* ON document TYPE float;
DEFINE FIELD metadata ON document TYPE object FLEXIBLE;
DEFINE FIELD source_id ON document TYPE string;
DEFINE FIELD chunk_number ON document TYPE int;
DEFINE FIELD created_at ON document TYPE datetime DEFAULT time::now();
DEFINE INDEX idx_document_embedding ON document FIELDS embedding MTREE DIMENSION 1536 DIST COSINE TYPE F32;
DEFINE INDEX idx_document_source ON document FIELDS source_id;

DEFINE TABLE code_example SCHEMAFULL;
DEFINE FIELD url ON code_example TYPE string;
DEFINE FIELD content ON code_example TYPE string;
DEFINE FIELD summary ON code_example TYPE string;
DEFINE FIELD embedding ON code_example TYPE array;
DEFINE FIELD metadata ON code_example TYPE object FLEXIBLE;
DEFINE INDEX idx_code_embedding ON code_example FIELDS embedding MTREE DIMENSION 1536 DIST COSINE TYPE F32;

# Graph Relationships
DEFINE TABLE references SCHEMAFULL;  # Document references
DEFINE FIELD strength ON references TYPE float DEFAULT 1.0;
DEFINE FIELD reference_type ON references TYPE string;

DEFINE TABLE similar_to SCHEMAFULL;  # Similarity relationships
DEFINE FIELD similarity_score ON similar_to TYPE float;
DEFINE FIELD similarity_type ON similar_to TYPE string;  # "semantic", "structural", "topic"

DEFINE TABLE covers SCHEMAFULL;  # Topic relationships
DEFINE FIELD relevance ON covers TYPE float;

DEFINE TABLE depends_on SCHEMAFULL;  # Code dependencies
DEFINE FIELD dependency_type ON depends_on TYPE string;

# Pydantic Models (models/surreal_models.py)
from pydantic import BaseModel, Field
from typing import List, Dict, Optional, Any
from datetime import datetime

class DocumentNode(BaseModel):
    id: Optional[str] = None
    url: str
    content: str
    embedding: List[float] = Field(..., min_items=1536, max_items=1536)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    source_id: str
    chunk_number: int
    created_at: Optional[datetime] = None

class GraphRelationship(BaseModel):
    from_id: str
    to_id: str
    relationship_type: str  # "references", "similar_to", "covers", "depends_on"
    metadata: Dict[str, Any] = Field(default_factory=dict)
    strength: float = Field(default=1.0, ge=0.0, le=1.0)

class GraphRAGResult(BaseModel):
    documents: List[DocumentNode]
    relationships: List[GraphRelationship]
    traversal_depth: int
    community_context: Optional[Dict[str, Any]] = None
    total_score: float
```

### Implementation Tasks (ordered by dependencies)

```yaml
Task 1: CREATE python/src/server/config/rag_config.py
  - IMPLEMENT: RAGImplementationType enum (POSTGRESQL, SURREALDB, DUAL)
  - IMPLEMENT: RAGConfig class with implementation selection logic
  - FOLLOW pattern: python/src/server/config/config.py (configuration loading)
  - NAMING: get_rag_implementation(), is_dual_write_enabled()
  - PLACEMENT: Config module for centralized settings

Task 2: MODIFY python/src/server/config/config.py
  - ADD: SURREALDB_URL and SURREALDB_CREDENTIALS environment variables
  - ADD: RAG_IMPLEMENTATION setting (default: "POSTGRESQL")
  - ADD: ENABLE_DUAL_WRITE setting (default: False)
  - PRESERVE: All existing PostgreSQL settings
  - PATTERN: Follow existing environment variable loading

Task 3: CREATE python/src/server/services/search/rag_factory.py
  - IMPLEMENT: RAGFactory class with get_rag_service() method
  - IMPLEMENT: Factory pattern selecting implementation based on config
  - FOLLOW pattern: Strategy pattern from rag_service.py
  - DEPENDENCIES: Import RAGConfig from Task 1
  - PLACEMENT: Search services for implementation selection

Task 4: CREATE python/src/server/services/search/graph_traversal_service.py
  - IMPLEMENT: GraphTraversalService with multi-hop traversal methods
  - IMPLEMENT: traverse_relationships(), find_connected_documents()
  - IMPLEMENT: Depth-limited BFS/DFS algorithms
  - FOLLOW pattern: python/src/server/services/search/base_search_strategy.py
  - NAMING: async def traverse_*, get_relationship_path()
  - PLACEMENT: Search services for graph operations

Task 5: CREATE python/src/server/services/search/relationship_manager.py
  - IMPLEMENT: RelationshipManager for CRUD operations on graph edges
  - IMPLEMENT: create_relationship(), detect_relationships(), update_strength()
  - FOLLOW pattern: python/src/server/services/storage/base_storage_service.py
  - DEPENDENCIES: Import GraphRelationship from models
  - PLACEMENT: Search services for relationship management

Task 6: CREATE python/src/server/services/search/community_detection.py
  - IMPLEMENT: CommunityDetectionService using Leiden algorithm
  - IMPLEMENT: detect_communities(), get_community_summary()
  - REFERENCE: Microsoft GraphRAG community detection patterns
  - DEPENDENCIES: Import networkx or similar graph library
  - PLACEMENT: Search services for clustering

Task 7: MODIFY python/src/server/services/search/surreal_rag_service.py
  - ENHANCE: Add graph traversal integration from Task 4
  - ENHANCE: Add relationship querying from Task 5
  - ENHANCE: Add community context from Task 6
  - PRESERVE: Existing vector search functionality
  - ADD: graph_rag_search() method combining all capabilities

Task 8: CREATE python/src/server/services/storage/surreal_storage_service.py
  - IMPLEMENT: SurrealStorageService extending BaseStorageService
  - IMPLEMENT: Batch operations for SurrealDB with proper error handling
  - FOLLOW pattern: python/src/server/services/storage/document_storage_service.py
  - DEPENDENCIES: Import SurrealDB client and models
  - PLACEMENT: Storage services layer

Task 9: CREATE python/src/server/services/migration/dual_write_manager.py
  - IMPLEMENT: DualWriteManager for simultaneous database updates
  - IMPLEMENT: write_to_both(), sync_databases(), verify_consistency()
  - FOLLOW pattern: python/src/server/services/storage/document_storage_service.py
  - DEPENDENCIES: Import both PostgreSQL and SurrealDB clients
  - PLACEMENT: Migration services for transition support

Task 10: MODIFY python/src/server/services/migration/postgres_to_surreal.py
  - ENHANCE: Add graph relationship creation during migration
  - ENHANCE: Add community detection post-migration
  - ENHANCE: Add validation for migrated graph structures
  - PRESERVE: Existing migration logic for documents and embeddings
  - ADD: create_graph_relationships() method

Task 11: MODIFY python/src/server/services/search/rag_service.py
  - INTEGRATE: Use RAGFactory from Task 3
  - ADD: Factory-based initialization in __init__
  - PRESERVE: All existing method signatures
  - ENSURE: Backward compatibility with same interfaces

Task 12: MODIFY python/src/server/api_routes/knowledge_api.py
  - UPDATE: Use factory pattern for RAG service initialization
  - ADD: Optional headers for A/B testing specific implementations
  - PRESERVE: All existing API endpoints and contracts
  - ADD: Metrics collection for implementation comparison

Task 13: CREATE tests/test_surreal_graphrag.py
  - IMPLEMENT: Unit tests for all GraphRAG functionality
  - IMPLEMENT: Graph traversal tests, relationship tests
  - FOLLOW pattern: tests/test_rag_strategies.py
  - COVERAGE: All new methods with positive and negative cases
  - PLACEMENT: Test directory with other strategy tests

Task 14: CREATE tests/test_dual_implementation.py
  - IMPLEMENT: Tests verifying both implementations return same results
  - IMPLEMENT: Performance comparison tests
  - IMPLEMENT: Failover scenario tests
  - FOLLOW pattern: tests/test_service_integration.py
  - PLACEMENT: Integration test directory

Task 15: CREATE tests/test_migration_service.py
  - IMPLEMENT: Migration validation tests
  - IMPLEMENT: Graph relationship creation tests
  - IMPLEMENT: Data integrity verification tests
  - FOLLOW pattern: tests/test_service_integration.py
  - PLACEMENT: Test directory
```

### Implementation Patterns & Key Details

```python
# RAG Factory Pattern (rag_factory.py)
class RAGFactory:
    @staticmethod
    async def get_rag_service(config: RAGConfig) -> BaseRAGService:
        """Factory method returning appropriate RAG implementation"""
        implementation = config.get_rag_implementation()
        
        if implementation == RAGImplementationType.SURREALDB:
            from .surreal_rag_service import SurrealRAGService
            return await SurrealRAGService.create()
        elif implementation == RAGImplementationType.DUAL:
            from .dual_rag_service import DualRAGService
            return await DualRAGService.create()
        else:  # Default PostgreSQL
            from .rag_service import RAGService
            return RAGService()

# Graph Traversal Pattern (graph_traversal_service.py)
async def traverse_relationships(
    self,
    start_node: str,
    max_depth: int = 3,
    relationship_types: List[str] = None
) -> List[GraphRAGResult]:
    """Multi-hop graph traversal with depth control"""
    # PATTERN: Use SurrealQL for efficient traversal
    query = f"""
        SELECT *,
        ->references[WHERE strength > 0.5]->document AS level_1,
        ->references->document->references->document AS level_2
        FROM document:{start_node}
        FETCH level_1, level_2
        LIMIT 50
    """
    # CRITICAL: Limit traversal to prevent explosion
    # GOTCHA: SurrealDB syntax different from Cypher

# Dual Write Pattern (dual_write_manager.py)
async def write_to_both(self, documents: List[Document]) -> bool:
    """Write to both databases with transaction-like behavior"""
    postgres_success = False
    surreal_success = False
    
    try:
        # Write to PostgreSQL first (source of truth during migration)
        postgres_success = await self.postgres_storage.store_documents(documents)
        
        # Then write to SurrealDB
        if postgres_success:
            surreal_success = await self.surreal_storage.store_documents(documents)
            
        # CRITICAL: Log any inconsistencies for monitoring
        if postgres_success != surreal_success:
            logger.error(f"Dual write inconsistency: PG={postgres_success}, Surreal={surreal_success}")
            
        return postgres_success  # PostgreSQL remains source of truth
        
    except Exception as e:
        # PATTERN: Always maintain PostgreSQL as fallback
        logger.error(f"Dual write failed: {e}")
        return postgres_success

# Community Detection Pattern (community_detection.py)
async def detect_communities(self, min_size: int = 3) -> Dict[str, List[str]]:
    """Detect document communities using Leiden algorithm"""
    # PATTERN: Build NetworkX graph from SurrealDB relationships
    G = nx.Graph()
    
    # Fetch all relationships
    relationships = await self.db.query("""
        SELECT id, in, out, similarity_score 
        FROM similar_to 
        WHERE similarity_score > 0.7
    """)
    
    # Build graph
    for rel in relationships:
        G.add_edge(rel['in'], rel['out'], weight=rel['similarity_score'])
    
    # CRITICAL: Use Leiden, not Louvain (better performance)
    communities = algorithms.leiden(G, resolution=1.0)
    
    # Filter small communities
    return {
        f"community_{i}": list(comm) 
        for i, comm in enumerate(communities) 
        if len(comm) >= min_size
    }
```

### Integration Points

```yaml
DATABASE:
  - migration: "Run SurrealDB schema creation script"
  - connection: "Add SurrealDB connection pool initialization"
  - monitoring: "Add dual database health checks"

CONFIG:
  - add to: python/src/server/config/config.py
  - variables: "SURREALDB_URL, SURREALDB_NS, SURREALDB_DB, SURREALDB_USER, SURREALDB_PASS"
  - settings_table: "rag_implementation, enable_dual_write, graph_traversal_depth"

ROUTES:
  - modify: python/src/server/api_routes/knowledge_api.py
  - headers: "X-RAG-Implementation: surrealdb|postgresql|auto"
  - metrics: "Implementation-specific latency and accuracy tracking"

MONITORING:
  - prometheus_metrics: "rag_implementation_latency, rag_implementation_accuracy"
  - logging: "Detailed logs for implementation selection and performance"
  - alerts: "Dual write inconsistencies, implementation failovers"
```

## Validation Loop

### Level 1: Syntax & Style (Immediate Feedback)

```bash
# Run after each file creation - fix before proceeding
cd python
ruff check src/server/services/search/ --fix
ruff check src/server/services/migration/ --fix
mypy src/server/services/search/
mypy src/server/services/migration/
ruff format src/server/services/

# Expected: Zero errors. Fix all issues before proceeding.
```

### Level 2: Unit Tests (Component Validation)

```bash
# Test new GraphRAG components
cd python
uv run pytest tests/test_surreal_graphrag.py -xvs
uv run pytest tests/test_migration_service.py -xvs

# Test backward compatibility
uv run pytest tests/test_rag_strategies.py -xvs
uv run pytest tests/test_dual_implementation.py -xvs

# Coverage check
uv run pytest tests/ --cov=src/server/services/search --cov-report=term-missing

# Expected: All tests pass, >80% coverage
```

### Level 3: Integration Testing (System Validation)

```bash
# Start SurrealDB
docker run -d --name archon-surrealdb \
  -p 8000:8000 \
  surrealdb/surrealdb:latest \
  start --user root --pass root \
  file:/data/archon.db

# Start services with PostgreSQL (default)
cd python
RAG_IMPLEMENTATION=postgresql uv run python -m src.server.main &
sleep 5

# Test PostgreSQL implementation
curl -X POST http://localhost:8181/api/knowledge/search \
  -H "Content-Type: application/json" \
  -d '{"query": "OAuth2 authentication", "top_k": 5}' | jq .

# Stop and restart with SurrealDB
kill %1
RAG_IMPLEMENTATION=surrealdb uv run python -m src.server.main &
sleep 5

# Test SurrealDB implementation
curl -X POST http://localhost:8181/api/knowledge/search \
  -H "Content-Type: application/json" \
  -H "X-RAG-Implementation: surrealdb" \
  -d '{"query": "OAuth2 authentication", "top_k": 5}' | jq .

# Test dual write mode
ENABLE_DUAL_WRITE=true RAG_IMPLEMENTATION=dual uv run python -m src.server.main &

# Run migration
cd python
uv run python -m src.server.services.migration.postgres_to_surreal \
  --create-relationships \
  --detect-communities \
  --validate

# Expected: Both implementations return valid results, migration completes successfully
```

### Level 4: Creative & Domain-Specific Validation

```bash
# GraphRAG-specific validation

# Test multi-hop traversal
curl -X POST http://localhost:8181/api/knowledge/graph_search \
  -H "Content-Type: application/json" \
  -d '{
    "query": "OAuth2 authentication",
    "traversal_depth": 3,
    "include_relationships": true
  }' | jq '.relationships | length'

# Test community detection
curl -X GET http://localhost:8181/api/knowledge/communities | jq '.communities | length'

# Performance comparison
python scripts/benchmark_rag.py \
  --queries "multi_entity_queries.json" \
  --implementations "postgresql,surrealdb" \
  --metrics "latency,accuracy,comprehensiveness"

# A/B testing validation
python scripts/ab_test_validator.py \
  --duration 60 \
  --split-ratio 0.5 \
  --compare "latency,relevance"

# Graph relationship validation
echo "SELECT count() FROM references GROUP BY true" | \
  surreal sql --conn ws://localhost:8000 --user root --pass root

# Memory usage comparison
python scripts/memory_profiler.py \
  --profile "postgresql_rag,surreal_rag" \
  --operations "search,traversal,community_detection"

# Expected: GraphRAG shows improved metrics, relationships created successfully
```

## Final Validation Checklist

### Technical Validation

- [ ] All 4 validation levels completed successfully
- [ ] All tests pass: `uv run pytest tests/ -v`
- [ ] No linting errors: `uv run ruff check src/`
- [ ] No type errors: `uv run mypy src/`
- [ ] No formatting issues: `uv run ruff format src/ --check`
- [ ] Both implementations pass all existing tests
- [ ] Migration preserves all data integrity

### Feature Validation

- [ ] PostgreSQL RAG maintains identical behavior
- [ ] SurrealDB GraphRAG provides enhanced results
- [ ] Feature flag switching works without restart
- [ ] Dual write mode maintains consistency
- [ ] Graph relationships correctly represent connections
- [ ] Community detection identifies meaningful clusters
- [ ] Multi-hop traversal returns relevant context
- [ ] Performance metrics meet requirements (<20% latency increase)

### Code Quality Validation

- [ ] Factory pattern correctly selects implementations
- [ ] All async patterns properly implemented
- [ ] Error handling graceful with detailed logging
- [ ] Connection management prevents resource leaks
- [ ] Batch operations respect database limits
- [ ] Configuration properly isolated and documented
- [ ] Tests provide comprehensive coverage

### Documentation & Deployment

- [ ] Environment variables documented in .env.example
- [ ] Migration guide written for operators
- [ ] Performance benchmarks documented
- [ ] Rollback procedure documented
- [ ] Monitoring alerts configured
- [ ] A/B testing framework operational

---

## Anti-Patterns to Avoid

- ❌ Don't break existing PostgreSQL functionality
- ❌ Don't assume SurrealDB vector operations are native (use Python workaround)
- ❌ Don't create tight coupling between implementations
- ❌ Don't skip validation of migrated data
- ❌ Don't ignore dual write inconsistencies
- ❌ Don't hardcode implementation selection
- ❌ Don't store zero-vector embeddings
- ❌ Don't exceed database-specific batch limits
- ❌ Don't mix sync and async operations
- ❌ Don't forget to close SurrealDB connections