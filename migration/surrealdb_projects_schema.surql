-- SurrealDB Schema for Projects and Tasks
-- Complete migration from Supabase to SurrealDB

USE NS archon DB main;

-- ============================================
-- PROJECTS TABLE
-- ============================================

-- Define the projects table with full schema
DEFINE TABLE archon_projects SCHEMAFULL;

-- Core fields (ID is automatically generated when using CREATE table:uuid())
DEFINE FIELD title ON TABLE archon_projects TYPE string ASSERT $value != NONE AND string::len($value) > 0;
DEFINE FIELD description ON TABLE archon_projects TYPE string DEFAULT '';
DEFINE FIELD github_repo ON TABLE archon_projects TYPE option<string>;
DEFINE FIELD pinned ON TABLE archon_projects TYPE bool DEFAULT false;

-- JSONB equivalent fields as native arrays/objects
DEFINE FIELD docs ON TABLE archon_projects TYPE array DEFAULT [];
DEFINE FIELD features ON TABLE archon_projects TYPE array DEFAULT [];
DEFINE FIELD data ON TABLE archon_projects TYPE array DEFAULT [];
DEFINE FIELD prd ON TABLE archon_projects TYPE option<object>;

-- Timestamps
DEFINE FIELD created_at ON TABLE archon_projects TYPE datetime DEFAULT time::now();
DEFINE FIELD updated_at ON TABLE archon_projects TYPE datetime VALUE time::now();

-- Indexes for performance
DEFINE INDEX idx_projects_created ON TABLE archon_projects COLUMNS created_at;
DEFINE INDEX idx_projects_pinned ON TABLE archon_projects COLUMNS pinned;
DEFINE INDEX idx_projects_title ON TABLE archon_projects COLUMNS title;

-- ============================================
-- TASKS TABLE
-- ============================================

-- Define the tasks table with full schema
DEFINE TABLE archon_tasks SCHEMAFULL;

-- Core fields (ID is automatically generated when using CREATE table:uuid())
DEFINE FIELD project_id ON TABLE archon_tasks TYPE record<archon_projects> ASSERT $value != NONE;
DEFINE FIELD parent_task_id ON TABLE archon_tasks TYPE option<record<archon_tasks>>;
DEFINE FIELD title ON TABLE archon_tasks TYPE string ASSERT $value != NONE AND string::len($value) > 0;
DEFINE FIELD description ON TABLE archon_tasks TYPE string DEFAULT '';

-- Status with validation
DEFINE FIELD status ON TABLE archon_tasks TYPE string DEFAULT 'todo'
    ASSERT $value IN ['todo', 'doing', 'review', 'done'];

-- Assignee with validation
DEFINE FIELD assignee ON TABLE archon_tasks TYPE string DEFAULT 'User'
    ASSERT $value != NONE AND string::len($value) > 0;

-- Order and categorization
DEFINE FIELD task_order ON TABLE archon_tasks TYPE int DEFAULT 0;
DEFINE FIELD feature ON TABLE archon_tasks TYPE option<string>;

-- JSON arrays for metadata
DEFINE FIELD sources ON TABLE archon_tasks TYPE array DEFAULT [];
DEFINE FIELD code_examples ON TABLE archon_tasks TYPE array DEFAULT [];

-- Soft delete fields
DEFINE FIELD archived ON TABLE archon_tasks TYPE bool DEFAULT false;
DEFINE FIELD archived_at ON TABLE archon_tasks TYPE option<datetime>;
DEFINE FIELD archived_by ON TABLE archon_tasks TYPE option<string>;

-- Timestamps
DEFINE FIELD created_at ON TABLE archon_tasks TYPE datetime DEFAULT time::now();
DEFINE FIELD updated_at ON TABLE archon_tasks TYPE datetime VALUE time::now();

-- Indexes for performance
DEFINE INDEX idx_tasks_project ON TABLE archon_tasks COLUMNS project_id;
DEFINE INDEX idx_tasks_status ON TABLE archon_tasks COLUMNS status;
DEFINE INDEX idx_tasks_order ON TABLE archon_tasks COLUMNS task_order;
DEFINE INDEX idx_tasks_archived ON TABLE archon_tasks COLUMNS archived;
DEFINE INDEX idx_tasks_parent ON TABLE archon_tasks COLUMNS parent_task_id;
DEFINE INDEX idx_tasks_feature ON TABLE archon_tasks COLUMNS feature;

-- ============================================
-- DOCUMENT VERSIONS TABLE
-- ============================================

-- Define document versions for tracking changes
DEFINE TABLE archon_document_versions SCHEMAFULL;

-- Core fields (ID is automatically generated when using CREATE table:uuid())
DEFINE FIELD project_id ON TABLE archon_document_versions TYPE record<archon_projects> ASSERT $value != NONE;
DEFINE FIELD field_name ON TABLE archon_document_versions TYPE string ASSERT $value != NONE;
DEFINE FIELD version_number ON TABLE archon_document_versions TYPE int ASSERT $value >= 0;
DEFINE FIELD content ON TABLE archon_document_versions TYPE object ASSERT $value != NONE;
DEFINE FIELD change_summary ON TABLE archon_document_versions TYPE string DEFAULT '';
DEFINE FIELD change_type ON TABLE archon_document_versions TYPE string DEFAULT 'manual'
    ASSERT $value IN ['manual', 'automatic'];
DEFINE FIELD created_by ON TABLE archon_document_versions TYPE string DEFAULT 'system';
DEFINE FIELD created_at ON TABLE archon_document_versions TYPE datetime DEFAULT time::now();
DEFINE FIELD document_id ON TABLE archon_document_versions TYPE option<string>;

-- Indexes
DEFINE INDEX idx_versions_project ON TABLE archon_document_versions COLUMNS project_id;
DEFINE INDEX idx_versions_field ON TABLE archon_document_versions COLUMNS field_name;
DEFINE INDEX idx_versions_number ON TABLE archon_document_versions COLUMNS project_id, field_name, version_number;

-- ============================================
-- RELATIONSHIPS (Graph Relations)
-- ============================================

-- Define the relationship between projects and sources
-- This replaces the archon_project_sources junction table
DEFINE TABLE links_to SCHEMAFULL;
DEFINE FIELD in ON TABLE links_to TYPE record<archon_projects>;
DEFINE FIELD out ON TABLE links_to TYPE record<archon_sources>;
DEFINE FIELD linked_at ON TABLE links_to TYPE datetime DEFAULT time::now();
DEFINE FIELD created_by ON TABLE links_to TYPE string DEFAULT 'system';
DEFINE FIELD notes ON TABLE links_to TYPE option<string>; -- 'technical' or 'business'

-- Unique constraint on project-source pairs
DEFINE INDEX idx_links_unique ON TABLE links_to COLUMNS in, out UNIQUE;

-- ============================================
-- EVENTS (Triggers)
-- ============================================

-- Auto-update updated_at timestamp for projects
DEFINE EVENT update_project_timestamp ON TABLE archon_projects
WHEN $event = "UPDATE"
THEN (
    UPDATE $after.id SET updated_at = time::now()
);

-- Auto-update updated_at timestamp for tasks
DEFINE EVENT update_task_timestamp ON TABLE archon_tasks
WHEN $event = "UPDATE"
THEN (
    UPDATE $after.id SET updated_at = time::now()
);

-- Cascade delete tasks when project is deleted
DEFINE EVENT cascade_delete_tasks ON TABLE archon_projects
WHEN $event = "DELETE"
THEN (
    DELETE FROM archon_tasks WHERE project_id = $before.id
);

-- Cascade delete document versions when project is deleted
DEFINE EVENT cascade_delete_versions ON TABLE archon_projects
WHEN $event = "DELETE"
THEN (
    DELETE FROM archon_document_versions WHERE project_id = $before.id
);

-- Remove project-source relationships when project is deleted
DEFINE EVENT cascade_delete_links ON TABLE archon_projects
WHEN $event = "DELETE"
THEN (
    DELETE FROM links_to WHERE in = $before.id
);

-- ============================================
-- HELPER FUNCTIONS
-- ============================================

-- Function to get next version number for a project field
DEFINE FUNCTION fn::get_next_version($project_id: record<archon_projects>, $field_name: string) {
    LET $max_version = (
        SELECT VALUE version_number FROM archon_document_versions 
        WHERE project_id = $project_id AND field_name = $field_name 
        ORDER BY version_number DESC 
        LIMIT 1
    );
    RETURN IF $max_version[0] != NONE THEN $max_version[0] + 1 ELSE 1 END;
};

-- Function to reorder tasks when inserting at specific position
DEFINE FUNCTION fn::reorder_tasks($project_id: record<archon_projects>, $status: string, $position: int) {
    UPDATE archon_tasks 
    SET task_order = task_order + 1 
    WHERE project_id = $project_id 
        AND status = $status 
        AND task_order >= $position;
};

-- ============================================
-- MIGRATION HELPERS
-- ============================================

-- Function to migrate a project from Supabase format
DEFINE FUNCTION fn::migrate_project($data: object) {
    -- Use native UUID generation, no need to sanitize IDs
    CREATE archon_projects:uuid() CONTENT {
        title: $data.title,
        description: $data.description OR '',
        github_repo: $data.github_repo,
        pinned: $data.pinned OR false,
        docs: $data.docs OR [],
        features: $data.features OR [],
        data: $data.data OR [],
        prd: $data.prd,
        created_at: $data.created_at OR time::now(),
        updated_at: $data.updated_at OR time::now()
    };
};

-- Function to migrate a task from Supabase format
DEFINE FUNCTION fn::migrate_task($data: object) {
    LET $task_id = string::replace($data.id, '-', '_');
    LET $project_id = string::replace($data.project_id, '-', '_');
    LET $parent_id = IF $data.parent_task_id != NONE THEN 
        type::thing('archon_tasks', string::replace($data.parent_task_id, '-', '_'))
    ELSE 
        NONE 
    END;
    
    CREATE archon_tasks CONTENT {
        id: $task_id,
        project_id: type::thing('archon_projects', $project_id),
        parent_task_id: $parent_id,
        title: $data.title,
        description: $data.description OR '',
        status: $data.status OR 'todo',
        assignee: $data.assignee OR 'User',
        task_order: $data.task_order OR 0,
        feature: $data.feature,
        sources: $data.sources OR [],
        code_examples: $data.code_examples OR [],
        archived: $data.archived OR false,
        archived_at: $data.archived_at,
        archived_by: $data.archived_by,
        created_at: $data.created_at OR time::now(),
        updated_at: $data.updated_at OR time::now()
    };
};

-- ============================================
-- SAMPLE QUERIES
-- ============================================

-- Get project with all its tasks
-- SELECT *, 
--     (SELECT * FROM archon_tasks WHERE project_id = $parent.id ORDER BY task_order) AS tasks
-- FROM archon_projects:project_id;

-- Get project with linked sources using graph traversal
-- SELECT *, 
--     ->links_to->archon_sources AS sources
-- FROM archon_projects:project_id;

-- Get all tasks in a specific status for a project
-- SELECT * FROM archon_tasks 
-- WHERE project_id = archon_projects:project_id 
--     AND status = 'todo' 
--     AND archived = false
-- ORDER BY task_order;

-- Create a project-source relationship
-- RELATE archon_projects:project_id->links_to->archon_sources:source_id
-- SET linked_at = time::now(), 
--     created_by = 'user',
--     notes = 'technical';