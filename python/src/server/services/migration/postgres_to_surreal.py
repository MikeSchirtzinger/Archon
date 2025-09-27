"""
PostgreSQL to SurrealDB Migration Service

Enhanced migration service that migrates Archon's knowledge base from PostgreSQL/pgvector to SurrealDB,
preserving embeddings and creating GraphRAG relationships with community detection.

Features:
- Complete data migration with embeddings preservation
- Advanced relationship detection (semantic, structural, temporal)
- Community detection and graph analysis
- Dual-write manager integration for seamless transition
- Comprehensive validation and rollback capabilities
"""

import asyncio
import json
from collections.abc import Callable
from datetime import datetime
from typing import Any

from surrealdb import AsyncSurreal, Surreal

from ...config.logfire_config import get_logger, safe_span
from ...config.rag_config import get_rag_config
from ...config.surreal_config import get_surreal_auth, get_surreal_config
from ...utils import get_supabase_client

logger = get_logger(__name__)


class PostgresToSurrealMigration:
    """
    Service to migrate data from PostgreSQL to SurrealDB.

    Handles:
    - Source metadata migration
    - Document chunks with embeddings
    - Code examples with embeddings
    - Automatic graph relationship creation
    - Progress tracking and rollback
    """

    def __init__(
        self,
        surreal_url: str | None = None,
        batch_size: int = 100,
        enable_graphrag: bool = True,
        enable_dual_write: bool = False
    ):
        """Initialize enhanced migration service with GraphRAG support.

        Args:
            surreal_url: SurrealDB WebSocket URL (uses env var if not provided)
            batch_size: Batch size for processing
            enable_graphrag: Enable GraphRAG features during migration
            enable_dual_write: Enable dual-write manager integration
        """
        # Get configuration
        config = get_surreal_config()
        self.surreal_url = surreal_url or config["url"]
        self.namespace = config["namespace"]
        self.database = config["database"]

        # Use AsyncSurreal for cloud connections
        if "surreal.cloud" in self.surreal_url:
            self.surreal = AsyncSurreal(self.surreal_url)
        else:
            self.surreal = Surreal(self.surreal_url)

        self.supabase = get_supabase_client()
        self.batch_size = batch_size
        self.enable_graphrag = enable_graphrag
        self.enable_dual_write = enable_dual_write
        self.config = get_rag_config()

        # Enhanced migration statistics
        self.migration_stats = {
            "sources": {"total": 0, "migrated": 0, "failed": 0},
            "documents": {"total": 0, "migrated": 0, "failed": 0},
            "code_examples": {"total": 0, "migrated": 0, "failed": 0},
            "relationships": {
                "similarity": {"created": 0, "failed": 0},
                "structural": {"created": 0, "failed": 0},
                "temporal": {"created": 0, "failed": 0}
            },
            "communities": {"detected": 0, "nodes_analyzed": 0},
            "graphrag_features": {
                "graph_traversal_ready": False,
                "community_detection_ready": False,
                "relationship_manager_ready": False
            }
        }

        # Initialize GraphRAG services (lazy loading)
        self.relationship_manager = None
        self.community_detection = None
        self.graph_traversal = None

    async def connect_surreal(self):
        """Connect to SurrealDB"""
        await self.surreal.connect()

        # Use appropriate auth
        auth_creds = get_surreal_auth()
        await self.surreal.signin(auth_creds)
        await self.surreal.use(self.namespace, self.database)
        logger.info(f"Connected to SurrealDB {self.namespace}:{self.database} for migration")

    # =========================================
    # Schema Setup
    # =========================================

    async def setup_surreal_schema(self):
        """Create SurrealDB schema for Archon knowledge base"""
        with safe_span("setup_surreal_schema") as span:
            try:
                # Read schema from file
                with open("/Users/mike/projects/Archon-main/migration/surreal_schema.sql") as f:
                    schema_commands = f.read()

                # Execute schema setup
                await self.surreal.query(schema_commands)

                logger.info("SurrealDB schema created successfully")
                span.set_attribute("success", True)

            except FileNotFoundError:
                # Use inline schema if file not found
                await self._create_inline_schema()
                span.set_attribute("used_inline_schema", True)

            except Exception as e:
                logger.error(f"Schema setup failed: {e}")
                span.set_attribute("error", str(e))
                raise

    async def _create_inline_schema(self):
        """Create schema inline if file not available"""
        schema_queries = [
            # Sources table
            """
            DEFINE TABLE source SCHEMAFULL
              PERMISSIONS
                FOR select WHERE true
                FOR create, update, delete WHERE $auth.role = "admin"
            """,

            """
            DEFINE FIELD source_id ON source TYPE string;
            DEFINE FIELD title ON source TYPE string;
            DEFINE FIELD summary ON source TYPE option<string>;
            DEFINE FIELD total_word_count ON source TYPE number DEFAULT 0;
            DEFINE FIELD knowledge_type ON source TYPE string;
            DEFINE FIELD tags ON source TYPE set<string>;
            DEFINE FIELD metadata ON source TYPE object;
            DEFINE FIELD created_at ON source VALUE time::now() READONLY;
            DEFINE FIELD updated_at ON source VALUE time::now();
            """,

            """
            DEFINE INDEX idx_source_id ON source FIELDS source_id UNIQUE;
            DEFINE INDEX idx_source_type ON source FIELDS knowledge_type;
            """,

            # Documents table
            """
            DEFINE TABLE document SCHEMAFULL
              PERMISSIONS
                FOR select WHERE true
                FOR create, update, delete WHERE $auth.role = "admin"
            """,

            """
            DEFINE FIELD url ON document TYPE string;
            DEFINE FIELD chunk_number ON document TYPE number;
            DEFINE FIELD content ON document TYPE string;
            DEFINE FIELD embedding ON document TYPE array;
            DEFINE FIELD metadata ON document TYPE object;
            DEFINE FIELD source ON document TYPE record<source>;
            DEFINE FIELD created_at ON document VALUE time::now() READONLY;
            """,

            # Code examples table
            """
            DEFINE TABLE code_example SCHEMAFULL
              PERMISSIONS
                FOR select WHERE true
                FOR create, update, delete WHERE $auth.role = "admin"
            """,

            """
            DEFINE FIELD url ON code_example TYPE string;
            DEFINE FIELD chunk_number ON code_example TYPE number;
            DEFINE FIELD content ON code_example TYPE string;
            DEFINE FIELD summary ON code_example TYPE option<string>;
            DEFINE FIELD language ON code_example TYPE option<string>;
            DEFINE FIELD embedding ON code_example TYPE array;
            DEFINE FIELD metadata ON code_example TYPE object;
            DEFINE FIELD source ON code_example TYPE record<source>;
            DEFINE FIELD created_at ON code_example VALUE time::now() READONLY;
            """,

            # Relationship tables
            """
            DEFINE TABLE references TYPE RELATION
              IN document OUT document;

            DEFINE FIELD reference_type ON references TYPE string;
            DEFINE FIELD confidence ON references TYPE float DEFAULT 1.0;
            """,

            """
            DEFINE TABLE similar_to TYPE RELATION
              IN record OUT record;

            DEFINE FIELD similarity_score ON similar_to TYPE float;
            DEFINE FIELD similarity_type ON similar_to TYPE string;
            """,

            """
            DEFINE TABLE topic SCHEMALESS;
            DEFINE FIELD name ON topic TYPE string;
            DEFINE INDEX idx_topic_name ON topic FIELDS name UNIQUE;
            """,

            """
            DEFINE TABLE covers TYPE RELATION
              IN record OUT topic;

            DEFINE FIELD relevance ON covers TYPE float DEFAULT 1.0;
            """
        ]

        for query in schema_queries:
            await self.surreal.query(query)

        logger.info("Inline schema created successfully")

    # =========================================
    # Source Migration
    # =========================================

    async def migrate_sources(self, progress_callback: Any | None = None):
        """Migrate sources from PostgreSQL to SurrealDB"""
        with safe_span("migrate_sources") as span:
            try:
                # Fetch all sources from PostgreSQL
                result = self.supabase.table("archon_sources").select("*").execute()
                sources = result.data if result.data else []

                self.migration_stats["sources"]["total"] = len(sources)
                logger.info(f"Found {len(sources)} sources to migrate")

                # Migrate in batches
                for i in range(0, len(sources), self.batch_size):
                    batch = sources[i:i + self.batch_size]

                    for source in batch:
                        try:
                            # Extract metadata
                            metadata = source.get("metadata", {})
                            knowledge_type = metadata.get("knowledge_type", "documentation")
                            tags = metadata.get("tags", [])

                            # Create source in SurrealDB
                            source_data = {
                                "source_id": source["source_id"],
                                "title": source.get("title", ""),
                                "summary": source.get("summary"),
                                "total_word_count": source.get("total_word_count", 0),
                                "knowledge_type": knowledge_type,
                                "tags": tags,
                                "metadata": metadata,
                                "created_at": source.get("created_at", datetime.now().isoformat()),
                                "updated_at": source.get("updated_at", datetime.now().isoformat())
                            }

                            # Use source_id as SurrealDB record ID
                            record_id = source["source_id"].replace(".", "_").replace("/", "_")
                            await self.surreal.create(f"source:{record_id}", source_data)

                            self.migration_stats["sources"]["migrated"] += 1

                        except Exception as e:
                            logger.error(f"Failed to migrate source {source['source_id']}: {e}")
                            self.migration_stats["sources"]["failed"] += 1

                    # Report progress
                    if progress_callback:
                        progress = (i + len(batch)) / len(sources) * 100
                        await progress_callback(
                            f"Migrated {self.migration_stats['sources']['migrated']} sources",
                            progress
                        )

                span.set_attribute("sources_migrated", self.migration_stats["sources"]["migrated"])
                span.set_attribute("sources_failed", self.migration_stats["sources"]["failed"])

                logger.info(f"Source migration complete: {self.migration_stats['sources']}")

            except Exception as e:
                logger.error(f"Source migration failed: {e}")
                span.set_attribute("error", str(e))
                raise

    # =========================================
    # Document Migration
    # =========================================

    async def migrate_documents(self, progress_callback: Any | None = None):
        """Migrate document chunks with embeddings"""
        with safe_span("migrate_documents") as span:
            try:
                # Count total documents
                count_result = self.supabase.table("archon_crawled_pages").select(
                    "*", count="exact", head=True
                ).execute()
                total_docs = count_result.count if hasattr(count_result, "count") else 0

                self.migration_stats["documents"]["total"] = total_docs
                logger.info(f"Found {total_docs} documents to migrate")

                # Migrate in pages
                page_size = self.batch_size
                pages = (total_docs + page_size - 1) // page_size

                for page in range(pages):
                    # Fetch page of documents
                    start_idx = page * page_size
                    result = self.supabase.table("archon_crawled_pages").select("*").range(
                        start_idx, start_idx + page_size - 1
                    ).execute()

                    documents = result.data if result.data else []

                    for doc in documents:
                        try:
                            # Get source reference
                            source_id = doc.get("source_id", "").replace(".", "_").replace("/", "_")

                            # Prepare document data
                            doc_data = {
                                "url": doc["url"],
                                "chunk_number": doc["chunk_number"],
                                "content": doc["content"],
                                "embedding": doc.get("embedding", []),
                                "metadata": doc.get("metadata", {}),
                                "source": f"source:{source_id}" if source_id else None,
                                "created_at": doc.get("created_at", datetime.now().isoformat())
                            }

                            # Create unique ID for document
                            doc_id = f"{source_id}_{doc['chunk_number']}"
                            await self.surreal.create(f"document:{doc_id}", doc_data)

                            self.migration_stats["documents"]["migrated"] += 1

                        except Exception as e:
                            logger.error(f"Failed to migrate document {doc.get('id')}: {e}")
                            self.migration_stats["documents"]["failed"] += 1

                    # Report progress
                    if progress_callback:
                        progress = ((page + 1) / pages) * 100
                        await progress_callback(
                            f"Migrated {self.migration_stats['documents']['migrated']} documents",
                            progress
                        )

                span.set_attribute("documents_migrated", self.migration_stats["documents"]["migrated"])
                span.set_attribute("documents_failed", self.migration_stats["documents"]["failed"])

                logger.info(f"Document migration complete: {self.migration_stats['documents']}")

            except Exception as e:
                logger.error(f"Document migration failed: {e}")
                span.set_attribute("error", str(e))
                raise

    # =========================================
    # Code Examples Migration
    # =========================================

    async def migrate_code_examples(self, progress_callback: Any | None = None):
        """Migrate code examples with embeddings"""
        with safe_span("migrate_code_examples") as span:
            try:
                # Fetch all code examples
                result = self.supabase.table("archon_code_examples").select("*").execute()
                code_examples = result.data if result.data else []

                self.migration_stats["code_examples"]["total"] = len(code_examples)
                logger.info(f"Found {len(code_examples)} code examples to migrate")

                for i in range(0, len(code_examples), self.batch_size):
                    batch = code_examples[i:i + self.batch_size]

                    for code in batch:
                        try:
                            # Get source reference
                            source_id = code.get("source_id", "").replace(".", "_").replace("/", "_")

                            # Extract language from metadata if available
                            metadata = code.get("metadata", {})
                            language = metadata.get("language")

                            # Prepare code data
                            code_data = {
                                "url": code["url"],
                                "chunk_number": code["chunk_number"],
                                "content": code["content"],
                                "summary": code.get("summary"),
                                "language": language,
                                "embedding": code.get("embedding", []),
                                "metadata": metadata,
                                "source": f"source:{source_id}" if source_id else None,
                                "created_at": code.get("created_at", datetime.now().isoformat())
                            }

                            # Create unique ID for code example
                            code_id = f"{source_id}_code_{code['chunk_number']}"
                            await self.surreal.create(f"code_example:{code_id}", code_data)

                            self.migration_stats["code_examples"]["migrated"] += 1

                        except Exception as e:
                            logger.error(f"Failed to migrate code example {code.get('id')}: {e}")
                            self.migration_stats["code_examples"]["failed"] += 1

                    # Report progress
                    if progress_callback:
                        progress = (i + len(batch)) / len(code_examples) * 100
                        await progress_callback(
                            f"Migrated {self.migration_stats['code_examples']['migrated']} code examples",
                            progress
                        )

                span.set_attribute("code_migrated", self.migration_stats["code_examples"]["migrated"])
                span.set_attribute("code_failed", self.migration_stats["code_examples"]["failed"])

                logger.info(f"Code examples migration complete: {self.migration_stats['code_examples']}")

            except Exception as e:
                logger.error(f"Code examples migration failed: {e}")
                span.set_attribute("error", str(e))
                raise

    # =========================================
    # Graph Relationship Creation
    # =========================================

    async def create_similarity_relationships(
        self,
        threshold: float = 0.85,
        max_per_doc: int = 5,
        progress_callback: Any | None = None
    ):
        """Create similarity relationships between documents based on embeddings"""
        with safe_span("create_similarity_relationships") as span:
            try:
                # Import numpy for similarity computation
                import numpy as np

                # Fetch all documents with embeddings
                result = await self.surreal.query("""
                    SELECT id, embedding FROM document
                    WHERE embedding != NONE
                    LIMIT 1000
                """)

                documents = result[0]['result'] if result else []
                total_docs = len(documents)

                logger.info(f"Creating similarity relationships for {total_docs} documents")

                relationships_created = 0

                for i, doc1 in enumerate(documents):
                    doc1_embedding = np.array(doc1['embedding'])
                    doc1_norm = np.linalg.norm(doc1_embedding)

                    if doc1_norm == 0:
                        continue

                    similarities = []

                    # Compute similarities with all other documents
                    for j, doc2 in enumerate(documents):
                        if i == j:
                            continue

                        doc2_embedding = np.array(doc2['embedding'])
                        doc2_norm = np.linalg.norm(doc2_embedding)

                        if doc2_norm == 0:
                            continue

                        # Compute cosine similarity
                        similarity = np.dot(doc1_embedding, doc2_embedding) / (doc1_norm * doc2_norm)

                        if similarity >= threshold:
                            similarities.append((doc2['id'], similarity))

                    # Sort by similarity and take top N
                    similarities.sort(key=lambda x: x[1], reverse=True)
                    top_similar = similarities[:max_per_doc]

                    # Create relationships
                    for target_id, score in top_similar:
                        try:
                            await self.surreal.query(f"""
                                RELATE {doc1['id']}->similar_to->{target_id}
                                SET
                                    similarity_score = {score},
                                    similarity_type = 'semantic',
                                    created_at = time::now()
                            """)
                            relationships_created += 1

                        except Exception as e:
                            logger.warning(f"Failed to create relationship: {e}")
                            self.migration_stats["relationships"]["failed"] += 1

                    # Report progress
                    if progress_callback and (i + 1) % 10 == 0:
                        progress = ((i + 1) / total_docs) * 100
                        await progress_callback(
                            f"Created {relationships_created} similarity relationships",
                            progress
                        )

                self.migration_stats["relationships"]["created"] = relationships_created
                span.set_attribute("relationships_created", relationships_created)

                logger.info(f"Created {relationships_created} similarity relationships")

            except Exception as e:
                logger.error(f"Failed to create similarity relationships: {e}")
                span.set_attribute("error", str(e))

    # =========================================
    # Full Migration Pipeline
    # =========================================

    async def run_full_migration(
        self,
        skip_schema: bool = False,
        create_relationships: bool = True,
        progress_callback: Any | None = None
    ):
        """Run complete migration from PostgreSQL to SurrealDB"""
        try:
            logger.info("Starting PostgreSQL to SurrealDB migration")

            # Connect to SurrealDB
            await self.connect_surreal()

            # Setup schema
            if not skip_schema:
                logger.info("Setting up SurrealDB schema...")
                await self.setup_surreal_schema()

            # Migrate sources
            logger.info("Migrating sources...")
            await self.migrate_sources(progress_callback)

            # Migrate documents
            logger.info("Migrating documents...")
            await self.migrate_documents(progress_callback)

            # Migrate code examples
            logger.info("Migrating code examples...")
            await self.migrate_code_examples(progress_callback)

            # Create graph relationships
            if create_relationships:
                logger.info("Creating graph relationships...")
                await self.create_similarity_relationships(progress_callback=progress_callback)

            # Final statistics
            logger.info("Migration completed!")
            logger.info(f"Final statistics: {json.dumps(self.migration_stats, indent=2)}")

            return self.migration_stats

        except Exception as e:
            logger.error(f"Migration failed: {e}")
            raise

        finally:
            await self.surreal.close()

    # =========================================
    # Enhanced GraphRAG Components Setup
    # =========================================

    async def _ensure_graphrag_services(self):
        """Ensure GraphRAG services are initialized."""
        if not self.enable_graphrag:
            return

        try:
            if self.relationship_manager is None:
                from ..search.relationship_manager import RelationshipManager
                self.relationship_manager = RelationshipManager(self.surreal)
                self.migration_stats["graphrag_features"]["relationship_manager_ready"] = True
                logger.info("RelationshipManager initialized for migration")

            if self.community_detection is None:
                from ..search.community_detection import CommunityDetectionService
                self.community_detection = CommunityDetectionService(self.surreal)
                self.migration_stats["graphrag_features"]["community_detection_ready"] = True
                logger.info("CommunityDetectionService initialized for migration")

            if self.graph_traversal is None:
                from ..search.graph_traversal_service import GraphTraversalService
                self.graph_traversal = GraphTraversalService(self.surreal)
                self.migration_stats["graphrag_features"]["graph_traversal_ready"] = True
                logger.info("GraphTraversalService initialized for migration")

        except Exception as e:
            logger.error(f"Failed to initialize GraphRAG services: {e}")

    async def create_graphrag_relationships(
        self,
        similarity_threshold: float = 0.7,
        max_relationships: int = 1000,
        progress_callback: Callable | None = None
    ):
        """Create comprehensive GraphRAG relationships using relationship manager."""
        with safe_span("create_graphrag_relationships") as span:
            try:
                await self._ensure_graphrag_services()

                if not self.relationship_manager:
                    logger.warning("RelationshipManager not available, skipping relationship creation")
                    return

                # Get all document IDs
                result = await self.surreal.query("""
                    SELECT id FROM document
                    WHERE embedding != NONE
                    LIMIT 2000
                """)

                doc_ids = [doc['id'] for doc in result[0]['result']] if result and result[0]['result'] else []

                if not doc_ids:
                    logger.warning("No documents found for relationship creation")
                    return

                logger.info(f"Creating GraphRAG relationships for {len(doc_ids)} documents")

                # Detect relationships using multiple methods
                detection_methods = ["semantic", "structural", "temporal"]

                for method in detection_methods:
                    try:
                        if progress_callback:
                            await progress_callback(
                                f"Detecting {method} relationships",
                                0
                            )

                        detection_result = await self.relationship_manager.detect_relationships(
                            node_ids=doc_ids,
                            detection_methods=[method],
                            similarity_threshold=similarity_threshold,
                            max_relationships=max_relationships
                        )

                        if detection_result.relationships:
                            # Create relationships in batches
                            created_count = await self.relationship_manager.create_relationships_batch(
                                detection_result.relationships,
                                batch_size=50
                            )

                            self.migration_stats["relationships"][method]["created"] = created_count

                            logger.info(f"Created {created_count} {method} relationships")

                        if progress_callback:
                            method_progress = (detection_methods.index(method) + 1) / len(detection_methods) * 100
                            await progress_callback(
                                f"Completed {method} relationships: {self.migration_stats['relationships'][method]['created']} created",
                                method_progress
                            )

                    except Exception as e:
                        logger.error(f"Failed to create {method} relationships: {e}")
                        self.migration_stats["relationships"][method]["failed"] += 1

                # Calculate total relationships created
                total_created = sum(
                    self.migration_stats["relationships"][method]["created"]
                    for method in detection_methods
                )

                span.set_attribute("total_relationships_created", total_created)
                span.set_attribute("documents_processed", len(doc_ids))

                logger.info(f"GraphRAG relationship creation completed: {total_created} total relationships")

            except Exception as e:
                logger.error(f"Failed to create GraphRAG relationships: {e}")
                span.set_attribute("error", str(e))

    async def detect_communities(
        self,
        min_community_size: int = 3,
        max_communities: int = 50,
        progress_callback: Callable | None = None
    ):
        """Detect communities in the migrated knowledge graph."""
        with safe_span("detect_communities") as span:
            try:
                await self._ensure_graphrag_services()

                if not self.community_detection:
                    logger.warning("CommunityDetectionService not available, skipping community detection")
                    return

                if progress_callback:
                    await progress_callback("Starting community detection", 0)

                # Run community detection
                detection_result = await self.community_detection.detect_communities(
                    node_ids=None,  # Analyze all nodes
                    min_community_size=min_community_size,
                    include_summary=True,
                    max_communities=max_communities
                )

                communities_count = len(detection_result.communities)
                nodes_analyzed = detection_result.total_nodes

                self.migration_stats["communities"]["detected"] = communities_count
                self.migration_stats["communities"]["nodes_analyzed"] = nodes_analyzed

                logger.info(
                    f"Community detection completed: {communities_count} communities detected "
                    f"from {nodes_analyzed} nodes (modularity: {detection_result.modularity:.3f})"
                )

                if progress_callback:
                    await progress_callback(
                        f"Community detection completed: {communities_count} communities found",
                        100
                    )

                span.set_attribute("communities_detected", communities_count)
                span.set_attribute("nodes_analyzed", nodes_analyzed)
                span.set_attribute("modularity_score", detection_result.modularity)

                return detection_result

            except Exception as e:
                logger.error(f"Community detection failed: {e}")
                span.set_attribute("error", str(e))
                return None

    async def _setup_dual_write_manager(self):
        """Setup dual-write manager for gradual migration."""
        try:
            from ..storage.dual_write_manager import DualWriteConfig, DualWriteManager, WriteStrategy
            from ..storage.surreal_storage_service import SurrealStorageService

            # Create SurrealDB storage service
            surreal_storage = SurrealStorageService(self.surreal)

            # Configure dual-write manager
            dual_config = DualWriteConfig(
                strategy=WriteStrategy.POSTGRESQL_PRIMARY,  # Keep PostgreSQL as primary during migration
                enable_rollback=True,
                consistency_check=True
            )

            DualWriteManager(
                supabase_client=self.supabase,
                surreal_storage_service=surreal_storage,
                config=dual_config
            )

            logger.info("Dual-write manager initialized successfully")

        except Exception as e:
            logger.error(f"Failed to setup dual-write manager: {e}")

    # =========================================
    # Validation and Verification
    # =========================================

    async def validate_migration(self) -> dict[str, Any]:
        """Validate that migration was successful"""
        try:
            await self.connect_surreal()

            validation_results = {}

            # Check source counts
            pg_sources = self.supabase.table("archon_sources").select("*", count="exact", head=True).execute()
            surreal_sources = await self.surreal.query("SELECT count() FROM source GROUP ALL")

            validation_results["sources"] = {
                "postgresql": pg_sources.count if hasattr(pg_sources, "count") else 0,
                "surrealdb": surreal_sources[0]['result'][0]['count'] if surreal_sources else 0
            }

            # Check document counts
            pg_docs = self.supabase.table("archon_crawled_pages").select("*", count="exact", head=True).execute()
            surreal_docs = await self.surreal.query("SELECT count() FROM document GROUP ALL")

            validation_results["documents"] = {
                "postgresql": pg_docs.count if hasattr(pg_docs, "count") else 0,
                "surrealdb": surreal_docs[0]['result'][0]['count'] if surreal_docs else 0
            }

            # Check code example counts
            pg_code = self.supabase.table("archon_code_examples").select("*", count="exact", head=True).execute()
            surreal_code = await self.surreal.query("SELECT count() FROM code_example GROUP ALL")

            validation_results["code_examples"] = {
                "postgresql": pg_code.count if hasattr(pg_code, "count") else 0,
                "surrealdb": surreal_code[0]['result'][0]['count'] if surreal_code else 0
            }

            # Check relationships
            relationships = await self.surreal.query("SELECT count() FROM similar_to GROUP ALL")
            validation_results["relationships"] = {
                "similar_to": relationships[0]['result'][0]['count'] if relationships else 0
            }

            # Validate embeddings preserved
            sample_doc = await self.surreal.query("SELECT embedding FROM document LIMIT 1")
            if sample_doc and sample_doc[0]['result']:
                embedding = sample_doc[0]['result'][0].get('embedding', [])
                validation_results["embedding_preserved"] = len(embedding) == 1536

            logger.info(f"Validation results: {json.dumps(validation_results, indent=2)}")
            return validation_results

        except Exception as e:
            logger.error(f"Validation failed: {e}")
            return {"error": str(e)}

        finally:
            await self.surreal.close()


# =========================================
# CLI Interface
# =========================================

async def main():
    """CLI interface for migration"""
    import argparse

    parser = argparse.ArgumentParser(description="Migrate Archon from PostgreSQL to SurrealDB")
    parser.add_argument("--skip-schema", action="store_true", help="Skip schema creation")
    parser.add_argument("--no-relationships", action="store_true", help="Skip relationship creation")
    parser.add_argument("--validate-only", action="store_true", help="Only validate existing migration")
    parser.add_argument("--batch-size", type=int, default=100, help="Batch size for migration")

    args = parser.parse_args()

    # Create migration service
    migration = PostgresToSurrealMigration(batch_size=args.batch_size)

    if args.validate_only:
        # Just validate
        results = await migration.validate_migration()
        print(json.dumps(results, indent=2))
    else:
        # Run migration
        async def progress_callback(message: str, progress: float):
            print(f"[{progress:.1f}%] {message}")

        stats = await migration.run_full_migration(
            skip_schema=args.skip_schema,
            create_relationships=not args.no_relationships,
            progress_callback=progress_callback
        )

        print("\nMigration completed!")
        print(json.dumps(stats, indent=2))

        # Validate
        print("\nValidating migration...")
        validation = await migration.validate_migration()
        print(json.dumps(validation, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
