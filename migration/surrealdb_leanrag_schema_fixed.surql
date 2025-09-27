-- ========================================
-- LeanRAG Optimization Schema for SurrealDB (Fixed)
-- ========================================
-- This migration adds tables and relationships needed for LeanRAG optimizations:
-- 1. Semantic clusters for document grouping
-- 2. Redundancy index for deduplication
-- 3. Relationships for hierarchical retrieval
-- ========================================

USE NS archon;
USE DB main;

-- ========================================
-- SEMANTIC CLUSTERS TABLE
-- ========================================
-- Stores semantic clusters for hierarchical document organization
DEFINE TABLE semantic_clusters SCHEMAFULL;

-- Cluster identification
DEFINE FIELD cluster_id ON semantic_clusters TYPE int;
DEFINE FIELD centroid ON semantic_clusters TYPE array;
DEFINE FIELD member_count ON semantic_clusters TYPE int DEFAULT 0;

-- Metadata fields
DEFINE FIELD metadata ON semantic_clusters TYPE object DEFAULT {};
DEFINE FIELD metadata.cohesion ON semantic_clusters TYPE float;
DEFINE FIELD metadata.avg_distance ON semantic_clusters TYPE float;

-- Timestamps
DEFINE FIELD created_at ON semantic_clusters TYPE datetime DEFAULT time::now();
DEFINE FIELD updated_at ON semantic_clusters TYPE datetime VALUE time::now();

-- Indexes for efficient queries
DEFINE INDEX idx_cluster_id ON semantic_clusters FIELDS cluster_id;
DEFINE INDEX idx_member_count ON semantic_clusters FIELDS member_count;

-- ========================================
-- REDUNDANCY INDEX TABLE
-- ========================================
-- Stores hash indexes for fast redundancy checking
DEFINE TABLE redundancy_index SCHEMAFULL;

-- Hash fields for deduplication
DEFINE FIELD semantic_hash ON redundancy_index TYPE string ASSERT string::len($value) > 0;
DEFINE FIELD content_hash ON redundancy_index TYPE string ASSERT string::len($value) > 0;

-- Reference to original document (SurrealDB uses record type without parentheses)
DEFINE FIELD document_id ON redundancy_index TYPE record;
DEFINE FIELD embedding_summary ON redundancy_index TYPE array;

-- Timestamps
DEFINE FIELD created_at ON redundancy_index TYPE datetime DEFAULT time::now();

-- Indexes for fast lookups
DEFINE INDEX idx_semantic_hash ON redundancy_index FIELDS semantic_hash;
DEFINE INDEX idx_content_hash ON redundancy_index FIELDS content_hash;
DEFINE INDEX idx_document_id ON redundancy_index FIELDS document_id UNIQUE;

-- ========================================
-- RELATIONSHIP: CONTAINS
-- ========================================
-- Links semantic clusters to their member documents
DEFINE TABLE contains SCHEMAFULL;
DEFINE FIELD in ON contains TYPE record;
DEFINE FIELD out ON contains TYPE record;
DEFINE FIELD strength ON contains TYPE float DEFAULT 1.0;
DEFINE FIELD created_at ON contains TYPE datetime DEFAULT time::now();

-- Indexes for traversal
DEFINE INDEX idx_contains_in ON contains FIELDS in;
DEFINE INDEX idx_contains_out ON contains FIELDS out;

-- ========================================
-- RELATIONSHIP: SIMILAR_TO
-- ========================================
-- Links similar semantic clusters
DEFINE TABLE similar_to SCHEMAFULL;
DEFINE FIELD in ON similar_to TYPE record;
DEFINE FIELD out ON similar_to TYPE record;
DEFINE FIELD similarity ON similar_to TYPE float ASSERT $value >= 0.0 AND $value <= 1.0;
DEFINE FIELD created_at ON similar_to TYPE datetime DEFAULT time::now();
DEFINE FIELD updated_at ON similar_to TYPE datetime VALUE time::now();

-- Indexes for traversal
DEFINE INDEX idx_similar_in ON similar_to FIELDS in;
DEFINE INDEX idx_similar_out ON similar_to FIELDS out;

-- Ensure no duplicate relationships
DEFINE INDEX idx_similar_unique ON similar_to FIELDS in, out UNIQUE;

-- ========================================
-- RELATIONSHIP: MERGED_FROM
-- ========================================
-- Tracks merged redundant documents
DEFINE TABLE merged_from SCHEMAFULL;
DEFINE FIELD in ON merged_from TYPE record;
DEFINE FIELD out ON merged_from TYPE record;
DEFINE FIELD merged_at ON merged_from TYPE datetime DEFAULT time::now();
DEFINE FIELD reason ON merged_from TYPE string DEFAULT 'redundancy_elimination';

-- Indexes for traversal
DEFINE INDEX idx_merged_in ON merged_from FIELDS in;
DEFINE INDEX idx_merged_out ON merged_from FIELDS out;

-- ========================================
-- PERMISSIONS
-- ========================================
-- Allow full access for development (restrict in production)
DEFINE TABLE semantic_clusters PERMISSIONS 
    FOR select, create, update, delete FULL;

DEFINE TABLE redundancy_index PERMISSIONS 
    FOR select, create, update, delete FULL;

DEFINE TABLE contains PERMISSIONS 
    FOR select, create, update, delete FULL;

DEFINE TABLE similar_to PERMISSIONS 
    FOR select, create, update, delete FULL;

DEFINE TABLE merged_from PERMISSIONS 
    FOR select, create, update, delete FULL;

-- ========================================
-- MIGRATION COMPLETE
-- ========================================
-- Note: SurrealDB functions are defined differently and would be created
-- through the application code rather than in the schema migration.
-- The tables and relationships are now ready for use.