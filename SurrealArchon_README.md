# SurrealDB Integration for Archon - Complete Migration Guide

This document provides comprehensive instructions for migrating Archon from PostgreSQL/Supabase to SurrealDB with enhanced unified Vector-Graph RAG capabilities.

## 🚀 Quick Start

### Prerequisites

- Python 3.12+
- Docker (for local development)
- SurrealDB Cloud account (for cloud deployment)
- Existing Archon installation with PostgreSQL/Supabase

### Environment Configuration

1. **Set up your `.env` file** with SurrealDB credentials:

```bash
# SurrealDB Cloud Configuration (Recommended for Production)
SURREALDB_URL="wss://your-instance.surreal.cloud/rpc"
SURREALDB_NAMESPACE="Archon"
SURREALDB_DATABASE="kb"
SURREALDB_USER="your-username"
SURREALDB_PASSWORD="your-password"

# RAG Implementation Mode
RAG_IMPLEMENTATION="surrealdb"  # Options: postgresql, surrealdb, dual
ENABLE_DUAL_WRITE="false"       # Set to true during migration

# Keep existing Supabase config for migration
SUPABASE_URL=your-supabase-url
SUPABASE_SERVICE_KEY=your-supabase-key
```

2. **For local SurrealDB development**, use these settings:

```bash
SURREALDB_URL="ws://localhost:8000/rpc"
SURREALDB_NAMESPACE="archon"
SURREALDB_DATABASE="knowledge"
SURREALDB_USER="root"
SURREALDB_PASSWORD="root"
```

## 🏗️ Architecture Overview

### Unified Vector-Graph RAG Implementation

Archon's SurrealDB integration provides a revolutionary unified approach that combines vector similarity and graph relationships in single, optimized queries:

- **Unified Search**: Single queries that combine vector similarity + graph traversal
- **Enhanced Entity Relationships**: 25+ relationship types tracked automatically
- **Community Detection**: Hierarchical clustering with Leiden algorithm
- **Multi-hop Reasoning**: Traverse knowledge graphs up to N levels deep
- **Path-aware Retrieval**: Find connections between concepts
- **Zero-copy Migration**: Seamless transition from PostgreSQL

### Complete Data Model

```surreal
-- Core Knowledge Base Tables (PostgreSQL Compatible)
DEFINE TABLE archon_sources SCHEMAFULL;       -- Source metadata
DEFINE TABLE archon_crawled_pages SCHEMAFULL; -- Document chunks with embeddings
DEFINE TABLE archon_code_examples SCHEMAFULL; -- Code snippets with embeddings

-- Project Management Tables
DEFINE TABLE archon_projects SCHEMAFULL;      -- Projects with JSONB fields
DEFINE TABLE archon_tasks SCHEMAFULL;         -- Tasks with relationships
DEFINE TABLE archon_document_versions SCHEMAFULL; -- Version control

-- GraphRAG Enhancement Tables
DEFINE TABLE entity SCHEMAFULL;               -- Extracted entities
DEFINE TABLE relates_to SCHEMAFULL;           -- All relationship types
DEFINE TABLE community SCHEMAFULL;            -- Knowledge communities

-- Enhanced Relationship Types
-- Content: references, similar_to, derived_from, version_of, mentions
-- Code: implements, tests, depends_on, imports, calls
-- Project: used_in_project, required_by_task, linked_to_feature
-- Authorship: authored_by, reviewed_by, approved_by
```

## 📦 Installation

### 1. Install Python Dependencies

```bash
cd python
uv sync  # or pip install -r requirements.txt
```

### 2. Start SurrealDB Locally (Optional)

```bash
# Using Docker
docker run --rm -p 8000:8000 \
  -e SURREAL_USER=root \
  -e SURREAL_PASS=root \
  surrealdb/surrealdb:latest \
  start --auth --user root --pass root

# Or using SurrealDB CLI
surreal start --auth --user root --pass root
```

### 3. Connect to SurrealDB Cloud

```bash
# Test connection using CLI
surreal sql --endpoint "wss://your-instance.surreal.cloud/rpc" \
  --namespace "Archon" \
  --database "kb" \
  --username "your-user" \
  --password "your-pass"
```

## 🔄 Complete Database Migration

### Step 1: Initialize SurrealDB Schema

```bash
# Run the complete schema setup
surreal import --endpoint $SURREALDB_URL \
  --namespace $SURREALDB_NAMESPACE \
  --database $SURREALDB_DATABASE \
  --username $SURREALDB_USER \
  --password $SURREALDB_PASSWORD \
  surreal_complete_schema.surql
```

### Step 2: Enable Dual-Write Mode

During migration, enable dual-write to maintain data consistency:

```bash
# In your .env file
RAG_IMPLEMENTATION="dual"
ENABLE_DUAL_WRITE="true"
```

### Step 3: Run Full Migration Script

```python
from src.server.services.migration.postgres_to_surreal import PostgresToSurrealMigration

async def run_full_migration():
    # Initialize migration service
    migration = PostgresToSurrealMigration(
        enable_graphrag=True,
        enable_dual_write=True,
        batch_size=100
    )
    
    # Connect to both databases
    await migration.connect_surreal()
    
    # Setup complete schema
    await migration.setup_complete_schema()
    
    # Migrate all data with progress tracking
    stats = await migration.run_full_migration(
        progress_callback=lambda p: print(f"Progress: {p}%")
    )
    
    # Create all relationships and communities
    await migration.create_graph_relationships()
    await migration.detect_communities()
    
    # Validate migration
    validation = await migration.validate_migration()
    
    print(f"Migration Statistics:")
    print(f"  Sources: {stats['sources']['migrated']}/{stats['sources']['total']}")
    print(f"  Documents: {stats['documents']['migrated']}/{stats['documents']['total']}")
    print(f"  Code Examples: {stats['code_examples']['migrated']}/{stats['code_examples']['total']}")
    print(f"  Projects: {stats['projects']['migrated']}/{stats['projects']['total']}")
    print(f"  Tasks: {stats['tasks']['migrated']}/{stats['tasks']['total']}")
    print(f"  Relationships Created: {stats['relationships']['total']}")
    print(f"  Communities Detected: {stats['communities']['detected']}")
    print(f"  Validation: {'✅ PASSED' if validation['success'] else '❌ FAILED'}")
    
    return validation['success']

# Run migration
success = await run_full_migration()
```

### Step 4: Switch to SurrealDB-Only Mode

After successful migration and validation:

```bash
# Update .env file
RAG_IMPLEMENTATION="surrealdb"
ENABLE_DUAL_WRITE="false"

# Restart services
docker-compose restart
```

## 🔧 Unified Vector-Graph Usage

### Using the Unified Services

```python
from src.server.services.storage.surreal_unified_service import get_unified_service
from src.server.services.search.unified_rag_service import get_unified_rag_service

# Initialize unified services
unified_storage = get_unified_service()
unified_rag = get_unified_rag_service()

# Ensure connection
await unified_storage.ensure_connected()
await unified_rag.ensure_connected()
```

### Performing Unified Searches

```python
# Single query combining vector + graph
results = await unified_storage.unified_search(
    query_embedding=embedding,
    query_text="OAuth2 authentication",
    limit=10,
    max_graph_depth=2,
    relationship_types=[
        EntityRelationType.IMPLEMENTS,
        EntityRelationType.REFERENCES,
        EntityRelationType.TESTS
    ],
    vector_weight=0.6,
    graph_weight=0.4,
    include_communities=True
)

# Process unified results
for result in results:
    print(f"ID: {result.id}")
    print(f"Content: {result.content}")
    print(f"Vector Score: {result.vector_score:.3f}")
    print(f"Graph Score: {result.graph_score:.3f}")
    print(f"Combined Score: {result.combined_score:.3f}")
    print(f"Relationships: {len(result.relationships)}")
    print(f"Community: {result.community_id}")
```

### Advanced RAG Strategies

```python
from src.server.services.search.unified_rag_service import RetrievalStrategy

# Community-aware search
results = await unified_rag.perform_rag_query(
    query="machine learning algorithms",
    strategy=RetrievalStrategy.COMMUNITY_AWARE,
    match_count=5
)

# Hierarchical retrieval (3 levels of detail)
hierarchical = await unified_rag.hierarchical_rag(
    query="explain neural networks",
    levels=3,
    docs_per_level=3
)

# Multi-hop reasoning
reasoning_chain = await unified_rag.multi_hop_reasoning(
    query="How does OAuth relate to JWT?",
    max_hops=3,
    docs_per_hop=2
)

# Path-aware search
path_results = await unified_rag.perform_rag_query(
    query="connection between authentication and authorization",
    strategy=RetrievalStrategy.PATH_AWARE,
    max_graph_depth=4
)
```

### Storing with Automatic Relationships

```python
# Store new content with relationship detection
doc_id, relationships = await unified_storage.store_with_relationships(
    content="New OAuth2 implementation guide...",
    embedding=await create_embedding(content),
    metadata={"type": "guide", "topic": "authentication"},
    auto_detect_relationships=True,
    relationship_candidates=10
)

print(f"Stored document: {doc_id}")
print(f"Created {len(relationships)} relationships:")
for target_id, rel_type, strength in relationships:
    print(f"  -> {target_id}: {rel_type.value} (strength: {strength:.2f})")
```

## 🔍 Advanced Features

### 1. Graph Traversal Strategies

```python
# Different traversal strategies for various use cases
from server.services.search.graph_traversal_service import TraversalStrategy

# Breadth-first for broad context
results = await rag_service.graph_traversal.traverse(
    start_entities=["OAuth2"],
    strategy=TraversalStrategy.BREADTH_FIRST,
    max_depth=3
)

# Depth-first for detailed exploration
results = await rag_service.graph_traversal.traverse(
    start_entities=["Authentication"],
    strategy=TraversalStrategy.DEPTH_FIRST,
    max_depth=5
)

# Bidirectional for finding connections
path = await rag_service.graph_traversal.find_path(
    start="OAuth2",
    end="JWT",
    strategy=TraversalStrategy.BIDIRECTIONAL
)
```

### 2. Community Detection

```python
# Detect and use communities for better context
communities = await rag_service.community_detection.detect_communities(
    algorithm="louvain",  # or "leiden"
    resolution=1.0
)

# Get community summaries for context
summaries = await rag_service.community_detection.get_community_summaries(
    level=0  # Hierarchical level (0=finest, higher=coarser)
)
```

### 3. Relationship Management

```python
# Create semantic relationships
await rag_service.relationship_manager.create_semantic_relationships(
    documents=["doc1", "doc2"],
    similarity_threshold=0.8
)

# Create structural relationships
await rag_service.relationship_manager.create_structural_relationships(
    source_id="source_123"
)

# Query relationships
relationships = await rag_service.relationship_manager.get_relationships(
    entity="OAuth2",
    relationship_type="related_to"
)
```

### 4. Hybrid Search

```python
# Combine vector, graph, and keyword search
results = await rag_service.hybrid_search(
    query="authentication security best practices",
    weights={
        "vector": 0.4,
        "graph": 0.3,
        "keyword": 0.3
    },
    enable_reranking=True
)
```

## 🔌 API Endpoints

When running the Archon server, these endpoints are available:

### Knowledge Base Operations

```bash
# Perform GraphRAG search
POST http://localhost:8181/api/knowledge/graphrag-search
{
  "query": "your search query",
  "search_type": "hybrid",
  "limit": 10,
  "enable_community": true
}

# Store documents with GraphRAG
POST http://localhost:8181/api/knowledge/store-with-graphrag
{
  "source_id": "doc_123",
  "documents": [...],
  "enable_entities": true,
  "enable_relationships": true
}

# Get graph statistics
GET http://localhost:8181/api/knowledge/graph-stats
```

## 🧪 Testing

### Run Complete Test Suite

```bash
# Test unified storage operations
python -m pytest tests/test_unified_storage.py -v

# Test vector-graph query integration  
python -m pytest tests/test_vector_graph_query.py -v

# Test unified RAG service
python -m pytest tests/test_unified_rag.py -v

# Test SurrealDB GraphRAG implementation
python -m pytest tests/test_surreal_graphrag.py -v

# Run all SurrealDB tests
python -m pytest tests/ -k "surreal" -v
```

### Manual Testing

```python
# Quick connection test
import asyncio
from surrealdb import AsyncSurreal
from src.server.config.surreal_config import get_surreal_config, get_surreal_auth

async def test_connection():
    config = get_surreal_config()
    db = AsyncSurreal(config["url"])
    await db.connect()
    await db.signin(get_surreal_auth())
    await db.use(config["namespace"], config["database"])
    
    result = await db.query("INFO FOR DB;")
    print(f"Connected! Database info: {result}")
    await db.close()

asyncio.run(test_connection())
```

## 📊 Migration Validation

### Pre-Migration Checklist

```python
async def pre_migration_check():
    """Verify system is ready for migration"""
    checks = {
        "postgresql_backup": False,
        "surrealdb_connection": False,
        "schema_ready": False,
        "dual_write_enabled": False
    }
    
    # Check PostgreSQL backup
    checks["postgresql_backup"] = await verify_backup_exists()
    
    # Test SurrealDB connection
    checks["surrealdb_connection"] = await test_surreal_connection()
    
    # Verify schema
    checks["schema_ready"] = await verify_schema_setup()
    
    # Check dual-write configuration
    checks["dual_write_enabled"] = os.getenv("ENABLE_DUAL_WRITE") == "true"
    
    return all(checks.values()), checks
```

### Post-Migration Validation

```python
async def validate_complete_migration():
    """Comprehensive validation after migration"""
    from src.server.services.migration.postgres_to_surreal import PostgresToSurrealMigration
    
    migration = PostgresToSurrealMigration()
    
    # Count comparisons
    pg_counts = await migration.get_postgresql_counts()
    surreal_counts = await migration.get_surrealdb_counts()
    
    validation_results = {
        "sources": pg_counts["sources"] == surreal_counts["sources"],
        "documents": pg_counts["documents"] == surreal_counts["documents"],
        "code_examples": pg_counts["code_examples"] == surreal_counts["code_examples"],
        "projects": pg_counts["projects"] == surreal_counts["projects"],
        "tasks": pg_counts["tasks"] == surreal_counts["tasks"],
        "embeddings_preserved": await migration.validate_embeddings(),
        "relationships_created": surreal_counts["relationships"] > 0,
        "communities_detected": surreal_counts["communities"] > 0
    }
    
    # Test unified search
    test_query = "test query"
    pg_results = await migration.search_postgresql(test_query)
    surreal_results = await migration.search_surrealdb(test_query)
    validation_results["search_parity"] = len(surreal_results) >= len(pg_results)
    
    print("Migration Validation Results:")
    for check, passed in validation_results.items():
        status = "✅" if passed else "❌"
        print(f"  {status} {check}: {passed}")
    
    return all(validation_results.values())
```

### Rollback Procedure

```python
async def rollback_migration():
    """Rollback to PostgreSQL if issues detected"""
    # 1. Stop dual-write
    os.environ["ENABLE_DUAL_WRITE"] = "false"
    
    # 2. Switch back to PostgreSQL
    os.environ["RAG_IMPLEMENTATION"] = "postgresql"
    
    # 3. Restart services
    await restart_services()
    
    # 4. Investigate issues
    print("Rollback complete. Investigate issues before retry.")
```

## 🔄 Complete Migration Workflow

### Phase 1: Preparation (Day 1)
```bash
# 1. Backup PostgreSQL
pg_dump $DATABASE_URL > backup_$(date +%Y%m%d).sql

# 2. Setup SurrealDB schema
surreal import --endpoint $SURREALDB_URL surreal_complete_schema.surql

# 3. Enable dual-write mode
export RAG_IMPLEMENTATION="dual"
export ENABLE_DUAL_WRITE="true"
```

### Phase 2: Migration (Day 2)
```python
# Run full migration with monitoring
await run_full_migration()
```

### Phase 3: Validation (Day 3)
```python
# Validate data integrity
success = await validate_complete_migration()

# Run performance comparison
await compare_query_performance()
```

### Phase 4: Cutover (Day 4)
```bash
# Switch to SurrealDB only
export RAG_IMPLEMENTATION="surrealdb"
export ENABLE_DUAL_WRITE="false"

# Restart all services
docker-compose restart
```

### Phase 5: Monitor (Days 5-7)
```python
# Monitor performance and errors
await monitor_system_health()
```

## 🐛 Troubleshooting

### Common Issues

1. **Authentication Errors**
   - Cloud instances require namespace/database scoped auth
   - Check credentials in `.env` match your SurrealDB instance
   - Ensure user has proper permissions

2. **Connection Timeouts**
   - Check firewall/network settings
   - Verify SurrealDB instance is running
   - For cloud, ensure instance is not paused

3. **Schema Errors**
   - Run schema setup: `await storage_service.setup_schema()`
   - Check for conflicting table definitions
   - Verify field types match expected formats

### Debug Mode

```python
# Enable detailed logging
import logging
logging.basicConfig(level=logging.DEBUG)

# Or set in .env
LOG_LEVEL=DEBUG
```

### Health Checks

```python
# Check SurrealDB health
async def health_check():
    try:
        rag_service = SurrealRAGService()
        await rag_service.connect()
        result = await rag_service.client.query("INFO FOR DB;")
        print("✅ SurrealDB is healthy")
        return True
    except Exception as e:
        print(f"❌ SurrealDB error: {e}")
        return False
```

## 📊 Performance Optimization

### Indexing Strategy

```surreal
-- Essential indexes for unified Vector-Graph queries
DEFINE INDEX idx_embedding ON TABLE archon_crawled_pages COLUMNS embedding;
DEFINE INDEX idx_source ON TABLE archon_crawled_pages COLUMNS source_id;
DEFINE INDEX idx_metadata ON TABLE archon_crawled_pages COLUMNS metadata;
DEFINE INDEX idx_community ON TABLE archon_crawled_pages COLUMNS community_id;

-- Relationship indexes for fast traversal
DEFINE INDEX idx_relates_in ON TABLE relates_to COLUMNS in;
DEFINE INDEX idx_relates_out ON TABLE relates_to COLUMNS out;
DEFINE INDEX idx_relates_type ON TABLE relates_to COLUMNS type;
DEFINE INDEX idx_relates_strength ON TABLE relates_to COLUMNS strength;

-- Entity and community indexes
DEFINE INDEX idx_entity_type ON TABLE entity COLUMNS type;
DEFINE INDEX idx_entity_name ON TABLE entity COLUMNS name;
DEFINE INDEX idx_community_level ON TABLE community COLUMNS level;
```

### Query Performance Comparison

```python
async def compare_performance():
    """Compare PostgreSQL vs SurrealDB unified performance"""
    import time
    
    # Test query
    query = "complex machine learning algorithm implementation"
    
    # PostgreSQL (separate vector + graph queries)
    start = time.time()
    pg_vector_results = await pg_service.vector_search(query)
    pg_graph_results = await pg_service.graph_search(query)
    pg_combined = combine_results(pg_vector_results, pg_graph_results)
    pg_time = time.time() - start
    
    # SurrealDB (unified single query)
    start = time.time()
    surreal_results = await unified_service.unified_search(
        query_embedding=await create_embedding(query),
        query_text=query,
        limit=10,
        max_graph_depth=2
    )
    surreal_time = time.time() - start
    
    print(f"PostgreSQL (2 queries): {pg_time:.3f}s")
    print(f"SurrealDB (1 query): {surreal_time:.3f}s")
    print(f"Improvement: {(pg_time/surreal_time - 1)*100:.1f}% faster")
```

### Batch Operations

```python
# Optimized batch operations with relationship creation
async def batch_migrate_with_relationships(documents, batch_size=100):
    """Batch migrate with automatic relationship detection"""
    from src.server.services.storage.surreal_unified_service import get_unified_service
    
    unified = get_unified_service()
    total = len(documents)
    migrated = 0
    relationships_created = 0
    
    for i in range(0, total, batch_size):
        batch = documents[i:i+batch_size]
        
        # Process batch with relationship detection
        for doc in batch:
            doc_id, rels = await unified.store_with_relationships(
                content=doc["content"],
                embedding=doc["embedding"],
                metadata=doc["metadata"],
                auto_detect_relationships=True,
                relationship_candidates=10
            )
            migrated += 1
            relationships_created += len(rels)
        
        print(f"Progress: {migrated}/{total} documents, {relationships_created} relationships")
    
    return migrated, relationships_created
```

### Memory-Efficient Streaming

```python
async def stream_migrate_large_dataset():
    """Stream migration for large datasets"""
    async for chunk in stream_postgresql_data(chunk_size=1000):
        # Process chunk
        await process_chunk(chunk)
        
        # Free memory
        del chunk
        
        # Brief pause to prevent overload
        await asyncio.sleep(0.1)
```

## 🔗 Resources

- [SurrealDB Documentation](https://surrealdb.com/docs)
- [GraphRAG Paper](https://arxiv.org/abs/2404.16130)
- [Archon Documentation](./README.md)
- [Migration Guide](./docs/migration-guide.md)

## 📝 License

See [LICENSE](./LICENSE) file for details.

## 🤝 Contributing

Contributions are welcome! Please read our [Contributing Guidelines](./CONTRIBUTING.md) first.

## 💬 Support

- GitHub Issues: [Report bugs or request features](https://github.com/your-repo/issues)
- Discord: [Join our community](https://discord.gg/your-invite)
- Email: support@your-domain.com