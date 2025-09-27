"""
SurrealDB Storage Service

Handles storage of documents in SurrealDB with GraphRAG support.
Extends BaseStorageService and implements batch operations with proper error handling.
"""

import asyncio
from collections.abc import Callable
from typing import Any, Optional
from urllib.parse import urlparse

from surrealdb import AsyncSurreal, Surreal

from ...config.logfire_config import get_logger, safe_span
from ...config.rag_config import get_rag_config
from ...config.surreal_config import get_surreal_auth, get_surreal_config
from ..credential_service import credential_service
from ..embeddings.embedding_service import create_embeddings_batch
from .base_storage_service import BaseStorageService

logger = get_logger(__name__)


class SurrealStorageService(BaseStorageService):
    """
    Storage service for SurrealDB with GraphRAG capabilities.

    Provides document storage, chunking, embedding generation, and
    relationship management for the GraphRAG implementation.
    """

    def __init__(self, surrealdb_client: Surreal, namespace: str = "archon", database: str = "knowledge"):
        """
        Initialize SurrealDB storage service.

        Args:
            surrealdb_client: Connected SurrealDB client
            namespace: SurrealDB namespace
            database: SurrealDB database name
        """
        # Don't call super().__init__() to avoid supabase client requirement
        self.client = surrealdb_client
        self.namespace = namespace
        self.database = database
        self.config = get_rag_config()

        # Lazy import threading service
        from ...utils import get_utils_threading_service
        self.threading_service = get_utils_threading_service()

    async def ensure_connected(self):
        """Ensure SurrealDB connection is established."""
        try:
            # Test connection with a simple query
            await self.client.query("SELECT VALUE 1 LIMIT 1")
        except Exception as e:
            logger.error(f"SurrealDB connection failed: {e}")
            raise

    async def store_documents(
        self,
        documents: list[dict[str, Any]],
        batch_size: int | None = None,
        progress_callback: Callable | None = None,
        provider: str | None = None,
        create_relationships: bool = True,
        **kwargs
    ) -> dict[str, Any]:
        """
        Store documents in SurrealDB with GraphRAG support.

        Args:
            documents: List of documents to store
            batch_size: Number of documents per batch
            progress_callback: Optional progress reporting callback
            provider: Optional embedding provider override
            create_relationships: Whether to create graph relationships
            **kwargs: Additional storage options

        Returns:
            Storage result with success status and metadata
        """
        with safe_span("surreal_store_documents",
                      total_documents=len(documents),
                      batch_size=batch_size) as span:

            logger.info(f"Storing {len(documents)} documents in SurrealDB")

            try:
                await self.ensure_connected()

                # Load storage settings
                try:
                    rag_settings = await credential_service.get_credentials_by_category("rag_strategy")
                    if batch_size is None:
                        batch_size = int(rag_settings.get("DOCUMENT_STORAGE_BATCH_SIZE", "50"))
                    # delete_batch_size = int(rag_settings.get("DELETE_BATCH_SIZE", "50"))  # Unused variable
                except Exception as e:
                    logger.warning(f"Failed to load storage settings: {e}, using defaults")
                    if batch_size is None:
                        batch_size = 50
                    # delete_batch_size = 50  # Removed unused variable

                # Process documents in batches
                total_processed = 0
                total_batches = (len(documents) + batch_size - 1) // batch_size

                for batch_num, i in enumerate(range(0, len(documents), batch_size), 1):
                    batch_end = min(i + batch_size, len(documents))
                    batch_documents = documents[i:batch_end]

                    # Process batch
                    batch_result = await self._process_document_batch(
                        batch_documents,
                        batch_num,
                        total_batches,
                        provider,
                        progress_callback
                    )

                    total_processed += batch_result.get("processed", 0)

                    # Create relationships if requested
                    if create_relationships and batch_result.get("success", False):
                        await self._create_document_relationships(batch_documents)

                    # Brief pause between batches
                    if i + batch_size < len(documents):
                        await asyncio.sleep(0.1)

                # Final progress report
                if progress_callback and asyncio.iscoroutinefunction(progress_callback):
                    await progress_callback(
                        f"Storage completed: {total_processed} documents stored",
                        100,
                        {"completed": total_processed, "total": len(documents)}
                    )

                span.set_attribute("success", True)
                span.set_attribute("total_processed", total_processed)

                return {
                    "success": True,
                    "total_documents": len(documents),
                    "processed_documents": total_processed,
                    "batch_count": total_batches,
                    "storage_type": "surrealdb"
                }

            except Exception as e:
                logger.error(f"Failed to store documents: {e}")
                span.set_attribute("success", False)
                span.set_attribute("error", str(e))
                raise

    async def _process_document_batch(
        self,
        batch_documents: list[dict[str, Any]],
        batch_num: int,
        total_batches: int,
        provider: str | None,
        progress_callback: Callable | None
    ) -> dict[str, Any]:
        """Process a batch of documents."""
        try:
            # Extract content for embedding generation
            batch_contents = []
            batch_urls = []
            batch_metadatas = []

            for doc in batch_documents:
                batch_contents.append(doc.get("content", ""))
                batch_urls.append(doc.get("url", ""))
                batch_metadatas.append(doc.get("metadata", {}))

            # Report batch start
            if progress_callback and asyncio.iscoroutinefunction(progress_callback):
                current_percentage = int(((batch_num - 1) / total_batches) * 100)
                await progress_callback(
                    f"Processing batch {batch_num}/{total_batches} ({len(batch_documents)} documents)",
                    current_percentage,
                    {
                        "current_batch": batch_num,
                        "total_batches": total_batches,
                        "batch_size": len(batch_documents)
                    }
                )

            # Generate embeddings
            embedding_result = await create_embeddings_batch(batch_contents, provider=provider)

            if embedding_result.has_failures:
                logger.warning(f"Batch {batch_num}: {embedding_result.failure_count} embedding failures")

            # Prepare documents for storage
            storage_documents = []
            for _i, (embedding, content) in enumerate(zip(embedding_result.embeddings, embedding_result.texts_processed, strict=False)):
                # Find original document for this content
                original_doc = None
                for doc in batch_documents:
                    if doc.get("content", "") == content:
                        original_doc = doc
                        break

                if not original_doc:
                    logger.warning("Could not match embedding to original document")
                    continue

                # Extract source_id from URL
                url = original_doc.get("url", "")
                parsed_url = urlparse(url)
                source_id = parsed_url.netloc or parsed_url.path or url

                # Prepare document record
                doc_record = {
                    "url": url,
                    "content": content,
                    "embedding": embedding,
                    "metadata": {
                        "chunk_size": len(content),
                        "source_id": source_id,
                        **original_doc.get("metadata", {})
                    },
                    "source": {
                        "source_id": source_id,
                        "url": url,
                        "knowledge_type": original_doc.get("knowledge_type", "documentation")
                    },
                    "chunk_number": original_doc.get("chunk_number", 0),
                    "created_at": "time::now()",
                    "updated_at": "time::now()"
                }

                storage_documents.append(doc_record)

            # Store documents in SurrealDB
            await self._store_documents_batch(storage_documents, batch_urls)

            # Report batch completion
            if progress_callback and asyncio.iscoroutinefunction(progress_callback):
                completion_percentage = int((batch_num / total_batches) * 100)
                await progress_callback(
                    f"Completed batch {batch_num}/{total_batches} ({len(storage_documents)} documents stored)",
                    completion_percentage,
                    {
                        "completed_batch": batch_num,
                        "total_batches": total_batches,
                        "documents_stored": len(storage_documents)
                    }
                )

            return {
                "success": True,
                "processed": len(storage_documents),
                "embedding_failures": embedding_result.failure_count
            }

        except Exception as e:
            logger.error(f"Failed to process document batch {batch_num}: {e}")
            return {"success": False, "processed": 0, "error": str(e)}

    async def _store_documents_batch(self, documents: list[dict[str, Any]], urls: list[str]):
        """Store a batch of documents in SurrealDB with cleanup."""
        try:
            # First, delete existing documents for these URLs
            if urls:
                unique_urls = list(set(urls))
                for url in unique_urls:
                    await self.client.query(
                        "DELETE document WHERE url = $url",
                        {"url": url}
                    )

            # Insert new documents
            if documents:
                # Use transaction for batch insert
                insert_queries = []
                params = {}

                for i, doc in enumerate(documents):
                    param_prefix = f"doc_{i}"
                    insert_queries.append(f"""
                        CREATE document SET
                            url = ${param_prefix}_url,
                            content = ${param_prefix}_content,
                            embedding = ${param_prefix}_embedding,
                            metadata = ${param_prefix}_metadata,
                            source = ${param_prefix}_source,
                            chunk_number = ${param_prefix}_chunk_number,
                            created_at = time::now(),
                            updated_at = time::now()
                    """)

                    params.update({
                        f"{param_prefix}_url": doc["url"],
                        f"{param_prefix}_content": doc["content"],
                        f"{param_prefix}_embedding": doc["embedding"],
                        f"{param_prefix}_metadata": doc["metadata"],
                        f"{param_prefix}_source": doc["source"],
                        f"{param_prefix}_chunk_number": doc["chunk_number"]
                    })

                # Execute batch insert
                query = ";\n".join(insert_queries)
                await self.client.query(query, params)

                logger.info(f"Successfully stored {len(documents)} documents in SurrealDB")

        except Exception as e:
            logger.error(f"Failed to store document batch: {e}")
            raise

    async def _create_document_relationships(self, documents: list[dict[str, Any]]):
        """Create relationships between stored documents."""
        try:
            # Import relationship manager
            from ..search.relationship_manager import RelationshipManager

            relationship_manager = RelationshipManager(self.client)

            # Get document IDs after storage (simplified - in practice would query for IDs)
            doc_ids = []
            for doc in documents:
                url = doc.get("url", "")
                if url:
                    # Query for the document ID
                    result = await self.client.query(
                        "SELECT id FROM document WHERE url = $url LIMIT 1",
                        {"url": url}
                    )

                    if result and result[0]["result"]:
                        doc_ids.append(result[0]["result"][0]["id"])

            # Detect relationships between documents
            if len(doc_ids) > 1:
                detection_result = await relationship_manager.detect_relationships(
                    node_ids=doc_ids,
                    detection_methods=["semantic", "structural"],
                    similarity_threshold=0.7,
                    max_relationships=50
                )

                # Create detected relationships
                if detection_result.relationships:
                    await relationship_manager.create_relationships_batch(
                        detection_result.relationships,
                        batch_size=20
                    )

                    logger.info(f"Created {len(detection_result.relationships)} relationships")

        except Exception as e:
            logger.error(f"Failed to create document relationships: {e}")
            # Don't raise - relationship creation is optional

    async def process_document(
        self,
        document: dict[str, Any],
        chunk_size: int = 5000,
        **kwargs
    ) -> dict[str, Any]:
        """
        Process a single document with chunking and metadata extraction.

        Args:
            document: Document to process
            chunk_size: Maximum chunk size
            **kwargs: Additional processing options

        Returns:
            Processed document with chunks and metadata
        """
        with safe_span("surreal_process_document",
                      url=document.get("url", "unknown")) as span:

            try:
                content = document.get("content", "")
                url = document.get("url", "")

                if not content:
                    logger.warning(f"No content found for document: {url}")
                    return {"success": False, "error": "No content provided"}

                # Chunk the document
                chunks = await self.smart_chunk_text_async(content, chunk_size)

                if not chunks:
                    logger.warning(f"No chunks created for document: {url}")
                    return {"success": False, "error": "Failed to create chunks"}

                # Extract base metadata
                base_metadata = self.extract_metadata(content, document.get("metadata", {}))

                # Prepare processed chunks
                processed_chunks = []
                for i, chunk in enumerate(chunks):
                    chunk_metadata = self.extract_metadata(chunk, base_metadata)
                    chunk_metadata.update({
                        "chunk_index": i,
                        "total_chunks": len(chunks),
                        "source_url": url
                    })

                    processed_chunks.append({
                        "content": chunk,
                        "metadata": chunk_metadata,
                        "chunk_number": i,
                        "url": url,
                        "knowledge_type": document.get("knowledge_type", "documentation")
                    })

                span.set_attribute("success", True)
                span.set_attribute("chunks_created", len(processed_chunks))

                return {
                    "success": True,
                    "original_document": document,
                    "chunks": processed_chunks,
                    "total_chunks": len(processed_chunks),
                    "processing_metadata": {
                        "chunk_size": chunk_size,
                        "original_length": len(content)
                    }
                }

            except Exception as e:
                logger.error(f"Failed to process document {document.get('url', 'unknown')}: {e}")
                span.set_attribute("success", False)
                span.set_attribute("error", str(e))

                return {
                    "success": False,
                    "error": str(e),
                    "document": document
                }

    async def delete_documents_by_url(self, urls: list[str]) -> dict[str, Any]:
        """
        Delete documents by URL.

        Args:
            urls: List of URLs to delete

        Returns:
            Deletion result
        """
        with safe_span("surreal_delete_documents", url_count=len(urls)):

            try:
                await self.ensure_connected()

                deleted_count = 0

                for url in urls:
                    await self.client.query(
                        "DELETE document WHERE url = $url",
                        {"url": url}
                    )

                    # Count deleted documents (simplified)
                    deleted_count += 1

                logger.info(f"Deleted documents for {deleted_count} URLs from SurrealDB")

                return {
                    "success": True,
                    "deleted_urls": deleted_count,
                    "total_requested": len(urls)
                }

            except Exception as e:
                logger.error(f"Failed to delete documents: {e}")
                raise

    async def get_document_count(self) -> int:
        """Get total document count from SurrealDB."""
        try:
            await self.ensure_connected()

            result = await self.client.query("SELECT VALUE count() FROM document GROUP ALL")

            if result and result[0]["result"]:
                return result[0]["result"][0]

            return 0

        except Exception as e:
            logger.error(f"Failed to get document count: {e}")
            return 0

    async def get_storage_stats(self) -> dict[str, Any]:
        """Get storage statistics."""
        try:
            await self.ensure_connected()

            # Get document count
            doc_count_result = await self.client.query(
                "SELECT VALUE count() FROM document GROUP ALL"
            )
            doc_count = doc_count_result[0]["result"][0] if doc_count_result and doc_count_result[0]["result"] else 0

            # Get unique source count
            source_count_result = await self.client.query(
                "SELECT VALUE array::distinct(source.source_id) FROM document"
            )
            unique_sources = len(source_count_result[0]["result"][0]) if source_count_result and source_count_result[0]["result"] else 0

            # Get relationship count
            rel_count_result = await self.client.query(
                "SELECT VALUE count() FROM (SELECT * FROM references, similar_to, covers, depends_on) GROUP ALL"
            )
            relationship_count = rel_count_result[0]["result"][0] if rel_count_result and rel_count_result[0]["result"] else 0

            return {
                "total_documents": doc_count,
                "unique_sources": unique_sources,
                "total_relationships": relationship_count,
                "storage_type": "surrealdb",
                "namespace": self.namespace,
                "database": self.database
            }

        except Exception as e:
            logger.error(f"Failed to get storage stats: {e}")
            return {
                "total_documents": 0,
                "unique_sources": 0,
                "total_relationships": 0,
                "storage_type": "surrealdb",
                "error": str(e)
            }


# Factory function for creating SurrealDB storage service
async def create_surreal_storage_service(
    url: Optional[str] = None,
    namespace: Optional[str] = None,
    database: Optional[str] = None
) -> SurrealStorageService:
    """
    Create and connect SurrealDB storage service.

    Args:
        url: SurrealDB WebSocket URL (uses env var if not provided)
        namespace: SurrealDB namespace (uses env var if not provided)
        database: SurrealDB database (uses env var if not provided)

    Returns:
        Connected SurrealStorageService instance
    """
    # Get configuration
    config = get_surreal_config()
    url = url or config["url"]
    namespace = namespace or config["namespace"]
    database = database or config["database"]
    
    # Use AsyncSurreal for cloud connections
    if "surreal.cloud" in url:
        client = AsyncSurreal(url)
    else:
        client = Surreal(url)
        
    await client.connect()
    
    # Use appropriate auth
    auth_creds = get_surreal_auth()
    await client.signin(auth_creds)
    await client.use(namespace, database)

    return SurrealStorageService(client, namespace, database)
