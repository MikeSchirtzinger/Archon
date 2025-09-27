-- Archon SurrealDB Complete Schema
-- Version: 1.0.0
-- Description: Complete schema for Archon knowledge management with GraphRAG support

-- Namespace and Database setup (handled by connection)
-- USE NS archon;
-- USE DB knowledge;

-- =====================================================
-- CORE TABLES
-- =====================================================

-- Sources table (websites, documents, etc.)
DEFINE TABLE source SCHEMAFULL
  PERMISSIONS
    FOR select WHERE true
    FOR create, update, delete WHERE true;

DEFINE FIELD source_id ON source TYPE string;
DEFINE FIELD title ON source TYPE string;
DEFINE FIELD summary ON source TYPE option<string>;
DEFINE FIELD total_word_count ON source TYPE number DEFAULT 0;
DEFINE FIELD knowledge_type ON source TYPE string DEFAULT 'documentation';
DEFINE FIELD tags ON source TYPE array<string> DEFAULT [];
DEFINE FIELD metadata ON source TYPE object DEFAULT {};
DEFINE FIELD created_at ON source VALUE time::now() READONLY;
DEFINE FIELD updated_at ON source VALUE time::now();

-- Documents table (chunks with embeddings)
DEFINE TABLE document SCHEMAFULL
  PERMISSIONS
    FOR select WHERE true
    FOR create, update, delete WHERE true;

DEFINE FIELD url ON document TYPE string;
DEFINE FIELD chunk_number ON document TYPE number DEFAULT 0;
DEFINE FIELD content ON document TYPE string;
DEFINE FIELD embedding ON document TYPE array<float> DEFAULT [];
DEFINE FIELD metadata ON document TYPE object DEFAULT {};
DEFINE FIELD source ON document TYPE option<record<source>>;
DEFINE FIELD created_at ON document VALUE time::now() READONLY;
DEFINE FIELD updated_at ON document VALUE time::now();

-- Code examples table
DEFINE TABLE code_example SCHEMAFULL
  PERMISSIONS
    FOR select WHERE true
    FOR create, update, delete WHERE true;

DEFINE FIELD url ON code_example TYPE string;
DEFINE FIELD chunk_number ON code_example TYPE number DEFAULT 0;
DEFINE FIELD content ON code_example TYPE string;
DEFINE FIELD summary ON code_example TYPE option<string>;
DEFINE FIELD language ON code_example TYPE option<string>;
DEFINE FIELD embedding ON code_example TYPE array<float> DEFAULT [];
DEFINE FIELD metadata ON code_example TYPE object DEFAULT {};
DEFINE FIELD source ON code_example TYPE option<record<source>>;
DEFINE FIELD created_at ON code_example VALUE time::now() READONLY;

-- Projects table
DEFINE TABLE project SCHEMAFULL
  PERMISSIONS
    FOR select WHERE true
    FOR create, update, delete WHERE true;

DEFINE FIELD title ON project TYPE string;
DEFINE FIELD description ON project TYPE option<string>;
DEFINE FIELD github_repo ON project TYPE option<string>;
DEFINE FIELD prd ON project TYPE option<object>;
DEFINE FIELD docs ON project TYPE array<object> DEFAULT [];
DEFINE FIELD features ON project TYPE array<object> DEFAULT [];
DEFINE FIELD data ON project TYPE option<object>;
DEFINE FIELD metadata ON project TYPE object DEFAULT {};
DEFINE FIELD created_at ON project VALUE time::now() READONLY;
DEFINE FIELD updated_at ON project VALUE time::now();

-- Tasks table
DEFINE TABLE task SCHEMAFULL
  PERMISSIONS
    FOR select WHERE true
    FOR create, update, delete WHERE true;

DEFINE FIELD project ON task TYPE record<project>;
DEFINE FIELD title ON task TYPE string;
DEFINE FIELD description ON task TYPE option<string>;
DEFINE FIELD status ON task TYPE string DEFAULT 'todo'
  ASSERT $value IN ['todo', 'doing', 'review', 'done'];
DEFINE FIELD assignee ON task TYPE string DEFAULT 'User';
DEFINE FIELD task_order ON task TYPE number DEFAULT 0;
DEFINE FIELD feature ON task TYPE option<string>;
DEFINE FIELD sources ON task TYPE array<object> DEFAULT [];
DEFINE FIELD code_examples ON task TYPE array<object> DEFAULT [];
DEFINE FIELD created_at ON task VALUE time::now() READONLY;
DEFINE FIELD updated_at ON task VALUE time::now();

-- =====================================================
-- GRAPH RELATIONSHIP TABLES
-- =====================================================

-- Similarity relationships between documents
DEFINE TABLE similar_to TYPE RELATION
  IN record OUT record
  PERMISSIONS
    FOR select WHERE true
    FOR create, update, delete WHERE true;

DEFINE FIELD similarity_score ON similar_to TYPE float;
DEFINE FIELD similarity_type ON similar_to TYPE string DEFAULT 'semantic';
DEFINE FIELD created_at ON similar_to VALUE time::now() READONLY;

-- Reference relationships between documents
DEFINE TABLE references TYPE RELATION
  IN document OUT document
  PERMISSIONS
    FOR select WHERE true
    FOR create, update, delete WHERE true;

DEFINE FIELD reference_type ON references TYPE string DEFAULT 'mentions';
DEFINE FIELD confidence ON references TYPE float DEFAULT 1.0;
DEFINE FIELD created_at ON references VALUE time::now() READONLY;

-- Task dependencies
DEFINE TABLE depends_on TYPE RELATION
  IN task OUT task
  PERMISSIONS
    FOR select WHERE true
    FOR create, update, delete WHERE true;

DEFINE FIELD dependency_type ON depends_on TYPE string DEFAULT 'blocks';
DEFINE FIELD created_at ON depends_on VALUE time::now() READONLY;

-- Part-of relationships (hierarchical)
DEFINE TABLE part_of TYPE RELATION
  IN record OUT record
  PERMISSIONS
    FOR select WHERE true
    FOR create, update, delete WHERE true;

DEFINE FIELD relationship_type ON part_of TYPE string DEFAULT 'contains';
DEFINE FIELD created_at ON part_of VALUE time::now() READONLY;

-- Implementation relationships
DEFINE TABLE implements TYPE RELATION
  IN record OUT record
  PERMISSIONS
    FOR select WHERE true
    FOR create, update, delete WHERE true;

DEFINE FIELD implementation_type ON implements TYPE string DEFAULT 'realizes';
DEFINE FIELD created_at ON implements VALUE time::now() READONLY;

-- =====================================================
-- COMMUNITY DETECTION SUPPORT
-- =====================================================

-- Community table for clustering
DEFINE TABLE community SCHEMALESS
  PERMISSIONS
    FOR select WHERE true
    FOR create, update, delete WHERE true;

-- Membership relationships
DEFINE TABLE belongs_to TYPE RELATION
  IN record OUT community
  PERMISSIONS
    FOR select WHERE true
    FOR create, update, delete WHERE true;

DEFINE FIELD membership_strength ON belongs_to TYPE float DEFAULT 1.0;
DEFINE FIELD created_at ON belongs_to VALUE time::now() READONLY;

-- =====================================================
-- INDICES FOR PERFORMANCE
-- =====================================================

-- Source indices
DEFINE INDEX idx_source_id ON source FIELDS source_id UNIQUE;
DEFINE INDEX idx_source_type ON source FIELDS knowledge_type;
DEFINE INDEX idx_source_created ON source FIELDS created_at;

-- Document indices
DEFINE INDEX idx_document_url ON document FIELDS url;
DEFINE INDEX idx_document_source ON document FIELDS source;
DEFINE INDEX idx_document_chunk ON document FIELDS url, chunk_number UNIQUE;

-- Code example indices
DEFINE INDEX idx_code_example_url ON code_example FIELDS url;
DEFINE INDEX idx_code_example_language ON code_example FIELDS language;
DEFINE INDEX idx_code_example_chunk ON code_example FIELDS url, chunk_number UNIQUE;

-- Project indices
DEFINE INDEX idx_project_title ON project FIELDS title;
DEFINE INDEX idx_project_created ON project FIELDS created_at;

-- Task indices
DEFINE INDEX idx_task_project ON task FIELDS project;
DEFINE INDEX idx_task_status ON task FIELDS status;
DEFINE INDEX idx_task_assignee ON task FIELDS assignee;
DEFINE INDEX idx_task_order ON task FIELDS task_order;

-- =====================================================
-- EVENTS FOR AUTOMATIC UPDATES
-- =====================================================

-- Auto-update timestamps
DEFINE EVENT update_timestamp ON TABLE source, document, code_example, project, task
  WHEN $event = "UPDATE"
  THEN (
    UPDATE $after.id SET updated_at = time::now()
  );

-- =====================================================
-- FUNCTIONS FOR GRAPHRAG
-- =====================================================

-- Vector similarity search function (placeholder - actual implementation in Python)
-- This would be called via the Python SDK with actual vector operations

-- Graph traversal queries are handled via SurrealQL's native graph syntax:
-- SELECT * FROM document:123 ->similar_to->document WHERE similarity_score > 0.8
-- SELECT * FROM task:456 ->depends_on->task->depends_on->task

-- =====================================================
-- INITIAL DATA (Optional)
-- =====================================================

-- Create default community for uncategorized items
CREATE community:general SET
  name = "General",
  description = "Default community for uncategorized knowledge",
  created_at = time::now();

-- Success message
-- SELECT "Schema creation completed successfully!" as message;