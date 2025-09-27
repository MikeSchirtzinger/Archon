# PostgreSQL to SurrealQL Function Mapping

This document provides a comprehensive mapping of PostgreSQL/pgvector functions to their SurrealQL equivalents for the Archon migration.

## Table of Contents
- [Data Types](#data-types)
- [Schema Operations](#schema-operations)
- [Vector Operations](#vector-operations)
- [JSON/JSONB Operations](#jsonjsonb-operations)
- [Date/Time Functions](#datetime-functions)
- [String Functions](#string-functions)
- [Aggregate Functions](#aggregate-functions)
- [Window Functions](#window-functions)
- [Full-Text Search](#full-text-search)

## Data Types

| PostgreSQL | SurrealQL | Notes |
|------------|-----------|-------|
| `UUID` | `string` or custom ID | SurrealDB uses custom record IDs |
| `TEXT` | `string` | |
| `VARCHAR(n)` | `string` | Length validation via ASSERT |
| `INTEGER` | `int` | |
| `BIGINT` | `int` | SurrealDB int is 64-bit |
| `BOOLEAN` | `bool` | |
| `TIMESTAMP WITH TIME ZONE` | `datetime` | Always timezone-aware |
| `JSONB` | `object` or `array` | Native JSON support |
| `VECTOR(n)` | `array<float>` | For embeddings |
| `SERIAL/BIGSERIAL` | Auto-generated ID | Use SurrealDB's ID generation |

## Schema Operations

### Table Creation

**PostgreSQL:**
```sql
CREATE TABLE IF NOT EXISTS users (
    id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
    email VARCHAR(255) UNIQUE NOT NULL,
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);
```

**SurrealQL:**
```surreal
DEFINE TABLE users SCHEMAFULL;
DEFINE FIELD email ON TABLE users TYPE string ASSERT $value != NONE;
DEFINE FIELD metadata ON TABLE users TYPE object DEFAULT {};
DEFINE FIELD created_at ON TABLE users TYPE datetime DEFAULT time::now();
DEFINE INDEX idx_users_email ON TABLE users COLUMNS email UNIQUE;
```

### Indexes

**PostgreSQL:**
```sql
CREATE INDEX idx_metadata ON users USING GIN(metadata);
CREATE INDEX idx_embedding ON documents USING ivfflat (embedding vector_cosine_ops);
```

**SurrealQL:**
```surreal
DEFINE INDEX idx_metadata ON TABLE users COLUMNS metadata.*;
DEFINE INDEX idx_embedding ON TABLE documents COLUMNS embedding;
```

### Constraints

**PostgreSQL:**
```sql
ALTER TABLE tasks ADD CONSTRAINT chk_status 
    CHECK (status IN ('todo', 'done'));
```

**SurrealQL:**
```surreal
DEFINE FIELD status ON TABLE tasks TYPE string 
    ASSERT $value IN ['todo', 'done'];
```

## Vector Operations

### Vector Similarity Search

**PostgreSQL (pgvector):**
```sql
-- Cosine similarity
SELECT *, 1 - (embedding <=> query_embedding) AS similarity
FROM documents
ORDER BY embedding <=> query_embedding
LIMIT 10;

-- Euclidean distance
SELECT *, embedding <-> query_embedding AS distance
FROM documents
ORDER BY embedding <-> query_embedding
LIMIT 10;

-- Inner product
SELECT *, embedding <#> query_embedding AS score
FROM documents
ORDER BY embedding <#> query_embedding DESC
LIMIT 10;
```

**SurrealQL (with custom functions):**
```surreal
-- Cosine similarity (implemented in Python service)
LET $results = (
    SELECT *, 
    fn::cosine_similarity(embedding, $query_embedding) AS similarity
    FROM documents
    ORDER BY similarity DESC
    LIMIT 10
);

-- Or using the Python service for now:
-- await vector_service.vector_search(table, query_embedding, limit)
```

### Vector Aggregation

**PostgreSQL:**
```sql
SELECT AVG(embedding) AS centroid FROM documents WHERE category = 'tech';
```

**SurrealQL:**
```surreal
-- Needs custom implementation
-- Use Python service: vector_service.compute_centroid(embeddings)
```

## JSON/JSONB Operations

### JSON Access

**PostgreSQL:**
```sql
SELECT metadata->>'key' AS value FROM sources;
SELECT metadata->'nested'->>'key' FROM sources;
SELECT metadata @> '{"type": "doc"}' FROM sources;
```

**SurrealQL:**
```surreal
SELECT metadata.key AS value FROM sources;
SELECT metadata.nested.key FROM sources;
SELECT * FROM sources WHERE metadata.type = 'doc';
```

### JSON Modification

**PostgreSQL:**
```sql
UPDATE sources SET metadata = jsonb_set(metadata, '{key}', '"value"');
UPDATE sources SET metadata = metadata || '{"new_key": "value"}';
```

**SurrealQL:**
```surreal
UPDATE sources SET metadata.key = 'value';
UPDATE sources MERGE { metadata: { new_key: 'value' } };
```

## Date/Time Functions

| PostgreSQL | SurrealQL | Example |
|------------|-----------|---------|
| `NOW()` | `time::now()` | `DEFAULT time::now()` |
| `CURRENT_TIMESTAMP` | `time::now()` | |
| `timezone('utc', NOW())` | `time::now()` | Always UTC |
| `date_part('year', date)` | `time::year(date)` | |
| `date_part('month', date)` | `time::month(date)` | |
| `interval '1 day'` | `1d` | Duration literals |
| `date + interval '7 days'` | `date + 7d` | |

## String Functions

| PostgreSQL | SurrealQL | Example |
|------------|-----------|---------|
| `LOWER(str)` | `string::lowercase(str)` | |
| `UPPER(str)` | `string::uppercase(str)` | |
| `LENGTH(str)` | `string::len(str)` | |
| `CONCAT(a, b)` | `string::concat(a, b)` | |
| `str LIKE '%pattern%'` | `str CONTAINS 'pattern'` | |
| `SUBSTRING(str, start, len)` | `string::slice(str, start, len)` | |
| `TRIM(str)` | `string::trim(str)` | |

## Aggregate Functions

| PostgreSQL | SurrealQL | Example |
|------------|-----------|---------|
| `COUNT(*)` | `count()` | `SELECT count() FROM users GROUP ALL` |
| `COUNT(DISTINCT col)` | `count(array::distinct(col))` | |
| `SUM(col)` | `math::sum(col)` | |
| `AVG(col)` | `math::mean(col)` | |
| `MAX(col)` | `math::max(col)` | |
| `MIN(col)` | `math::min(col)` | |
| `GROUP BY col` | `GROUP BY col` or `GROUP col` | |

## Window Functions

**PostgreSQL:**
```sql
SELECT *,
    ROW_NUMBER() OVER (PARTITION BY category ORDER BY created_at) AS rn,
    RANK() OVER (ORDER BY score DESC) AS rank
FROM documents;
```

**SurrealQL:**
```surreal
-- Limited window function support
-- Workaround using subqueries and array operations
LET $grouped = (
    SELECT category, 
           array::sort(SELECT * FROM documents WHERE category = $parent.category) AS docs
    FROM documents
    GROUP BY category
);
```

## Full-Text Search

**PostgreSQL:**
```sql
-- Using tsvector and tsquery
SELECT * FROM documents 
WHERE to_tsvector('english', content) @@ to_tsquery('search & query');

-- GIN index for full-text search
CREATE INDEX idx_content_fts ON documents USING GIN(to_tsvector('english', content));
```

**SurrealQL:**
```surreal
-- Basic text search
SELECT * FROM documents WHERE content CONTAINS 'search query';

-- Or using search index
DEFINE INDEX idx_content ON TABLE documents COLUMNS content SEARCH ANALYZER ascii;
SELECT * FROM documents WHERE content @@ 'search query';
```

## Common Query Patterns

### Upsert (INSERT ON CONFLICT)

**PostgreSQL:**
```sql
INSERT INTO settings (key, value) 
VALUES ('theme', 'dark')
ON CONFLICT (key) 
DO UPDATE SET value = EXCLUDED.value;
```

**SurrealQL:**
```surreal
UPDATE settings:theme SET value = 'dark';
-- Or
UPSERT settings:theme SET value = 'dark';
```

### CTEs (Common Table Expressions)

**PostgreSQL:**
```sql
WITH recent_docs AS (
    SELECT * FROM documents 
    WHERE created_at > NOW() - INTERVAL '7 days'
)
SELECT * FROM recent_docs WHERE score > 0.8;
```

**SurrealQL:**
```surreal
LET $recent_docs = (
    SELECT * FROM documents 
    WHERE created_at > time::now() - 7d
);
SELECT * FROM $recent_docs WHERE score > 0.8;
```

### Recursive Queries

**PostgreSQL:**
```sql
WITH RECURSIVE task_tree AS (
    SELECT * FROM tasks WHERE parent_id IS NULL
    UNION ALL
    SELECT t.* FROM tasks t
    JOIN task_tree tt ON t.parent_id = tt.id
)
SELECT * FROM task_tree;
```

**SurrealQL:**
```surreal
-- Use graph traversal
SELECT * FROM tasks WHERE parent_id = NONE
    FETCH children RECURSIVELY;
-- Or use relates_to edges for graph traversal
```

## Transaction Handling

**PostgreSQL:**
```sql
BEGIN;
INSERT INTO users (email) VALUES ('test@example.com');
UPDATE settings SET value = 'true' WHERE key = 'active';
COMMIT;
```

**SurrealQL:**
```surreal
BEGIN TRANSACTION;
CREATE users SET email = 'test@example.com';
UPDATE settings:active SET value = 'true';
COMMIT TRANSACTION;
```

## Triggers and Events

**PostgreSQL:**
```sql
CREATE TRIGGER update_timestamp 
BEFORE UPDATE ON users
FOR EACH ROW 
EXECUTE FUNCTION update_updated_at_column();
```

**SurrealQL:**
```surreal
DEFINE EVENT update_timestamp ON TABLE users
WHEN $event = "UPDATE" THEN {
    UPDATE users SET updated_at = time::now() WHERE id = $after.id
};
```

## Migration Considerations

### Key Differences

1. **IDs**: SurrealDB uses record IDs (table:id) instead of UUIDs
2. **Relationships**: SurrealDB has native graph edges, PostgreSQL uses foreign keys
3. **Vector Operations**: Currently need Python implementation for similarity calculations
4. **Permissions**: SurrealDB uses DEFINE ACCESS instead of RLS policies
5. **JSONB**: SurrealDB has native object/array types, no need for special JSON types

### Best Practices

1. Use SCHEMAFULL tables for strict validation (like PostgreSQL)
2. Implement vector operations in application layer until native support
3. Leverage graph features for relationships instead of JOIN operations
4. Use events instead of triggers for reactive behavior
5. Utilize native array/object types instead of JSONB

### Performance Tips

1. Create appropriate indexes for frequently queried fields
2. Use batch operations for bulk inserts/updates
3. Implement caching for vector similarity calculations
4. Consider using SCHEMALESS for flexible data structures
5. Optimize graph traversals with proper edge definitions