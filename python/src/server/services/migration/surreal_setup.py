"""
SurrealDB Setup Script for Archon-Surreal

This script initializes the SurrealDB database with the required schema
for the Archon knowledge management system with GraphRAG support.
"""

import asyncio
import os
import sys
from pathlib import Path

from surrealdb import AsyncSurreal, Surreal

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

from src.server.config.logfire_config import get_logger

logger = get_logger(__name__)


async def setup_surreal_schema():
    """Set up the complete SurrealDB schema for Archon."""

    # Get connection details from environment
    surreal_url = os.getenv("SURREALDB_URL", "ws://localhost:8000/rpc")
    namespace = os.getenv("SURREALDB_NAMESPACE", "archon")
    database = os.getenv("SURREALDB_DATABASE", "knowledge")
    username = os.getenv("SURREALDB_USER", "root")
    password = os.getenv("SURREALDB_PASS", "root")

    logger.info(f"Connecting to SurrealDB at {surreal_url}")

    # Connect to SurrealDB
    if "surreal.cloud" in surreal_url:
        client = AsyncSurreal(surreal_url)
    else:
        client = Surreal(surreal_url)

    try:
        await client.connect()
        await client.signin({"user": username, "pass": password})
        await client.use(namespace, database)

        logger.info(f"Connected to SurrealDB namespace: {namespace}, database: {database}")

        # Check if schema file exists
        schema_file = Path("/app/migration/surrealdb_complete_setup.surql")
        if not schema_file.exists():
            schema_file = Path("migration/surrealdb_complete_setup.surql")

        if schema_file.exists():
            logger.info(f"Loading schema from {schema_file}")
            with open(schema_file) as f:
                schema_content = f.read()

            # Execute the schema
            await client.query(schema_content)
            logger.info("Schema loaded successfully from file")
        else:
            logger.info("Schema file not found, creating inline schema")
            await create_inline_schema(client)

        # Verify tables were created
        result = await client.query("INFO FOR DB")
        logger.info(f"Database info: {result}")

        # Create initial indices
        await create_indices(client)

        logger.info("SurrealDB schema setup completed successfully!")

    except Exception as e:
        logger.error(f"Failed to setup SurrealDB schema: {e}")
        raise
    finally:
        await client.close()


async def create_inline_schema(client):
    """Create the schema inline if file is not available."""

    schema_queries = [
        # Sources table
        """
        DEFINE TABLE source SCHEMAFULL
          PERMISSIONS
            FOR select WHERE true
            FOR create, update, delete WHERE true
        """,

        """
        DEFINE FIELD source_id ON source TYPE string;
        DEFINE FIELD title ON source TYPE string;
        DEFINE FIELD summary ON source TYPE option<string>;
        DEFINE FIELD total_word_count ON source TYPE number DEFAULT 0;
        DEFINE FIELD knowledge_type ON source TYPE string DEFAULT 'documentation';
        DEFINE FIELD tags ON source TYPE array<string>;
        DEFINE FIELD metadata ON source TYPE object;
        DEFINE FIELD created_at ON source VALUE time::now() READONLY;
        DEFINE FIELD updated_at ON source VALUE time::now();
        """,

        # Documents table with embeddings
        """
        DEFINE TABLE document SCHEMAFULL
          PERMISSIONS
            FOR select WHERE true
            FOR create, update, delete WHERE true
        """,

        """
        DEFINE FIELD url ON document TYPE string;
        DEFINE FIELD chunk_number ON document TYPE number DEFAULT 0;
        DEFINE FIELD content ON document TYPE string;
        DEFINE FIELD embedding ON document TYPE array<float>;
        DEFINE FIELD metadata ON document TYPE object;
        DEFINE FIELD source ON document TYPE option<record<source>>;
        DEFINE FIELD created_at ON document VALUE time::now() READONLY;
        DEFINE FIELD updated_at ON document VALUE time::now();
        """,

        # Code examples table
        """
        DEFINE TABLE code_example SCHEMAFULL
          PERMISSIONS
            FOR select WHERE true
            FOR create, update, delete WHERE true
        """,

        """
        DEFINE FIELD url ON code_example TYPE string;
        DEFINE FIELD chunk_number ON code_example TYPE number DEFAULT 0;
        DEFINE FIELD content ON code_example TYPE string;
        DEFINE FIELD summary ON code_example TYPE option<string>;
        DEFINE FIELD language ON code_example TYPE option<string>;
        DEFINE FIELD embedding ON code_example TYPE array<float>;
        DEFINE FIELD metadata ON code_example TYPE object;
        DEFINE FIELD source ON code_example TYPE option<record<source>>;
        DEFINE FIELD created_at ON code_example VALUE time::now() READONLY;
        """,

        # Projects table
        """
        DEFINE TABLE project SCHEMAFULL
          PERMISSIONS
            FOR select WHERE true
            FOR create, update, delete WHERE true
        """,

        """
        DEFINE FIELD title ON project TYPE string;
        DEFINE FIELD description ON project TYPE option<string>;
        DEFINE FIELD github_repo ON project TYPE option<string>;
        DEFINE FIELD prd ON project TYPE option<object>;
        DEFINE FIELD metadata ON project TYPE object;
        DEFINE FIELD created_at ON project VALUE time::now() READONLY;
        DEFINE FIELD updated_at ON project VALUE time::now();
        """,

        # Tasks table
        """
        DEFINE TABLE task SCHEMAFULL
          PERMISSIONS
            FOR select WHERE true
            FOR create, update, delete WHERE true
        """,

        """
        DEFINE FIELD project ON task TYPE record<project>;
        DEFINE FIELD title ON task TYPE string;
        DEFINE FIELD description ON task TYPE option<string>;
        DEFINE FIELD status ON task TYPE string DEFAULT 'todo';
        DEFINE FIELD assignee ON task TYPE string DEFAULT 'User';
        DEFINE FIELD task_order ON task TYPE number DEFAULT 0;
        DEFINE FIELD feature ON task TYPE option<string>;
        DEFINE FIELD sources ON task TYPE array<object>;
        DEFINE FIELD code_examples ON task TYPE array<object>;
        DEFINE FIELD created_at ON task VALUE time::now() READONLY;
        DEFINE FIELD updated_at ON task VALUE time::now();
        """,

        # Relationship tables for GraphRAG
        """
        DEFINE TABLE similar_to TYPE RELATION
          IN record OUT record
          PERMISSIONS
            FOR select WHERE true
            FOR create, update, delete WHERE true
        """,

        """
        DEFINE FIELD similarity_score ON similar_to TYPE float;
        DEFINE FIELD similarity_type ON similar_to TYPE string;
        DEFINE FIELD created_at ON similar_to VALUE time::now() READONLY;
        """,

        """
        DEFINE TABLE references TYPE RELATION
          IN document OUT document
          PERMISSIONS
            FOR select WHERE true
            FOR create, update, delete WHERE true
        """,

        """
        DEFINE FIELD reference_type ON references TYPE string;
        DEFINE FIELD confidence ON references TYPE float DEFAULT 1.0;
        DEFINE FIELD created_at ON references VALUE time::now() READONLY;
        """,

        """
        DEFINE TABLE depends_on TYPE RELATION
          IN task OUT task
          PERMISSIONS
            FOR select WHERE true
            FOR create, update, delete WHERE true
        """,

        """
        DEFINE FIELD dependency_type ON depends_on TYPE string DEFAULT 'blocks';
        DEFINE FIELD created_at ON depends_on VALUE time::now() READONLY;
        """,

        # Community detection support
        """
        DEFINE TABLE community SCHEMALESS
          PERMISSIONS
            FOR select WHERE true
            FOR create, update, delete WHERE true
        """,

        """
        DEFINE TABLE belongs_to TYPE RELATION
          IN record OUT community
          PERMISSIONS
            FOR select WHERE true
            FOR create, update, delete WHERE true
        """,

        """
        DEFINE FIELD membership_strength ON belongs_to TYPE float DEFAULT 1.0;
        DEFINE FIELD created_at ON belongs_to VALUE time::now() READONLY;
        """
    ]

    for query in schema_queries:
        try:
            await client.query(query)
            logger.info(f"Executed: {query[:50]}...")
        except Exception as e:
            logger.warning(f"Query failed (may already exist): {e}")

    logger.info("Inline schema created successfully")


async def create_indices(client):
    """Create performance indices."""

    indices = [
        "DEFINE INDEX idx_source_id ON source FIELDS source_id UNIQUE",
        "DEFINE INDEX idx_source_type ON source FIELDS knowledge_type",
        "DEFINE INDEX idx_document_url ON document FIELDS url",
        "DEFINE INDEX idx_document_source ON document FIELDS source",
        "DEFINE INDEX idx_code_example_url ON code_example FIELDS url",
        "DEFINE INDEX idx_code_example_language ON code_example FIELDS language",
        "DEFINE INDEX idx_project_title ON project FIELDS title",
        "DEFINE INDEX idx_task_project ON task FIELDS project",
        "DEFINE INDEX idx_task_status ON task FIELDS status",
    ]

    for index in indices:
        try:
            await client.query(index)
            logger.info(f"Created index: {index}")
        except Exception as e:
            logger.warning(f"Index may already exist: {e}")


async def verify_setup(client):
    """Verify the setup was successful."""

    # Test creating a sample document
    test_doc = {
        "url": "https://test.example.com",
        "content": "Test document for verification",
        "embedding": [0.1] * 1536,
        "metadata": {"test": True}
    }

    result = await client.create("document", test_doc)
    logger.info(f"Test document created: {result}")

    # Clean up test document
    if result and "id" in result:
        await client.delete(result["id"])
        logger.info("Test document cleaned up")


if __name__ == "__main__":
    # Run the setup
    asyncio.run(setup_surreal_schema())
