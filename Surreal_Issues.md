# SurrealDB Integration Issues and Solutions

## Overview
When migrating from Supabase (PostgreSQL) to SurrealDB, we encountered several integration issues. This document outlines the patterns and solutions that need to be applied across the entire codebase.

## Key Issues and Patterns

### 1. Environment Variable Detection
**Issue**: Code needs to detect when running in SurrealDB mode vs Supabase mode.

**Solution Pattern**:
```python
import os
if os.getenv("DISABLE_SUPABASE", "false").lower() == "true":
    # SurrealDB implementation
else:
    # Supabase implementation
```

### 2. Service Discovery in Docker
**Issue**: Container-to-container communication requires different hostnames.

**Solution Pattern**:
```python
surreal_host = "surrealdb" if os.getenv("SERVICE_DISCOVERY_MODE") == "docker_compose" else "localhost"
surreal_port = "8000" if os.getenv("SERVICE_DISCOVERY_MODE") == "docker_compose" else "9000"
surreal_url = f"http://{surreal_host}:{surreal_port}/sql"
```

### 3. UI Proxy Configuration
**Issue**: Vite dev server needs to proxy to correct backend service name.

**Solution**: Modified `vite.config.ts` to detect SurrealDB mode:
```typescript
const isSurrealDB = process.env.DISABLE_SUPABASE === 'true';
const internalHost = isSurrealDB ? 'archon-surreal-server' : 'archon-server';
```

**Environment Variables Required in docker-compose.yml**:
```yaml
environment:
  - DISABLE_SUPABASE=true
  - DOCKER_ENV=true
```

### 4. SurrealDB Query Syntax Differences

#### Record IDs
**Issue**: SurrealDB doesn't accept hyphens in record IDs.
```python
# Replace hyphens with underscores
source_id = str(uuid.uuid4()).replace('-', '_')
```

#### Namespace and Database Selection
**Issue**: Every query needs to specify namespace and database.
```python
query = """
USE NS archon DB main;
SELECT * FROM sources;
"""
```

#### Query Response Format
**Issue**: SurrealDB returns array of results for each statement.
```python
response_data = await resp.json()
# Response is array: [{"status": "OK", "result": ...}, ...]
for result in response_data:
    if result.get("status") == "OK" and result.get("result"):
        # Process result
```

### 5. Data Structure Mismatches

#### UI Expects Nested Metadata
**Issue**: UI components expect data nested under `metadata` field.

**Backend Transformation Required**:
```python
transformed_items.append({
    "id": source_id,
    "source_id": source_id,
    "url": item.get("url"),
    "title": item.get("title"),
    "metadata": {
        "knowledge_type": ui_knowledge_type,
        "source_type": source_type,
        "tags": item.get("tags", []),
        "status": "active",
        # ... other metadata fields
    }
})
```

#### Field Name Mappings
- `knowledge_type` values: "technical", "api-documentation" → UI expects "technical" or "business"
- `source_type`: Database stores as part of data → UI expects "url" or "file"
- `status`: "completed" → UI expects "active"

## Endpoints Needing Updates

### Already Fixed
- [x] `/api/knowledge-items/crawl` - Create source in SurrealDB
- [x] `/api/knowledge-items` - List sources from SurrealDB

### Still Need Fixing
- [ ] `/api/knowledge-items/{source_id}` - DELETE operation
- [ ] `/api/knowledge-items/{source_id}/code-examples` - Query code examples
- [ ] `/api/projects` - All project operations
- [ ] `/api/projects/{id}/tasks` - Task operations
- [ ] `/api/knowledge/search` - RAG search functionality
- [ ] `/api/knowledge-items/{source_id}` - PUT update operation
- [ ] `/api/knowledge-items/{source_id}/refresh` - Re-crawl operation

## Required SurrealDB Tables

Currently created:
- `sources` - Knowledge sources from crawling

Still needed:
- `documents` - Document chunks with embeddings
- `code_examples` - Extracted code snippets
- `projects` - Project management
- `tasks` - Task tracking
- `archon_settings` - Configuration (already created)

## Common Implementation Pattern

For each endpoint that needs updating:

1. **Check environment** for SurrealDB mode
2. **Build appropriate query** with USE statement
3. **Execute query** with proper auth headers
4. **Parse response** handling SurrealDB's array format
5. **Transform data** to match UI expectations
6. **Handle errors** with appropriate fallbacks

Example template:
```python
import os
if os.getenv("DISABLE_SUPABASE", "false").lower() == "true":
    import aiohttp
    import json
    
    surreal_host = "surrealdb" if os.getenv("SERVICE_DISCOVERY_MODE") == "docker_compose" else "localhost"
    surreal_port = "8000" if os.getenv("SERVICE_DISCOVERY_MODE") == "docker_compose" else "9000"
    surreal_url = f"http://{surreal_host}:{surreal_port}/sql"
    
    headers = {
        "Accept": "application/json",
        "NS": "archon",
        "DB": "main"
    }
    
    auth = aiohttp.BasicAuth("root", "root")
    
    query = f"""
    USE NS archon DB main;
    -- Your SurrealDB query here
    """
    
    async with aiohttp.ClientSession() as session:
        async with session.post(surreal_url, data=query, headers=headers, auth=auth) as resp:
            if resp.status == 200:
                response_data = await resp.json()
                # Parse and transform response
            else:
                # Handle error
```

## Testing Checklist

For each fixed endpoint:
- [ ] Test via direct API call (curl)
- [ ] Test via UI interaction
- [ ] Verify data structure matches UI expectations
- [ ] Check error handling
- [ ] Confirm Docker container communication works
- [ ] Validate data persistence in SurrealDB

## Priority Order for Fixes

1. **Critical** - Breaking UI functionality:
   - DELETE operations for knowledge items
   - Projects and Tasks table creation and operations

2. **Important** - Missing features:
   - Code examples extraction and display
   - RAG search functionality
   - Document chunking and embeddings

3. **Nice to have** - Enhancements:
   - Refresh/re-crawl functionality
   - Bulk operations
   - Advanced filtering

## Notes

- All changes should maintain backward compatibility with Supabase mode
- Use environment variable checks to switch between implementations
- Keep transformation logic to map between database and UI expectations
- Test both modes (Supabase and SurrealDB) when possible