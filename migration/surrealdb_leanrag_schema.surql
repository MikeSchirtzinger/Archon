-- ========================================
-- LeanRAG Optimization Schema for SurrealDB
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

-- Reference to original document
DEFINE FIELD document_id ON redundancy_index TYPE record(documents);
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
DEFINE FIELD in ON contains TYPE record(semantic_clusters);
DEFINE FIELD out ON contains TYPE record(documents);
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
DEFINE FIELD in ON similar_to TYPE record(semantic_clusters);
DEFINE FIELD out ON similar_to TYPE record(semantic_clusters);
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
DEFINE FIELD in ON merged_from TYPE record(documents);
DEFINE FIELD out ON merged_from TYPE record(documents);
DEFINE FIELD merged_at ON merged_from TYPE datetime DEFAULT time::now();
DEFINE FIELD reason ON merged_from TYPE string DEFAULT 'redundancy_elimination';

-- Indexes for traversal
DEFINE INDEX idx_merged_in ON merged_from FIELDS in;
DEFINE INDEX idx_merged_out ON merged_from FIELDS out;

-- ========================================
-- ENHANCED DOCUMENTS FIELDS
-- ========================================
-- Add fields to documents table for LeanRAG integration
-- Note: These may already exist, so we use IF NOT EXISTS pattern

-- Add cluster membership tracking (if not exists)
-- SurrealDB doesn't have ALTER TABLE, so we handle this in application logic

-- ========================================
-- FUNCTIONS FOR LEANRAG OPERATIONS
-- ========================================

-- Function to calculate cluster cohesion
DEFINE FUNCTION fn::calculate_cohesion($cluster_id: record) {
    LET $centroid = (SELECT centroid FROM $cluster_id)[0].centroid;
    LET $members = SELECT embedding FROM $cluster_id->contains->documents WHERE embedding IS NOT NULL;
    
    -- Calculate average similarity to centroid
    LET $similarities = SELECT vector::similarity::cosine(embedding, $centroid) AS sim FROM $members;
    
    RETURN math::mean($similarities.sim);
};

-- Function to find semantic duplicates
DEFINE FUNCTION fn::find_duplicates($embedding: array, $threshold: float) {
    RETURN SELECT * FROM documents 
    WHERE embedding IS NOT NULL
    AND vector::similarity::cosine(embedding, $embedding) >= $threshold
    AND vector::similarity::cosine(embedding, $embedding) < 1.0
    ORDER BY vector::similarity::cosine(embedding, $embedding) DESC
    LIMIT 10;
};

-- Function for hierarchical traversal
DEFINE FUNCTION fn::hierarchical_search($start_embedding: array, $max_depth: int) {
    -- Level 1: Direct similarity search
    LET $level1 = SELECT * FROM documents 
        WHERE embedding IS NOT NULL 
        AND vector::similarity::cosine(embedding, $start_embedding) >= 0.7
        ORDER BY vector::similarity::cosine(embedding, $start_embedding) DESC
        LIMIT 5;
    
    -- Level 2: Cluster expansion
    LET $level2_clusters = SELECT DISTINCT <-contains<-semantic_clusters AS cluster 
        FROM $level1;
    
    -- Level 3: Related clusters
    IF $max_depth >= 3 {
        LET $level3_clusters = SELECT DISTINCT ->similar_to->semantic_clusters 
            FROM $level2_clusters;
        
        RETURN {
            level1_docs: $level1,
            level2_clusters: $level2_clusters,
            level3_clusters: $level3_clusters
        };
    } ELSE {
        RETURN {
            level1_docs: $level1,
            level2_clusters: $level2_clusters
        };
    };
};

-- ========================================
-- PERMISSIONS (Adjust based on your security needs)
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
-- Run this script with:
-- docker exec -i Archon-Surreal-DB surreal import --namespace archon --database main < migration/surrealdb_leanrag_schema.surql
-- Or via the SurrealDB SQL interface