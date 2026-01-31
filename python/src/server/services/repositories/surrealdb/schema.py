"""SurrealDB schema definition and setup."""

from typing import Any

from ....config.logfire_config import get_logger

logger = get_logger(__name__)


async def setup_schema(client: Any):
    """Execute all DEFINE statements to create SurrealDB schema."""
    logger.info("Setting up SurrealDB schema...")

    # Define source table
    await client.query("""
        DEFINE TABLE source SCHEMAFULL;
        DEFINE FIELD source_id ON source TYPE string;
        DEFINE FIELD title ON source TYPE string;
        DEFINE FIELD summary ON source TYPE option<string>;
        DEFINE FIELD source_url ON source TYPE option<string>;
        DEFINE FIELD source_display_name ON source TYPE option<string>;
        DEFINE FIELD total_word_count ON source TYPE option<int> DEFAULT 0;
        DEFINE FIELD metadata ON source TYPE option<object> DEFAULT {};
        DEFINE FIELD created_at ON source TYPE datetime DEFAULT time::now();
        DEFINE FIELD updated_at ON source TYPE datetime DEFAULT time::now();
        DEFINE INDEX source_id_idx ON source COLUMNS source_id UNIQUE;
    """)

    # Define document table with HNSW vector index
    await client.query("""
        DEFINE TABLE document SCHEMAFULL;
        DEFINE FIELD url ON document TYPE string;
        DEFINE FIELD chunk_number ON document TYPE int;
        DEFINE FIELD content ON document TYPE string;
        DEFINE FIELD embedding ON document TYPE option<array<float>>;
        DEFINE FIELD embedding_dimension ON document TYPE option<int>;
        DEFINE FIELD embedding_model ON document TYPE option<string>;
        DEFINE FIELD llm_chat_model ON document TYPE option<string>;
        DEFINE FIELD metadata ON document TYPE option<object> DEFAULT {};
        DEFINE FIELD source_id ON document TYPE string;
        DEFINE FIELD created_at ON document TYPE datetime DEFAULT time::now();
        DEFINE FIELD updated_at ON document TYPE datetime DEFAULT time::now();
        DEFINE INDEX document_url_idx ON document COLUMNS url;
        DEFINE INDEX document_source_idx ON document COLUMNS source_id;
        DEFINE INDEX document_embedding_hnsw ON document FIELDS embedding HNSW DIMENSION 1536 DISTANCE COSINE;
    """)

    # Define code_example table with HNSW vector index
    await client.query("""
        DEFINE TABLE code_example SCHEMAFULL;
        DEFINE FIELD url ON code_example TYPE string;
        DEFINE FIELD chunk_number ON code_example TYPE int;
        DEFINE FIELD content ON code_example TYPE string;
        DEFINE FIELD summary ON code_example TYPE option<string>;
        DEFINE FIELD language ON code_example TYPE option<string>;
        DEFINE FIELD embedding ON code_example TYPE option<array<float>>;
        DEFINE FIELD embedding_dimension ON code_example TYPE option<int>;
        DEFINE FIELD embedding_model ON code_example TYPE option<string>;
        DEFINE FIELD llm_chat_model ON code_example TYPE option<string>;
        DEFINE FIELD metadata ON code_example TYPE option<object> DEFAULT {};
        DEFINE FIELD source_id ON code_example TYPE string;
        DEFINE FIELD created_at ON code_example TYPE datetime DEFAULT time::now();
        DEFINE INDEX code_example_url_idx ON code_example COLUMNS url;
        DEFINE INDEX code_example_source_idx ON code_example COLUMNS source_id;
        DEFINE INDEX code_example_embedding_hnsw ON code_example FIELDS embedding HNSW DIMENSION 1536 DISTANCE COSINE;
    """)

    # Define project table
    await client.query("""
        DEFINE TABLE project SCHEMAFULL;
        DEFINE FIELD title ON project TYPE string;
        DEFINE FIELD description ON project TYPE option<string>;
        DEFINE FIELD github_repo ON project TYPE option<string>;
        DEFINE FIELD pinned ON project TYPE bool DEFAULT false;
        DEFINE FIELD docs ON project TYPE option<object> DEFAULT {};
        DEFINE FIELD features ON project TYPE option<array> DEFAULT [];
        DEFINE FIELD data ON project TYPE option<object> DEFAULT {};
        DEFINE FIELD prd ON project TYPE option<string>;
        DEFINE FIELD created_at ON project TYPE datetime DEFAULT time::now();
        DEFINE FIELD updated_at ON project TYPE datetime DEFAULT time::now();
    """)

    # Define task table
    await client.query("""
        DEFINE TABLE task SCHEMAFULL;
        DEFINE FIELD project_id ON task TYPE string;
        DEFINE FIELD parent_task_id ON task TYPE option<string>;
        DEFINE FIELD title ON task TYPE string;
        DEFINE FIELD description ON task TYPE option<string>;
        DEFINE FIELD status ON task TYPE string DEFAULT "todo";
        DEFINE FIELD assignee ON task TYPE option<string>;
        DEFINE FIELD task_order ON task TYPE option<int>;
        DEFINE FIELD priority ON task TYPE option<string>;
        DEFINE FIELD feature ON task TYPE option<string>;
        DEFINE FIELD sources ON task TYPE option<array> DEFAULT [];
        DEFINE FIELD code_examples ON task TYPE option<array> DEFAULT [];
        DEFINE FIELD archived ON task TYPE bool DEFAULT false;
        DEFINE FIELD archived_at ON task TYPE option<datetime>;
        DEFINE FIELD archived_by ON task TYPE option<string>;
        DEFINE FIELD created_at ON task TYPE datetime DEFAULT time::now();
        DEFINE FIELD updated_at ON task TYPE datetime DEFAULT time::now();
        DEFINE INDEX task_project_idx ON task COLUMNS project_id;
        DEFINE INDEX task_status_idx ON task COLUMNS status;
    """)

    # Define setting table
    await client.query("""
        DEFINE TABLE setting SCHEMAFULL;
        DEFINE FIELD key ON setting TYPE string;
        DEFINE FIELD value ON setting TYPE option<string>;
        DEFINE FIELD encrypted_value ON setting TYPE option<string>;
        DEFINE FIELD is_encrypted ON setting TYPE bool DEFAULT false;
        DEFINE FIELD category ON setting TYPE option<string>;
        DEFINE FIELD description ON setting TYPE option<string>;
        DEFINE FIELD updated_at ON setting TYPE datetime DEFAULT time::now();
        DEFINE INDEX setting_key_idx ON setting COLUMNS key UNIQUE;
    """)

    # Define graph relations
    await client.query("""
        DEFINE TABLE links_to SCHEMAFULL TYPE RELATION FROM project TO source;
        DEFINE FIELD link_type ON links_to TYPE option<string>;
        DEFINE FIELD created_at ON links_to TYPE datetime DEFAULT time::now();
    """)

    await client.query("""
        DEFINE TABLE similar_to SCHEMAFULL TYPE RELATION FROM document TO document;
        DEFINE FIELD similarity_score ON similar_to TYPE option<float>;
        DEFINE FIELD created_at ON similar_to TYPE datetime DEFAULT time::now();
    """)

    await client.query("""
        DEFINE TABLE references SCHEMAFULL TYPE RELATION FROM document TO document;
        DEFINE FIELD reference_type ON references TYPE option<string>;
        DEFINE FIELD created_at ON references TYPE datetime DEFAULT time::now();
    """)

    await client.query("""
        DEFINE TABLE depends_on SCHEMAFULL TYPE RELATION FROM task TO task;
        DEFINE FIELD dependency_type ON depends_on TYPE option<string>;
        DEFINE FIELD created_at ON depends_on TYPE datetime DEFAULT time::now();
    """)

    logger.info("SurrealDB schema setup complete")
