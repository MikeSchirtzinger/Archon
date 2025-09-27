-- =====================================================
-- Archon Complete SurrealDB Schema Setup
-- =====================================================
-- This script translates the PostgreSQL schema to SurrealDB
-- Run this to set up the complete Archon database in SurrealDB
-- =====================================================

-- =====================================================
-- SECTION 1: NAMESPACE AND DATABASE SETUP
-- =====================================================

USE NS archon;
USE DB knowledge;

-- =====================================================
-- SECTION 2: CREDENTIALS AND SETTINGS
-- =====================================================

-- Define archon_settings table for configuration
DEFINE TABLE archon_settings SCHEMAFULL;

-- Define fields for archon_settings
DEFINE FIELD id ON TABLE archon_settings TYPE string DEFAULT rand::uuid();
DEFINE FIELD key ON TABLE archon_settings TYPE string ASSERT $value != NONE;
DEFINE FIELD value ON TABLE archon_settings TYPE option<string>;
DEFINE FIELD encrypted_value ON TABLE archon_settings TYPE option<string>;
DEFINE FIELD is_encrypted ON TABLE archon_settings TYPE bool DEFAULT false;
DEFINE FIELD category ON TABLE archon_settings TYPE option<string>;
DEFINE FIELD description ON TABLE archon_settings TYPE option<string>;
DEFINE FIELD created_at ON TABLE archon_settings TYPE datetime DEFAULT time::now();
DEFINE FIELD updated_at ON TABLE archon_settings TYPE datetime DEFAULT time::now();

-- Create unique index on key field
DEFINE INDEX idx_archon_settings_key ON TABLE archon_settings COLUMNS key UNIQUE;
DEFINE INDEX idx_archon_settings_category ON TABLE archon_settings COLUMNS category;

-- Create event to update updated_at timestamp
DEFINE EVENT update_archon_settings_timestamp ON TABLE archon_settings WHEN $event = "UPDATE" THEN (
    UPDATE $after.id SET updated_at = time::now()
);

-- =====================================================
-- SECTION 3: INITIAL SETTINGS DATA
-- =====================================================

-- Server Configuration
CREATE archon_settings:mcp_transport SET 
    key = 'MCP_TRANSPORT',
    value = 'dual',
    is_encrypted = false,
    category = 'server_config',
    description = 'MCP server transport mode - sse (web clients), stdio (IDE clients), or dual (both)';

CREATE archon_settings:host SET 
    key = 'HOST',
    value = 'localhost',
    is_encrypted = false,
    category = 'server_config',
    description = 'Host to bind to if using sse as the transport';

CREATE archon_settings:port SET 
    key = 'PORT',
    value = '8051',
    is_encrypted = false,
    category = 'server_config',
    description = 'Port to listen on if using sse as the transport';

CREATE archon_settings:model_choice SET 
    key = 'MODEL_CHOICE',
    value = 'gpt-4o-mini',
    is_encrypted = false,
    category = 'rag_strategy',
    description = 'The LLM you want to use for summaries and contextual embeddings';

-- RAG Strategy Configuration
CREATE archon_settings:use_contextual_embeddings SET 
    key = 'USE_CONTEXTUAL_EMBEDDINGS',
    value = 'false',
    is_encrypted = false,
    category = 'rag_strategy',
    description = 'Enhances embeddings with contextual information for better retrieval';

CREATE archon_settings:contextual_embeddings_max_workers SET 
    key = 'CONTEXTUAL_EMBEDDINGS_MAX_WORKERS',
    value = '3',
    is_encrypted = false,
    category = 'rag_strategy',
    description = 'Maximum parallel workers for contextual embedding generation (1-10)';

CREATE archon_settings:use_hybrid_search SET 
    key = 'USE_HYBRID_SEARCH',
    value = 'true',
    is_encrypted = false,
    category = 'rag_strategy',
    description = 'Combines vector similarity search with keyword search for better results';

CREATE archon_settings:use_agentic_rag SET 
    key = 'USE_AGENTIC_RAG',
    value = 'true',
    is_encrypted = false,
    category = 'rag_strategy',
    description = 'Enables code example extraction, storage, and specialized code search functionality';

CREATE archon_settings:use_reranking SET 
    key = 'USE_RERANKING',
    value = 'true',
    is_encrypted = false,
    category = 'rag_strategy',
    description = 'Applies cross-encoder reranking to improve search result relevance';

-- Monitoring Configuration
CREATE archon_settings:logfire_enabled SET 
    key = 'LOGFIRE_ENABLED',
    value = 'true',
    is_encrypted = false,
    category = 'monitoring',
    description = 'Enable or disable Pydantic Logfire logging and observability platform';

CREATE archon_settings:projects_enabled SET 
    key = 'PROJECTS_ENABLED',
    value = 'true',
    is_encrypted = false,
    category = 'features',
    description = 'Enable or disable Projects and Tasks functionality';

-- CRITICAL: OpenAI API Key placeholder
CREATE archon_settings:openai_api_key SET 
    key = 'OPENAI_API_KEY',
    encrypted_value = NONE,
    is_encrypted = true,
    category = 'api_keys',
    description = 'OpenAI API Key for embedding model (text-embedding-3-small)';

-- LLM Provider configuration
CREATE archon_settings:llm_provider SET 
    key = 'LLM_PROVIDER',
    value = 'openai',
    is_encrypted = false,
    category = 'rag_strategy',
    description = 'LLM provider to use: openai, ollama, or google';

CREATE archon_settings:llm_base_url SET 
    key = 'LLM_BASE_URL',
    value = NONE,
    is_encrypted = false,
    category = 'rag_strategy',
    description = 'Custom base URL for LLM provider';

CREATE archon_settings:embedding_model SET 
    key = 'EMBEDDING_MODEL',
    value = 'text-embedding-3-small',
    is_encrypted = false,
    category = 'rag_strategy',
    description = 'Embedding model for vector search';

-- Google API Key placeholder
CREATE archon_settings:google_api_key SET 
    key = 'GOOGLE_API_KEY',
    encrypted_value = NONE,
    is_encrypted = true,
    category = 'api_keys',
    description = 'Google API Key for Gemini models';

-- Code Extraction Settings
CREATE archon_settings:min_code_block_length SET 
    key = 'MIN_CODE_BLOCK_LENGTH',
    value = '250',
    is_encrypted = false,
    category = 'code_extraction',
    description = 'Base minimum length for code blocks in characters';

CREATE archon_settings:max_code_block_length SET 
    key = 'MAX_CODE_BLOCK_LENGTH',
    value = '5000',
    is_encrypted = false,
    category = 'code_extraction',
    description = 'Maximum length before stopping code block extension';

-- Performance Settings
CREATE archon_settings:document_storage_batch_size SET 
    key = 'DOCUMENT_STORAGE_BATCH_SIZE',
    value = '100',
    is_encrypted = false,
    category = 'rag_strategy',
    description = 'Number of document chunks to process per batch';

CREATE archon_settings:embedding_batch_size SET 
    key = 'EMBEDDING_BATCH_SIZE',
    value = '200',
    is_encrypted = false,
    category = 'rag_strategy',
    description = 'Number of embeddings to create per API call';

-- =====================================================
-- SECTION 4: KNOWLEDGE BASE TABLES
-- =====================================================

-- Define sources table
DEFINE TABLE archon_sources SCHEMAFULL;

DEFINE FIELD source_id ON TABLE archon_sources TYPE string;
DEFINE FIELD summary ON TABLE archon_sources TYPE option<string>;
DEFINE FIELD total_word_count ON TABLE archon_sources TYPE int DEFAULT 0;
DEFINE FIELD title ON TABLE archon_sources TYPE option<string>;
DEFINE FIELD metadata ON TABLE archon_sources TYPE object DEFAULT {};
DEFINE FIELD created_at ON TABLE archon_sources TYPE datetime DEFAULT time::now();
DEFINE FIELD updated_at ON TABLE archon_sources TYPE datetime DEFAULT time::now();

DEFINE INDEX idx_archon_sources_source_id ON TABLE archon_sources COLUMNS source_id UNIQUE;
DEFINE INDEX idx_archon_sources_title ON TABLE archon_sources COLUMNS title;

-- Define crawled_pages table (documents)
DEFINE TABLE archon_crawled_pages SCHEMAFULL;

DEFINE FIELD id ON TABLE archon_crawled_pages TYPE int;
DEFINE FIELD url ON TABLE archon_crawled_pages TYPE string;
DEFINE FIELD chunk_number ON TABLE archon_crawled_pages TYPE int;
DEFINE FIELD content ON TABLE archon_crawled_pages TYPE string;
DEFINE FIELD metadata ON TABLE archon_crawled_pages TYPE object DEFAULT {};
DEFINE FIELD source_id ON TABLE archon_crawled_pages TYPE string;
DEFINE FIELD embedding ON TABLE archon_crawled_pages TYPE option<array<float>>;
DEFINE FIELD created_at ON TABLE archon_crawled_pages TYPE datetime DEFAULT time::now();

-- Create unique index for url and chunk_number
DEFINE INDEX idx_crawled_pages_url_chunk ON TABLE archon_crawled_pages COLUMNS url, chunk_number UNIQUE;
DEFINE INDEX idx_crawled_pages_source_id ON TABLE archon_crawled_pages COLUMNS source_id;

-- Define code_examples table
DEFINE TABLE archon_code_examples SCHEMAFULL;

DEFINE FIELD id ON TABLE archon_code_examples TYPE int;
DEFINE FIELD url ON TABLE archon_code_examples TYPE string;
DEFINE FIELD chunk_number ON TABLE archon_code_examples TYPE int;
DEFINE FIELD content ON TABLE archon_code_examples TYPE string;
DEFINE FIELD summary ON TABLE archon_code_examples TYPE string;
DEFINE FIELD metadata ON TABLE archon_code_examples TYPE object DEFAULT {};
DEFINE FIELD source_id ON TABLE archon_code_examples TYPE string;
DEFINE FIELD embedding ON TABLE archon_code_examples TYPE option<array<float>>;
DEFINE FIELD created_at ON TABLE archon_code_examples TYPE datetime DEFAULT time::now();

DEFINE INDEX idx_code_examples_url_chunk ON TABLE archon_code_examples COLUMNS url, chunk_number UNIQUE;
DEFINE INDEX idx_code_examples_source_id ON TABLE archon_code_examples COLUMNS source_id;

-- =====================================================
-- SECTION 5: VECTOR SEARCH FUNCTIONS
-- =====================================================

-- Define vector search analyzer function
DEFINE FUNCTION fn::vector_similarity($vec1: array<float>, $vec2: array<float>) {
    LET $dot_product = math::sum(
        array::map(
            array::range(0, array::len($vec1) - 1),
            |$i| $vec1[$i] * $vec2[$i]
        )
    );
    
    LET $mag1 = math::sqrt(
        math::sum(
            array::map($vec1, |$v| $v * $v)
        )
    );
    
    LET $mag2 = math::sqrt(
        math::sum(
            array::map($vec2, |$v| $v * $v)
        )
    );
    
    RETURN IF $mag1 * $mag2 == 0 THEN 0 ELSE $dot_product / ($mag1 * $mag2) END;
};

-- =====================================================
-- SECTION 6: PROJECTS AND TASKS MODULE
-- =====================================================

-- Define projects table
DEFINE TABLE archon_projects SCHEMAFULL;

DEFINE FIELD id ON TABLE archon_projects TYPE string DEFAULT rand::uuid();
DEFINE FIELD title ON TABLE archon_projects TYPE string;
DEFINE FIELD description ON TABLE archon_projects TYPE string DEFAULT '';
DEFINE FIELD docs ON TABLE archon_projects TYPE array DEFAULT [];
DEFINE FIELD features ON TABLE archon_projects TYPE array DEFAULT [];
DEFINE FIELD data ON TABLE archon_projects TYPE array DEFAULT [];
DEFINE FIELD prd ON TABLE archon_projects TYPE option<object>;
DEFINE FIELD github_repo ON TABLE archon_projects TYPE option<string>;
DEFINE FIELD pinned ON TABLE archon_projects TYPE bool DEFAULT false;
DEFINE FIELD created_at ON TABLE archon_projects TYPE datetime DEFAULT time::now();
DEFINE FIELD updated_at ON TABLE archon_projects TYPE datetime DEFAULT time::now();

-- Define tasks table
DEFINE TABLE archon_tasks SCHEMAFULL;

DEFINE FIELD id ON TABLE archon_tasks TYPE string DEFAULT rand::uuid();
DEFINE FIELD project_id ON TABLE archon_tasks TYPE option<record<archon_projects>>;
DEFINE FIELD parent_task_id ON TABLE archon_tasks TYPE option<record<archon_tasks>>;
DEFINE FIELD title ON TABLE archon_tasks TYPE string;
DEFINE FIELD description ON TABLE archon_tasks TYPE string DEFAULT '';
DEFINE FIELD status ON TABLE archon_tasks TYPE string DEFAULT 'todo' 
    ASSERT $value IN ['todo', 'doing', 'review', 'done'];
DEFINE FIELD assignee ON TABLE archon_tasks TYPE string DEFAULT 'User';
DEFINE FIELD task_order ON TABLE archon_tasks TYPE int DEFAULT 0;
DEFINE FIELD feature ON TABLE archon_tasks TYPE option<string>;
DEFINE FIELD sources ON TABLE archon_tasks TYPE array DEFAULT [];
DEFINE FIELD code_examples ON TABLE archon_tasks TYPE array DEFAULT [];
DEFINE FIELD archived ON TABLE archon_tasks TYPE bool DEFAULT false;
DEFINE FIELD archived_at ON TABLE archon_tasks TYPE option<datetime>;
DEFINE FIELD archived_by ON TABLE archon_tasks TYPE option<string>;
DEFINE FIELD created_at ON TABLE archon_tasks TYPE datetime DEFAULT time::now();
DEFINE FIELD updated_at ON TABLE archon_tasks TYPE datetime DEFAULT time::now();

-- Create indexes for tasks
DEFINE INDEX idx_tasks_project_id ON TABLE archon_tasks COLUMNS project_id;
DEFINE INDEX idx_tasks_status ON TABLE archon_tasks COLUMNS status;
DEFINE INDEX idx_tasks_assignee ON TABLE archon_tasks COLUMNS assignee;
DEFINE INDEX idx_tasks_order ON TABLE archon_tasks COLUMNS task_order;
DEFINE INDEX idx_tasks_archived ON TABLE archon_tasks COLUMNS archived;

-- Define project_sources junction table
DEFINE TABLE archon_project_sources SCHEMAFULL;

DEFINE FIELD id ON TABLE archon_project_sources TYPE string DEFAULT rand::uuid();
DEFINE FIELD project_id ON TABLE archon_project_sources TYPE record<archon_projects>;
DEFINE FIELD source_id ON TABLE archon_project_sources TYPE string;
DEFINE FIELD linked_at ON TABLE archon_project_sources TYPE datetime DEFAULT time::now();
DEFINE FIELD created_by ON TABLE archon_project_sources TYPE string DEFAULT 'system';
DEFINE FIELD notes ON TABLE archon_project_sources TYPE option<string>;

DEFINE INDEX idx_project_sources_unique ON TABLE archon_project_sources COLUMNS project_id, source_id UNIQUE;

-- Define document versions table
DEFINE TABLE archon_document_versions SCHEMAFULL;

DEFINE FIELD id ON TABLE archon_document_versions TYPE string DEFAULT rand::uuid();
DEFINE FIELD project_id ON TABLE archon_document_versions TYPE option<record<archon_projects>>;
DEFINE FIELD task_id ON TABLE archon_document_versions TYPE option<record<archon_tasks>>;
DEFINE FIELD field_name ON TABLE archon_document_versions TYPE string;
DEFINE FIELD version_number ON TABLE archon_document_versions TYPE int;
DEFINE FIELD content ON TABLE archon_document_versions TYPE object;
DEFINE FIELD change_summary ON TABLE archon_document_versions TYPE option<string>;
DEFINE FIELD change_type ON TABLE archon_document_versions TYPE string DEFAULT 'update';
DEFINE FIELD document_id ON TABLE archon_document_versions TYPE option<string>;
DEFINE FIELD created_by ON TABLE archon_document_versions TYPE string DEFAULT 'system';
DEFINE FIELD created_at ON TABLE archon_document_versions TYPE datetime DEFAULT time::now();

-- =====================================================
-- SECTION 7: PROMPTS TABLE
-- =====================================================

-- Define prompts table
DEFINE TABLE archon_prompts SCHEMAFULL;

DEFINE FIELD id ON TABLE archon_prompts TYPE string DEFAULT rand::uuid();
DEFINE FIELD prompt_name ON TABLE archon_prompts TYPE string;
DEFINE FIELD prompt ON TABLE archon_prompts TYPE string;
DEFINE FIELD description ON TABLE archon_prompts TYPE option<string>;
DEFINE FIELD created_at ON TABLE archon_prompts TYPE datetime DEFAULT time::now();
DEFINE FIELD updated_at ON TABLE archon_prompts TYPE datetime DEFAULT time::now();

DEFINE INDEX idx_prompts_name ON TABLE archon_prompts COLUMNS prompt_name UNIQUE;

-- =====================================================
-- SECTION 8: GRAPH RELATIONSHIPS (SurrealDB Native)
-- =====================================================

-- Define relationship edges for GraphRAG
DEFINE TABLE relates_to SCHEMAFULL;
DEFINE FIELD in ON TABLE relates_to TYPE record;
DEFINE FIELD out ON TABLE relates_to TYPE record;
DEFINE FIELD relationship_type ON TABLE relates_to TYPE string;
DEFINE FIELD weight ON TABLE relates_to TYPE float DEFAULT 1.0;
DEFINE FIELD metadata ON TABLE relates_to TYPE object DEFAULT {};
DEFINE FIELD created_at ON TABLE relates_to TYPE datetime DEFAULT time::now();

DEFINE INDEX idx_relates_to ON TABLE relates_to COLUMNS in, out;

-- Define semantic similarity edge
DEFINE TABLE similar_to SCHEMAFULL;
DEFINE FIELD in ON TABLE similar_to TYPE record;
DEFINE FIELD out ON TABLE similar_to TYPE record;
DEFINE FIELD similarity ON TABLE similar_to TYPE float;
DEFINE FIELD created_at ON TABLE similar_to TYPE datetime DEFAULT time::now();

DEFINE INDEX idx_similar_to ON TABLE similar_to COLUMNS in, out;

-- =====================================================
-- SECTION 9: PERMISSIONS (SurrealDB Access Control)
-- =====================================================

-- Define scope for authenticated users
DEFINE SCOPE archon_user;

-- Define tokens for access (to be configured with proper auth)
DEFINE TOKEN archon_service_token ON SCOPE archon_user TYPE HS256 VALUE "your-secret-key-here";

-- Grant permissions
DEFINE TABLE archon_settings PERMISSIONS
    FOR select, create, update, delete FULL;

DEFINE TABLE archon_sources PERMISSIONS
    FOR select, create, update, delete FULL;

DEFINE TABLE archon_crawled_pages PERMISSIONS
    FOR select, create, update, delete FULL;

DEFINE TABLE archon_code_examples PERMISSIONS
    FOR select, create, update, delete FULL;

DEFINE TABLE archon_projects PERMISSIONS
    FOR select, create, update, delete FULL;

DEFINE TABLE archon_tasks PERMISSIONS
    FOR select, create, update, delete FULL;

DEFINE TABLE archon_prompts PERMISSIONS
    FOR select FULL,
    FOR create, update, delete WHERE true;

-- =====================================================
-- SECTION 10: STORED PROCEDURES
-- =====================================================

-- Archive task procedure
DEFINE FUNCTION fn::archive_task($task_id: string, $archived_by: string) {
    -- Archive the main task
    UPDATE type::thing('archon_tasks', $task_id) SET 
        archived = true,
        archived_at = time::now(),
        archived_by = $archived_by,
        updated_at = time::now();
    
    -- Archive all subtasks
    UPDATE archon_tasks SET 
        archived = true,
        archived_at = time::now(),
        archived_by = $archived_by,
        updated_at = time::now()
    WHERE parent_task_id = type::thing('archon_tasks', $task_id) 
        AND archived = false;
    
    RETURN true;
};

-- Update timestamp trigger for all tables
DEFINE EVENT update_timestamp_projects ON TABLE archon_projects WHEN $event = "UPDATE" THEN (
    UPDATE $after.id SET updated_at = time::now()
);

DEFINE EVENT update_timestamp_tasks ON TABLE archon_tasks WHEN $event = "UPDATE" THEN (
    UPDATE $after.id SET updated_at = time::now()
);

DEFINE EVENT update_timestamp_prompts ON TABLE archon_prompts WHEN $event = "UPDATE" THEN (
    UPDATE $after.id SET updated_at = time::now()
);

DEFINE EVENT update_timestamp_sources ON TABLE archon_sources WHEN $event = "UPDATE" THEN (
    UPDATE $after.id SET updated_at = time::now()
);

-- =====================================================
-- SETUP COMPLETE
-- =====================================================
-- Your Archon SurrealDB database is now fully configured!
-- 
-- CRITICAL: The archon_settings table is now created and ready
-- to store the OpenAI API key and other configuration.
-- 
-- Next steps:
-- 1. Add your OpenAI API key via the Settings UI
-- 2. Enable Projects feature if needed
-- 3. Start using the GraphRAG functionality
-- =====================================================