# Archon with SurrealDB: Graph-Enhanced Knowledge Management

This branch implements a complete SurrealDB-based version of Archon, featuring GraphRAG (Graph-enhanced Retrieval Augmented Generation) capabilities that combine vector search with graph traversal for enhanced knowledge discovery.

## 🚀 Key Features

### GraphRAG Implementation
- **Vector + Graph Search**: Unified queries combining semantic similarity with graph relationship traversal
- **Community Detection**: Automatic clustering of related knowledge using Leiden algorithm
- **Multi-hop Reasoning**: Traverse knowledge relationships up to N levels deep
- **Relationship Types**: `similar_to`, `references`, `depends_on`, `part_of`, `implements`

### Database Architecture
- **Pure SurrealDB**: No PostgreSQL or Supabase dependencies
- **Hybrid Mode**: Optional dual-database support for migration scenarios
- **Vector Storage**: Native vector embeddings with similarity search
- **Graph Storage**: Relationships and community structures

### Enhanced Search Capabilities
- **Semantic Search**: Traditional vector similarity matching
- **Graph Traversal**: Relationship-based knowledge discovery
- **Unified Queries**: Single API endpoint for combined vector+graph search
- **Community Context**: Leverage detected knowledge clusters for better results

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    Archon-SurrealDB Stack               │
├─────────────────────────────────────────────────────────┤
│  Frontend (9737)  │  API Server (9181) │  MCP (9051)   │
├─────────────────────────────────────────────────────────┤
│                   Agents Service (9052)                 │
├─────────────────────────────────────────────────────────┤
│                    SurrealDB (9000)                     │
│         Unified Vector + Graph + Document Store         │
└─────────────────────────────────────────────────────────┘
```

### Port Configuration
All services use 9000-range ports to avoid conflicts:

| Service | Port | Description |
|---------|------|-------------|
| SurrealDB | 9000 | Database server |
| API Server | 9181 | FastAPI + Socket.IO |
| MCP Server | 9051 | Model Context Protocol |
| Agents | 9052 | AI/ML Services |
| Web UI | 9737 | React Frontend |

## 🚦 Quick Start

### Prerequisites
- Docker & Docker Compose
- OpenAI API key (optional, can be set via UI)

### 1. Environment Setup
```bash
# Copy environment template
cp .env.surreal .env

# Edit .env and add your OpenAI API key if desired
# OPENAI_API_KEY=your-key-here
```

### 2. Start Services
```bash
# Using the convenience script
./start-surreal.sh

# Or manually with docker-compose
docker-compose -f docker-compose.surreal.yml -p archon-surreal up -d
```

### 3. Access the Application
- **Web Interface**: http://localhost:9737
- **API Documentation**: http://localhost:9181/docs
- **MCP Server**: http://localhost:9051 (for IDE integration)
- **SurrealDB Console**: http://localhost:9000

## 🔧 Core Implementation

### Database Layer
- **SurrealDB Adapter** (`surrealdb_adapter.py`): Core database operations
- **Hybrid Adapter** (`hybrid_adapter.py`): Dual-database support
- **Storage Services**: Vector storage, document management, unified storage

### Search & RAG
- **SurrealDB RAG Service** (`surreal_rag_service.py`): Vector search implementation
- **GraphRAG Service** (`surrealdb_graphrag.py`): Graph-enhanced search
- **Hybrid Search** (`hybrid_search_strategy.py`): Combined vector+graph queries

### Migration Tools
- **Migration Service** (`postgres_to_surreal.py`): PostgreSQL → SurrealDB migration
- **Setup Service** (`surreal_setup.py`): Schema and initial configuration
- **Schema Files**: Complete SurrealDB schema definitions

## 📊 GraphRAG API Usage

### Basic RAG Query
```bash
curl -X POST http://localhost:9181/api/knowledge/search \
  -H "Content-Type: application/json" \
  -d '{
    "query": "How does authentication work?",
    "match_count": 10
  }'
```

### Graph-Enhanced Search
```bash
curl -X POST http://localhost:9181/api/rag/query \
  -H "Content-Type: application/json" \
  -H "X-RAG-Implementation: surrealdb" \
  -d '{
    "query": "user authentication patterns",
    "match_count": 10,
    "enable_graph_traversal": true,
    "max_hops": 2
  }'
```

### Performance Metrics
```bash
# Get A/B testing results
curl http://localhost:9181/api/rag/metrics

# Get search performance stats
curl http://localhost:9181/api/rag/performance
```

## 🗄️ Database Schema

### Core Tables
- **`document`**: Text chunks with vector embeddings
- **`source`**: Original documents and web pages
- **`project`** & **`task`**: Project management (optional)
- **`code_examples`**: Extracted code snippets

### Graph Relationships
- **`similar_to`**: Semantic similarity connections
- **`references`**: Direct reference relationships
- **`depends_on`**: Dependency relationships
- **`part_of`**: Hierarchical relationships
- **`implements`**: Implementation relationships

### SurrealQL Examples
```sql
# Vector similarity search
SELECT * FROM document WHERE embedding <|10|> $query_embedding;

# Graph traversal
SELECT * FROM document:123 ->similar_to->document;

# Community detection
SELECT community_id, count() as size
FROM document
GROUP BY community_id
ORDER BY size DESC;

# Combined vector + graph query
SELECT * FROM document
WHERE embedding <|5|> $embedding
  OR id IN (
    SELECT ->references->document.id FROM document
    WHERE embedding <|3|> $embedding
  );
```

## 🧪 Testing

### Run Integration Tests
```bash
# SurrealDB-specific tests
docker exec -it Archon-Surreal-Server \
  python -m pytest tests/test_surreal_graphrag.py -v

# Full integration suite
docker exec -it Archon-Surreal-Server \
  python -m pytest tests/test_integration_surreal_graphrag.py -v

# Hybrid mode tests
docker exec -it Archon-Surreal-Server \
  python -m pytest tests/test_hybrid_integration.py -v
```

### Performance Testing
```bash
# Vector search performance
docker exec -it Archon-Surreal-Server \
  python -m pytest tests/test_vector_graph_query.py -v

# GraphRAG performance
docker exec -it Archon-Surreal-Server \
  python -m pytest tests/test_surreal_graphrag.py::test_performance -v
```

## 🔄 Migration from PostgreSQL

If you have existing Archon data in PostgreSQL/Supabase:

```bash
# 1. Start both stacks (original + SurrealDB)
docker-compose up -d  # Original stack
docker-compose -f docker-compose.surreal.yml -p archon-surreal up -d

# 2. Run migration
docker exec -it Archon-Surreal-Server python -m \
  src.server.services.migration.postgres_to_surreal \
  --create-relationships \
  --enable-graphrag

# 3. Verify migration
curl http://localhost:9181/api/knowledge/items | jq '.total'
```

## 🚨 Troubleshooting

### Common Issues

**Services won't start?**
```bash
# Check status
docker-compose -f docker-compose.surreal.yml -p archon-surreal ps

# View logs
docker-compose -f docker-compose.surreal.yml -p archon-surreal logs -f
```

**Port conflicts?**
```bash
# Check port usage
lsof -i :9000 -i :9181 -i :9051 -i :9052 -i :9737

# Modify ports in .env.surreal if needed
```

**Database connection issues?**
```bash
# Test SurrealDB health
curl http://localhost:9000/health

# Reset database
docker-compose -f docker-compose.surreal.yml -p archon-surreal down -v
docker-compose -f docker-compose.surreal.yml -p archon-surreal up -d
```

**Vector search not working?**
```bash
# Check embeddings service
curl http://localhost:9181/api/internal/health

# Verify vector dimensions
docker exec -it Archon-Surreal-DB surreal sql \
  --namespace archon --database knowledge \
  "SELECT vector::dimension(embedding) FROM document LIMIT 1;"
```

## ⚡ Performance Optimization

### SurrealDB Tuning
Adjust in `docker-compose.surreal.yml`:
```yaml
surrealdb:
  command: start --auth --user root --pass root \
    --query-timeout 60s \
    --transaction-timeout 120s \
    --capabilities scripting,guest_access \
    file:/data/database.db
```

### Memory Configuration
- **Development**: 4GB+ Docker memory recommended
- **Production**: 8GB+ Docker memory recommended
- **Large datasets**: Consider SurrealDB Cloud or dedicated server

### Index Optimization
```sql
# Create vector index for faster similarity search
DEFINE INDEX vector_idx ON document FIELDS embedding MTREE DIMENSION 1536;

# Create text indexes for faster content search
DEFINE INDEX content_idx ON document FIELDS content SEARCH;
```

## 🔐 Security Considerations

⚠️ **This configuration is for development/testing only!**

For production deployment:

1. **Change default credentials** in `.env.surreal`
2. **Enable TLS/SSL** for all services
3. **Use proper authentication tokens** instead of root access
4. **Restrict network access** using Docker networks
5. **Regular backups** with `surreal export`

## 🗄️ Database Setup

### Initialize Database Schema
```bash
# Import the complete schema after starting SurrealDB
docker exec -i Archon-Surreal-DB \
  surreal import --namespace archon --database knowledge \
  < migration/archon_surrealdb_schema.surql
```

### Manual Backup & Restore
```bash
# Backup database
docker exec Archon-Surreal-DB \
  surreal export --namespace archon --database knowledge \
  > backup-$(date +%Y%m%d).surql

# Restore from backup
docker exec -i Archon-Surreal-DB \
  surreal import --namespace archon --database knowledge \
  < backup.surql
```
6. **Monitor resource usage** and set limits

## 🎯 Key Differences from Original Archon

### Technology Stack
- **Database**: SurrealDB instead of PostgreSQL/Supabase
- **Search**: Native vector + graph capabilities
- **Architecture**: Simplified, unified data layer

### Enhanced Capabilities
- **GraphRAG**: Relationship-aware search and retrieval
- **Community Detection**: Automatic knowledge clustering
- **Multi-hop Queries**: Deep relationship exploration
- **Unified API**: Single endpoint for complex searches

### Dependencies Added
```python
# Core SurrealDB support
"surrealdb>=1.0.6",

# Graph analysis libraries
"python-igraph>=0.11.9",     # Graph algorithms
"leidenalg>=0.10.2",         # Community detection
"networkx>=3.5",             # Graph utilities
```

### Files Added/Modified
- **Core services**: All `surreal_*` and `hybrid_*` services
- **Configuration**: SurrealDB-specific config and environment files
- **Migration tools**: PostgreSQL → SurrealDB migration utilities
- **Tests**: Comprehensive test suite for new functionality

## 🤝 Contributing

This implementation showcases the potential of combining vector search with graph databases for enhanced knowledge management. Areas for contribution:

- **Graph Algorithms**: Additional relationship types and traversal strategies
- **UI Enhancements**: Graph visualization and exploration interfaces
- **Performance**: Query optimization and caching strategies
- **Integrations**: Additional data sources and export formats

## 📝 License

Same as the original Archon project - see LICENSE file.

---

**Ready to explore knowledge graphs?** Start with `./start-surreal.sh` and visit http://localhost:9737!