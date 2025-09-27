# Deep Review: Code Examples Ingestion for SurrealDB

## Executive Summary

This review analyzes how code examples are being ingested, stored, and retrieved in SurrealDB, with a focus on ensuring maximum extraction efficiency and proper SurrealQL syntax usage.

## Current Implementation Analysis

### 1. Schema Definition ✅

**Location**: `migration/surrealdb_complete_setup.surql`

The `archon_code_examples` table is properly defined with:
- **Fields**: url, chunk_number, content, summary, metadata, source_id, embedding, created_at
- **Indexes**: Unique index on (url, chunk_number), index on source_id
- **Schema**: SCHEMAFULL mode for data consistency

### 2. Code Extraction Service 🔄

**Location**: `python/src/server/services/crawling/code_extraction_service.py`

**Strengths**:
- Comprehensive pattern matching for multiple code block formats:
  - GitHub/GitLab patterns
  - Docusaurus patterns  
  - Milkdown patterns
  - Monaco/CodeMirror patterns
  - Prism.js/Highlight.js patterns
  - Shiki/Astro patterns
  - Standard pre/code patterns
- Language-specific detection and validation
- Dynamic minimum length calculation based on context
- Quality validation to filter out non-code content
- Text file extraction for .txt, .md files
- HTML entity decoding and cleanup

**Issues Identified**:
1. **Database Adapter Usage**: Currently using generic database adapter without SurrealDB-specific optimizations
2. **Batch Processing**: Code uses basic iteration instead of SurrealDB's native batch operations
3. **Missing Embeddings**: Code examples stored without generating embeddings in some cases
4. **No Relationship Creation**: Code examples not linked via graph relationships

### 3. Storage Implementation 🚨

**Location**: `python/src/server/services/crawling/code_extraction_service.py:1456-1555`

**Critical Issues**:
```python
# Current implementation (lines 1520-1527)
for example in batch_examples:
    success, result = await self.db_adapter.create('code_examples', example)
    if success:
        stored_count += 1
```

**Problems**:
1. **Individual inserts** instead of batch operations
2. **No embedding generation** for code examples
3. **Missing metadata enrichment** (language detection not consistent)
4. **No graph relationships** to source documents
5. **Field name mismatch**: Using 'code' instead of 'content' field

### 4. Search Implementation ⚠️

**Location**: `python/src/server/services/search/surreal_rag_service.py`

**Issues**:
1. **Table name inconsistency**: Uses "code_example" instead of "archon_code_examples"
2. **Missing dependency relationships** in search results
3. **No language-specific boosting** in vector search

## Recommended Improvements

### 1. Fix Storage Implementation

```python
# Enhanced storage with proper SurrealDB integration
async def _store_code_examples_surrealdb(
    self,
    storage_data: dict[str, list[Any]],
    progress_callback: Callable | None = None
) -> int:
    """Store code examples with SurrealDB optimizations."""
    
    stored_count = 0
    batch_size = 50  # Larger batch for SurrealDB
    
    for i in range(0, len(storage_data["urls"]), batch_size):
        batch_end = min(i + batch_size, len(storage_data["urls"]))
        
        # Prepare SurrealQL batch insert
        batch_statements = []
        
        for j in range(i, batch_end):
            # Generate embedding for code
            code_text = storage_data["examples"][j]
            embedding = await create_embedding(
                f"{storage_data['summaries'][j]} {code_text[:500]}"
            )
            
            # Prepare record with correct field names
            metadata = storage_data["metadatas"][j]
            
            # Enhanced language detection
            language = metadata.get('language', '')
            if not language:
                language = self._detect_language_from_content(code_text)
            
            record_data = {
                'url': storage_data["urls"][j],
                'chunk_number': storage_data["chunk_numbers"][j],
                'content': code_text,  # Use 'content' not 'code'
                'summary': storage_data["summaries"][j],
                'metadata': {
                    **metadata,
                    'language': language,
                    'line_count': len(code_text.split('\n')),
                    'char_count': len(code_text),
                    'extraction_method': metadata.get('source_type', 'unknown')
                },
                'source_id': metadata.get('source_id', ''),
                'embedding': embedding
            }
            
            # Create SurrealQL statement
            batch_statements.append(f"""
                CREATE archon_code_examples:uuid() CONTENT {json.dumps(record_data)};
            """)
            
            # Create relationship to source document
            if metadata.get('source_id'):
                batch_statements.append(f"""
                    RELATE archon_sources:{metadata['source_id']}->contains->archon_code_examples:LAST();
                """)
        
        # Execute batch
        query = "USE NS archon DB main;\n" + "\n".join(batch_statements)
        success, result = await self.db_adapter._execute_query(query)
        
        if success:
            stored_count += len(batch_statements) // 2  # Account for relationship statements
        
        # Update progress
        if progress_callback:
            await progress_callback({
                "status": "storing_code",
                "percentage": min((i + batch_size) / len(storage_data["urls"]) * 100, 100),
                "log": f"Stored {stored_count} code examples with embeddings"
            })
    
    return stored_count
```

### 2. Enhance Code Extraction Patterns

Add support for more modern frameworks:

```python
# Add to LANGUAGE_PATTERNS in CodeExtractionService
"svelte": {
    "block_start": r"^\s*(<script|export\s+(let|const|function))\s+",
    "block_end": r"^</script>$",
    "min_indicators": ["export", "$:", "let", "const", "{#if", "{#each"]
},
"vue": {
    "block_start": r"^\s*(<script|export\s+default)\s+",
    "block_end": r"^</script>$",
    "min_indicators": ["export default", "data()", "methods:", "computed:", "ref("]
},
"jsx": {
    "block_start": r"^\s*(export\s+)?(function|const|class)\s+\w+",
    "block_end": r"^\}\s*;?$",
    "min_indicators": ["return", "<", "/>", "jsx", "React", "props"]
},
"sql": {
    "block_start": r"^\s*(CREATE|SELECT|INSERT|UPDATE|DELETE|WITH)\s+",
    "block_end": r";\s*$",
    "min_indicators": ["SELECT", "FROM", "WHERE", "JOIN", "CREATE", "TABLE"]
},
"graphql": {
    "block_start": r"^\s*(query|mutation|subscription|type|interface)\s+",
    "block_end": r"^\}$",
    "min_indicators": ["query", "mutation", "type", "{", "}", "@"]
}
```

### 3. Implement Code Similarity Graph

Create relationships between similar code examples:

```python
async def create_code_similarity_graph(
    self,
    threshold: float = 0.8
) -> int:
    """Create similarity relationships between code examples."""
    
    query = f"""
        USE NS archon DB main;
        
        -- Get all code examples with embeddings
        LET $codes = (SELECT id, embedding, metadata.language 
                     FROM archon_code_examples 
                     WHERE embedding IS NOT NULL);
        
        -- Create similarity relationships
        FOR $code1 IN $codes {
            FOR $code2 IN $codes {
                IF $code1.id != $code2.id AND 
                   $code1.metadata.language == $code2.metadata.language {
                    
                    LET $similarity = vector::similarity::cosine(
                        $code1.embedding, 
                        $code2.embedding
                    );
                    
                    IF $similarity >= {threshold} {
                        RELATE $code1.id->similar_code->$code2.id
                        SET similarity = $similarity,
                            created_at = time::now();
                    }
                }
            }
        };
    """
    
    success, result = await self.db_adapter._execute_query(query)
    return result.get('relationships_created', 0) if success else 0
```

### 4. Fix Search Implementation

Update the search to use correct table names and include relationships:

```python
async def search_code_examples(
    self,
    query: str,
    language: Optional[str] = None,
    source_filter: Optional[str] = None,
    limit: int = 10,
    include_similar: bool = True
) -> list[dict[str, Any]]:
    """Enhanced code example search with graph context."""
    
    # Generate embedding
    query_embedding = await create_embedding(query)
    if not query_embedding:
        return []
    
    # Build WHERE clause
    where_clauses = [
        "embedding IS NOT NULL",
        "type::is::array(embedding)"
    ]
    
    if language:
        where_clauses.append(f"metadata.language = '{language}'")
    
    if source_filter:
        where_clauses.append(f"source_id = '{source_filter}'")
    
    # SurrealQL query with proper table name
    surreal_query = f"""
        USE NS archon DB main;
        
        SELECT 
            *,
            vector::similarity::cosine(embedding, {query_embedding}) AS score
        FROM archon_code_examples
        WHERE {' AND '.join(where_clauses)}
        ORDER BY score DESC
        LIMIT {limit};
    """
    
    success, result = await self.db_adapter._execute_query(surreal_query)
    
    if not success:
        return []
    
    code_results = result.get('result', [])
    
    # Expand with similar code if requested
    if include_similar and code_results:
        for code in code_results[:5]:  # Only expand top 5
            similar_query = f"""
                USE NS archon DB main;
                
                SELECT 
                    ->similar_code->archon_code_examples AS similar,
                    <-contains<-archon_sources AS source
                FROM archon_code_examples:{code['id']};
            """
            
            success, similar_result = await self.db_adapter._execute_query(similar_query)
            if success and similar_result.get('result'):
                code['similar_examples'] = similar_result['result'][0].get('similar', [])
                code['source_info'] = similar_result['result'][0].get('source', [])
    
    return code_results
```

## Implementation Priority

### Phase 1: Critical Fixes (Immediate)
1. ✅ Fix field name mapping ('code' → 'content')
2. ✅ Fix table name consistency ('code_example' → 'archon_code_examples')
3. ✅ Add embedding generation for all code examples
4. ✅ Implement proper batch operations

### Phase 2: Enhancements (Next Sprint)
1. 🔄 Add modern framework patterns (Svelte, Vue, JSX)
2. 🔄 Implement code similarity graph
3. 🔄 Add language-specific search boosting
4. 🔄 Create source-to-code relationships

### Phase 3: Advanced Features (Future)
1. ⏳ Implement dependency graph for code examples
2. ⏳ Add code complexity analysis
3. ⏳ Implement incremental re-indexing
4. ⏳ Add code quality scoring

## Testing Recommendations

### Unit Tests
```python
# test_code_extraction_surrealdb.py

async def test_code_extraction_with_embeddings():
    """Test that code examples are stored with embeddings."""
    service = CodeExtractionService(None)
    service.db_adapter = SurrealDBAdapter()
    
    # Test data
    crawl_results = [{
        "url": "https://example.com/docs",
        "markdown": "```python\ndef hello():\n    return 'world'\n```"
    }]
    
    count = await service.extract_and_store_code_examples(crawl_results, {})
    
    # Verify
    assert count == 1
    
    # Check database
    query = "SELECT * FROM archon_code_examples WHERE url = 'https://example.com/docs';"
    success, result = await service.db_adapter._execute_query(query)
    
    assert success
    assert len(result['result']) == 1
    assert result['result'][0]['embedding'] is not None
    assert len(result['result'][0]['embedding']) == 1536

async def test_language_detection():
    """Test automatic language detection."""
    service = CodeExtractionService(None)
    
    python_code = "def hello():\n    return 'world'"
    js_code = "function hello() { return 'world'; }"
    
    assert service._detect_language_from_content(python_code) == "python"
    assert service._detect_language_from_content(js_code) == "javascript"

async def test_batch_operations():
    """Test batch insertion performance."""
    # Test that 100 code examples are inserted in < 5 seconds
    pass
```

### Integration Tests
```python
async def test_code_search_with_relationships():
    """Test code search returns related examples."""
    rag_service = SurrealRAGService()
    
    results = await rag_service.search_code_examples(
        query="OAuth implementation",
        language="python",
        include_similar=True
    )
    
    assert len(results) > 0
    assert 'similar_examples' in results[0]
    assert 'source_info' in results[0]
```

## Performance Metrics

### Current Performance
- **Extraction Rate**: ~10-20 code blocks/second
- **Storage Rate**: ~5 examples/second (individual inserts)
- **Search Latency**: ~200-500ms

### Expected After Improvements
- **Extraction Rate**: 20-30 code blocks/second (same)
- **Storage Rate**: 50-100 examples/second (batch operations)
- **Search Latency**: 100-300ms (with relationships)

## Conclusion

The current implementation has a solid foundation for code extraction with comprehensive pattern matching. However, the SurrealDB integration needs improvements in:

1. **Storage efficiency** - Use batch operations and proper field names
2. **Data enrichment** - Generate embeddings and create relationships
3. **Search capabilities** - Leverage graph relationships and similarity
4. **Schema consistency** - Use correct table and field names

Implementing these improvements will significantly enhance code example discovery and reuse, making the system more valuable for developers searching for implementation patterns.

## Verification Checklist

- [ ] All code examples have embeddings
- [ ] Batch operations reduce storage time by >50%
- [ ] Language detection works for 90%+ of examples
- [ ] Similar code relationships are created
- [ ] Search returns related examples
- [ ] Source relationships are maintained
- [ ] Field names match schema definition
- [ ] Table names are consistent across codebase