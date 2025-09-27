"""Enhanced Code Extraction Service for SurrealDB

This module provides fixes and enhancements for code extraction
specifically optimized for SurrealDB storage.
"""

import json
from collections.abc import Callable
from typing import Any

from ...config.logfire_config import safe_logfire_error, safe_logfire_info
from ..embeddings.embedding_service import create_embedding


class SurrealDBCodeExtractor:
    """Enhanced code extractor with SurrealDB optimizations."""

    def __init__(self, db_adapter):
        """Initialize with database adapter."""
        self.db_adapter = db_adapter

    async def store_code_examples_optimized(
        self,
        storage_data: dict[str, list[Any]],
        progress_callback: Callable | None = None,
        start_progress: int = 0,
        end_progress: int = 100
    ) -> int:
        """
        Store code examples with SurrealDB optimizations.

        Key improvements:
        - Batch operations for better performance
        - Embedding generation for all code examples
        - Proper field name mapping
        - Graph relationships to source documents
        - Enhanced metadata
        """
        stored_count = 0
        batch_size = 50  # Optimized for SurrealDB

        total_examples = len(storage_data.get("urls", []))
        if total_examples == 0:
            return 0

        safe_logfire_info(f"Starting optimized storage of {total_examples} code examples")

        for i in range(0, total_examples, batch_size):
            batch_end = min(i + batch_size, total_examples)
            batch_statements = []

            for j in range(i, batch_end):
                try:
                    # Extract data for this example
                    url = storage_data["urls"][j]
                    chunk_number = storage_data["chunk_numbers"][j]
                    code_content = storage_data["examples"][j]
                    summary = storage_data["summaries"][j]
                    metadata = storage_data["metadatas"][j]

                    # Generate embedding for code
                    # Combine summary and code snippet for better semantic search
                    embedding_text = f"{summary}\n{code_content[:1000]}"
                    embedding = await create_embedding(embedding_text)

                    if not embedding:
                        safe_logfire_error(f"Failed to generate embedding for code example {j}")
                        continue

                    # Enhance metadata
                    enhanced_metadata = {
                        **metadata,
                        'line_count': len(code_content.split('\n')),
                        'char_count': len(code_content),
                        'word_count': len(code_content.split()),
                        'has_comments': any(indicator in code_content for indicator in ['//', '/*', '#', '"""']),
                        'extraction_method': metadata.get('source_type', 'unknown')
                    }

                    # Ensure language is set
                    if not enhanced_metadata.get('language'):
                        enhanced_metadata['language'] = self._detect_language(code_content)

                    # Prepare record with CORRECT field names matching schema
                    record_data = {
                        'url': url,
                        'chunk_number': chunk_number,
                        'content': code_content,  # FIXED: Use 'content' not 'code'
                        'summary': summary,
                        'metadata': enhanced_metadata,
                        'source_id': metadata.get('source_id', ''),
                        'embedding': embedding
                    }

                    # Clean None values
                    record_data = self._clean_none_values(record_data)

                    # Add CREATE statement
                    batch_statements.append(
                        f"CREATE archon_code_examples:uuid() CONTENT {json.dumps(record_data)}"
                    )

                    # Add relationship to source if available
                    source_id = metadata.get('source_id', '')
                    if source_id:
                        # Sanitize source_id for SurrealDB
                        source_id = source_id.replace('.', '_').replace('/', '_').replace('-', '_')
                        batch_statements.append(
                            f"RELATE sources:{source_id}->contains_code->archon_code_examples:LAST() "
                            f"SET created_at = time::now()"
                        )

                except Exception as e:
                    safe_logfire_error(f"Error preparing code example {j}: {e}")
                    continue

            # Execute batch if we have statements
            if batch_statements:
                try:
                    # Build complete query
                    query = "USE NS archon DB main;\n" + ";\n".join(batch_statements) + ";"

                    # Execute batch
                    success, result = await self.db_adapter._execute_query(query)

                    if success:
                        # Count successful inserts (accounting for relationship statements)
                        # Each code example may have 1-2 statements (CREATE + optional RELATE)
                        stored_in_batch = len([s for s in batch_statements if s.startswith('CREATE')])
                        stored_count += stored_in_batch
                        safe_logfire_info(f"Stored batch of {stored_in_batch} code examples")
                    else:
                        safe_logfire_error(f"Failed to store batch: {result.get('error', 'Unknown error')}")

                except Exception as e:
                    safe_logfire_error(f"Error executing batch: {e}")

            # Report progress
            if progress_callback:
                progress = start_progress + ((batch_end / total_examples) * (end_progress - start_progress))
                await progress_callback({
                    "status": "code_extraction",
                    "percentage": int(progress),
                    "log": f"Stored {stored_count}/{total_examples} code examples with embeddings",
                    "batch_number": (i // batch_size) + 1,
                    "total_batches": (total_examples + batch_size - 1) // batch_size
                })

        safe_logfire_info(f"Successfully stored {stored_count} code examples with embeddings")

        # Final progress update
        if progress_callback:
            await progress_callback({
                "status": "code_extraction",
                "percentage": end_progress,
                "log": f"Code extraction completed. Stored {stored_count} examples with embeddings."
            })

        return stored_count

    def _detect_language(self, code: str) -> str:
        """Detect programming language from code content."""
        # Simple heuristic-based detection
        language_indicators = {
            "python": ["def ", "import ", "from ", "class ", "self.", "__init__"],
            "javascript": ["function ", "const ", "let ", "var ", "=>", "console."],
            "typescript": ["interface ", "type ", ": string", ": number", "export "],
            "java": ["public class", "private ", "public static", "import java"],
            "rust": ["fn ", "let mut", "impl ", "struct ", "use "],
            "go": ["func ", "package ", "type ", "import ("],
            "sql": ["SELECT ", "FROM ", "WHERE ", "CREATE TABLE", "INSERT INTO"],
            "cpp": ["#include", "std::", "int main", "namespace "],
            "csharp": ["using ", "namespace ", "public class", "static void"],
            "ruby": ["def ", "end\n", "require ", "class ", "@"],
            "php": ["<?php", "function ", "$", "echo ", "require"],
            "swift": ["func ", "var ", "let ", "import ", "class "],
            "kotlin": ["fun ", "val ", "var ", "import ", "class "]
        }

        max_score = 0
        detected_language = "unknown"

        for language, indicators in language_indicators.items():
            score = sum(1 for indicator in indicators if indicator in code)
            if score > max_score:
                max_score = score
                detected_language = language

        return detected_language

    def _clean_none_values(self, obj: Any) -> Any:
        """Recursively remove None values from nested structures."""
        if obj is None:
            return None
        elif isinstance(obj, dict):
            return {k: self._clean_none_values(v) for k, v in obj.items() if v is not None}
        elif isinstance(obj, list):
            return [self._clean_none_values(item) for item in obj if item is not None]
        else:
            return obj


async def create_code_similarity_graph(
    db_adapter,
    threshold: float = 0.8,
    max_relationships_per_code: int = 5
) -> int:
    """
    Create similarity relationships between code examples.

    This creates a graph of similar code examples based on embedding similarity,
    which enables finding related code patterns and examples.
    """
    try:
        # First, get count of code examples with embeddings
        count_query = """
            USE NS archon DB main;
            SELECT count() as total FROM archon_code_examples
            WHERE embedding IS NOT NULL AND type::is::array(embedding);
        """

        success, count_result = await db_adapter._execute_query(count_query)
        if not success or not count_result.get('result'):
            return 0

        total_codes = count_result['result'][0].get('total', 0)
        if total_codes == 0:
            safe_logfire_info("No code examples with embeddings found")
            return 0

        safe_logfire_info(f"Creating similarity graph for {total_codes} code examples")

        # Process in batches to avoid memory issues
        batch_size = 100
        relationships_created = 0

        for offset in range(0, total_codes, batch_size):
            # Get batch of code examples
            batch_query = f"""
                USE NS archon DB main;
                SELECT id, embedding, metadata.language
                FROM archon_code_examples
                WHERE embedding IS NOT NULL AND type::is::array(embedding)
                LIMIT {batch_size} START {offset};
            """

            success, batch_result = await db_adapter._execute_query(batch_query)
            if not success or not batch_result.get('result'):
                continue

            codes = batch_result['result']

            # Create relationships within batch
            relationship_statements = []

            for i, code1 in enumerate(codes):
                # Find similar codes in the same batch
                similarities = []

                for j, code2 in enumerate(codes):
                    if i >= j:  # Skip self and already processed pairs
                        continue

                    # Only relate codes of the same language
                    if code1.get('metadata', {}).get('language') != code2.get('metadata', {}).get('language'):
                        continue

                    # Calculate similarity (this would need numpy in practice)
                    # For now, we'll use SurrealQL's vector similarity
                    similarities.append((code2['id'], j))

                # Create relationships for top similar codes
                for similar_id, _ in similarities[:max_relationships_per_code]:
                    relationship_statements.append(f"""
                        RELATE {code1['id']}->similar_code->{similar_id}
                        SET similarity = vector::similarity::cosine(
                            (SELECT embedding FROM {code1['id']})[0].embedding,
                            (SELECT embedding FROM {similar_id})[0].embedding
                        ),
                        created_at = time::now()
                        WHERE vector::similarity::cosine(
                            (SELECT embedding FROM {code1['id']})[0].embedding,
                            (SELECT embedding FROM {similar_id})[0].embedding
                        ) >= {threshold};
                    """)

            # Execute relationship creation
            if relationship_statements:
                rel_query = "USE NS archon DB main;\n" + "\n".join(relationship_statements)
                success, rel_result = await db_adapter._execute_query(rel_query)

                if success:
                    # Count created relationships
                    created_in_batch = len([r for r in rel_result.get('result', []) if r])
                    relationships_created += created_in_batch
                    safe_logfire_info(f"Created {created_in_batch} similarity relationships in batch")

        safe_logfire_info(f"Created {relationships_created} total similarity relationships")
        return relationships_created

    except Exception as e:
        safe_logfire_error(f"Error creating code similarity graph: {e}")
        return 0


# Enhanced search function for code examples
async def search_code_examples_enhanced(
    db_adapter,
    query: str,
    language: str | None = None,
    source_filter: str | None = None,
    limit: int = 10,
    include_similar: bool = True
) -> list[dict[str, Any]]:
    """
    Enhanced code example search with proper table names and graph relationships.
    """
    try:
        # Generate embedding for query
        query_embedding = await create_embedding(query)
        if not query_embedding:
            safe_logfire_error("Failed to create query embedding")
            return []

        # Build WHERE clause
        where_clauses = [
            "embedding IS NOT NULL",
            "type::is::array(embedding)"
        ]

        if language:
            where_clauses.append(f"metadata.language = '{language}'")

        if source_filter:
            # Sanitize source filter
            source_filter = source_filter.replace('.', '_').replace('/', '_').replace('-', '_')
            where_clauses.append(f"source_id = '{source_filter}'")

        # Main search query with CORRECT table name
        search_query = f"""
            USE NS archon DB main;

            SELECT
                *,
                vector::similarity::cosine(embedding, {json.dumps(query_embedding)}) AS score
            FROM archon_code_examples
            WHERE {' AND '.join(where_clauses)}
            ORDER BY score DESC
            LIMIT {limit};
        """

        success, result = await db_adapter._execute_query(search_query)

        if not success:
            safe_logfire_error(f"Search query failed: {result.get('error', 'Unknown error')}")
            return []

        code_results = result.get('result', [])

        # Expand with similar code if requested
        if include_similar and code_results:
            for code in code_results[:5]:  # Only expand top 5 results
                try:
                    # Get related information
                    expand_query = f"""
                        USE NS archon DB main;

                        SELECT
                            ->similar_code->archon_code_examples AS similar,
                            <-contains_code<-sources AS source
                        FROM {code['id']};
                    """

                    success, expand_result = await db_adapter._execute_query(expand_query)

                    if success and expand_result.get('result'):
                        expanded_data = expand_result['result'][0] if expand_result['result'] else {}
                        code['similar_examples'] = expanded_data.get('similar', [])
                        code['source_info'] = expanded_data.get('source', [])

                except Exception as e:
                    safe_logfire_error(f"Error expanding code {code.get('id')}: {e}")

        safe_logfire_info(f"Found {len(code_results)} code examples for query: {query[:50]}...")
        return code_results

    except Exception as e:
        safe_logfire_error(f"Code search failed: {e}")
        return []
