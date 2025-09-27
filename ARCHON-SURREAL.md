# Archon-Surreal: Full SurrealDB Implementation

## Overview

Archon-Surreal is a complete implementation of the Archon knowledge management system that runs entirely on SurrealDB, featuring:

- **GraphRAG**: Microsoft-inspired graph-enhanced retrieval augmented generation
- **Vector + Graph Search**: Unified queries combining semantic similarity and graph traversal
- **Community Detection**: Automatic clustering of related knowledge
- **Multi-hop Reasoning**: Traverse knowledge graphs up to N levels deep
- **Zero Dependencies**: No PostgreSQL or Supabase required

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    Archon-Surreal Stack                  │
├───────────────────────────────────────────────────────────┤
│  Frontend (9737)  │  API Server (9181) │  MCP (9051)    │
├───────────────────────────────────────────────────────────┤
│                   Agents Service (9052)                  │
├───────────────────────────────────────────────────────────┤
│                    SurrealDB (9000)                      │
│         Unified Vector + Graph + Document Store          │
└───────────────────────────────────────────────────────────┘
```

## Quick Start

### 1. Configure Environment

```bash
# Copy the environment template
cp .env.surreal.example .env.surreal

# Edit .env.surreal and add your OpenAI API key (optional)
```

### 2. Start the Stack

```bash
# Use the convenience script
./start-surreal.sh

# Or manually with docker-compose
docker-compose -f docker-compose.surreal.yml -p archon-surreal up -d
```

### 3. Access Services

- **Web UI**: http://localhost:9737
- **API Server**: http://localhost:9181
- **MCP Server**: http://localhost:9051 (for Cursor/Windsurf)
- **SurrealDB**: http://localhost:9000

## Port Mapping

All ports are offset to avoid conflicts with the main Archon stack:

| Service | Archon-Surreal | Main Archon | Description |
|---------|----------------|-------------|-------------|
| SurrealDB | 9000 | - | Database |
| API Server | 9181 | 8181 | FastAPI + Socket.IO |
| MCP Server | 9051 | 8051 | Model Context Protocol |
| Agents | 9052 | 8052 | AI/ML Services |
| Web UI | 9737 | 3737 | React Frontend |

## Features

### GraphRAG Capabilities

1. **Vector Search**: Traditional semantic similarity search
2. **Graph Traversal**: Multi-hop relationship exploration
3. **Unified Queries**: Combined vector + graph in single query
4. **Community Context**: Leverage detected knowledge clusters
5. **Relationship Types**:
   - `similar_to`: Semantic similarity
   - `references`: Direct references
   - `depends_on`: Dependencies
   - `part_of`: Hierarchical relationships
   - `implements`: Implementation relationships

### API Endpoints

All standard Archon endpoints work, plus GraphRAG-specific features:

```bash
# Perform GraphRAG search
curl -X POST http://localhost:9181/api/rag/query \
  -H "Content-Type: application/json" \
  -H "X-RAG-Implementation: surrealdb" \
  -d '{
    "query": "How does authentication work?",
    "match_count": 10
  }'

# Get A/B testing metrics
curl http://localhost:9181/api/rag/metrics
```

### SurrealQL Examples

Connect to SurrealDB to run queries directly:

```bash
# Connect via CLI
docker exec -it Archon-Surreal-DB surreal sql \
  --namespace archon \
  --database knowledge \
  --auth-level root

# Example queries
SELECT * FROM document WHERE content ~ "authentication";
SELECT * FROM document WHERE embedding <|10|> $embedding;
SELECT * FROM document:123 ->similar_to->document;
```

## Development

### Running Tests

```bash
# Run SurrealDB-specific tests
docker exec -it Archon-Surreal-Server \
  python -m pytest tests/test_surreal_graphrag.py -v

# Run integration tests
docker exec -it Archon-Surreal-Server \
  python -m pytest tests/test_integration_surreal_graphrag.py -v
```

### Monitoring

```bash
# View all logs
docker-compose -f docker-compose.surreal.yml -p archon-surreal logs -f

# View specific service logs
docker-compose -f docker-compose.surreal.yml -p archon-surreal logs -f surrealdb
docker-compose -f docker-compose.surreal.yml -p archon-surreal logs -f archon-surreal-server
```

### Database Management

```bash
# Backup SurrealDB
docker exec Archon-Surreal-DB \
  surreal export --namespace archon --database knowledge \
  > backup-$(date +%Y%m%d).surql

# Restore from backup
docker exec -i Archon-Surreal-DB \
  surreal import --namespace archon --database knowledge \
  < backup.surql
```

## Migration from PostgreSQL

If you have existing data in PostgreSQL/Supabase:

```bash
# Run migration (requires both stacks running)
docker exec -it Archon-Surreal-Server python -m \
  src.server.services.migration.postgres_to_surreal \
  --create-relationships \
  --enable-graphrag
```

## Troubleshooting

### Services not starting?

```bash
# Check service status
docker-compose -f docker-compose.surreal.yml -p archon-surreal ps

# View detailed logs
docker-compose -f docker-compose.surreal.yml -p archon-surreal logs --tail=50
```

### Port conflicts?

```bash
# Check if ports are in use
lsof -i :9000 -i :9181 -i :9051 -i :9052 -i :9737

# Stop conflicting services or change ports in .env.surreal
```

### Database connection issues?

```bash
# Test SurrealDB connection
curl http://localhost:9000/health

# Recreate database
docker-compose -f docker-compose.surreal.yml -p archon-surreal down -v
docker-compose -f docker-compose.surreal.yml -p archon-surreal up -d
```

## Performance Tuning

### SurrealDB Optimization

Edit `docker-compose.surreal.yml` to adjust:

```yaml
surrealdb:
  command: start --auth --user root --pass root \
    --query-timeout 60s \
    --transaction-timeout 120s \
    file:/data/database.db
```

### Memory Allocation

For large knowledge bases, increase Docker memory:

```bash
# Docker Desktop: Preferences > Resources > Memory
# Recommended: 8GB+ for production use
```

## Security Notes

⚠️ **This setup is for development/testing only!**

For production:
1. Change default passwords in `.env.surreal`
2. Use proper authentication tokens
3. Enable TLS/SSL for all services
4. Restrict network access
5. Regular backups

## Contributing

The Archon-Surreal implementation showcases the full potential of GraphRAG. Contributions welcome for:

- Additional relationship types
- Advanced graph algorithms
- Performance optimizations
- UI enhancements for graph visualization

## License

Same as main Archon project.