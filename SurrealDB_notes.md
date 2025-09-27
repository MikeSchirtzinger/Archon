# SurrealDB & SurrealQL Reference Guide

## Table of Contents
1. [Overview](#overview)
2. [Architecture](#architecture)
3. [SurrealQL Syntax](#surrealql-syntax)
4. [Data Types](#data-types)
5. [Schema Definition](#schema-definition)
6. [Authentication & Permissions](#authentication--permissions)
7. [Advanced Features](#advanced-features)
8. [Best Practices](#best-practices)

---

## Overview

SurrealDB is a native, open-source, **multi-model database** that combines the capabilities of relational, document, graph, time-series, vector search, and geospatial models in a single platform. Built in Rust for performance and memory safety, it can scale from embedded IoT devices to distributed enterprise clusters.

### Key Features
- **Multi-Model**: Support for multiple data models with a single query language
- **ACID Compliant**: Full transactional support across tables and records
- **Real-time**: Live queries with WebSocket support for reactive applications
- **Schemaless or Schemafull**: Flexible schema options per table
- **Built-in Authentication**: Row-level security without backend code
- **Graph Capabilities**: Native graph traversal with RELATE statements

---

## Architecture

### Storage Layers

#### 1. In-Memory Mode
```bash
surreal start memory
```
- Single-node, memory-only runtime
- Multi-reader, single-writer
- Ideal for testing and small datasets

#### 2. Embedded Mode (RocksDB)
```bash
surreal start file:path/to/db
```
- Uses RocksDB for persistent storage
- High performance key-value store
- Suitable for single-machine deployments

#### 3. Distributed Mode (TiKV)
```bash
surreal start tikv://nodes
```
- Horizontally scalable with TiKV
- ACID compliance with distributed transactions
- Petabyte-scale without sharding

### Query Processing Pipeline
1. **Parser**: Analyzes SurrealQL syntax
2. **Executor**: Plans query execution
3. **Iterator**: Processes records efficiently
4. **Document Processor**: Handles final transformations

---

## SurrealQL Syntax

### Basic CRUD Operations

#### SELECT
```sql
-- Basic select
SELECT * FROM person;

-- With conditions
SELECT name, age FROM person WHERE age >= 18;

-- Multiple tables
SELECT * FROM article, post WHERE name CONTAINS 'SurrealDB';

-- With computed fields
SELECT name, age, age * 2 AS double_age FROM person;

-- Graph traversal
SELECT *, ->bought->product AS purchases FROM person;
```

#### CREATE
```sql
-- Create with specific ID
CREATE person:john SET 
    name = "John Doe",
    age = 30,
    email = "john@example.com";

-- Create with random ID
CREATE person SET name = "Jane Doe";

-- Create multiple records
CREATE person [
    { name: "Alice", age: 25 },
    { name: "Bob", age: 35 }
];
```

#### UPDATE
```sql
-- Update specific record
UPDATE person:john SET age = 31;

-- Update with condition
UPDATE person SET verified = true WHERE email IS NOT NULL;

-- Increment value
UPDATE account:main SET balance += 100;

-- Add to array
UPDATE person:john SET tags += ["developer"];
```

#### DELETE
```sql
-- Delete specific record
DELETE person:john;

-- Delete with condition
DELETE person WHERE age < 18;

-- Delete all records in table
DELETE person;
```

### INSERT Statement
```sql
-- Basic insert
INSERT INTO person {
    id: "mary",
    name: "Mary Smith",
    age: 28
};

-- Bulk insert
INSERT INTO person [
    { name: "Tom", age: 45 },
    { name: "Lisa", age: 32 }
];

-- Insert with IGNORE (skip duplicates)
INSERT IGNORE INTO person [
    { id: "john", name: "John" },  -- Will be ignored if exists
    { id: "jane", name: "Jane" }
];
```

### RELATE Statement (Graph Edges)
```sql
-- Create relationship
RELATE person:john->likes->person:jane
    SET rating = 10,
        since = time::now();

-- Create with existing records
CREATE person:alice, person:bob;
RELATE person:alice->follows->person:bob;

-- Query relationships
SELECT *, ->likes->person AS liked_people FROM person:john;
SELECT *, <-likes<-person AS liked_by FROM person:jane;

-- Complex graph traversal
SELECT * FROM person:john->likes->person->lives_in->city;
```

### DEFINE Statements

#### DEFINE TABLE
```sql
-- Schemaless table (default)
DEFINE TABLE product SCHEMALESS;

-- Schemafull table (strict schema)
DEFINE TABLE user SCHEMAFULL;

-- Table as view
DEFINE TABLE active_users AS 
    SELECT * FROM user WHERE active = true;

-- Relation table
DEFINE TABLE likes TYPE RELATION;
```

#### DEFINE FIELD
```sql
-- Basic field definition
DEFINE FIELD name ON user TYPE string;

-- With validation
DEFINE FIELD email ON user TYPE string 
    ASSERT string::is::email($value);

-- With default value
DEFINE FIELD created_at ON user 
    VALUE time::now() READONLY;

-- Computed field
DEFINE FIELD full_name ON user 
    VALUE string::concat(first_name, ' ', last_name);

-- With permissions
DEFINE FIELD password ON user TYPE string
    PERMISSIONS FOR select NONE;
```

#### DEFINE INDEX
```sql
-- Simple index
DEFINE INDEX idx_email ON user FIELDS email;

-- Unique index
DEFINE INDEX idx_username ON user FIELDS username UNIQUE;

-- Composite index
DEFINE INDEX idx_name ON user FIELDS first_name, last_name;

-- Full-text search index
DEFINE INDEX idx_content ON article FIELDS title, content SEARCH;
```

### LIVE Queries
```sql
-- Live select (returns UUID for subscription)
LIVE SELECT * FROM person;

-- With filter
LIVE SELECT * FROM order WHERE status = "pending";

-- With DIFF mode (returns JSON patches)
LIVE SELECT DIFF FROM product;

-- Kill live query
KILL "b87cbb0d-ca15-4f0a-8f86-caa680672aa5";
```

### Transactions
```sql
-- Begin transaction
BEGIN;

-- Multiple operations
CREATE account:one SET balance = 100;
CREATE account:two SET balance = 50;
UPDATE account:one SET balance -= 25;
UPDATE account:two SET balance += 25;

-- Commit transaction
COMMIT;

-- Or rollback
CANCEL;
```

---

## Data Types

### Primitive Types
```sql
-- Boolean
true, false

-- Numbers
42              -- Integer
3.14159         -- Float  
99999999999n    -- Decimal (arbitrary precision)

-- Strings
"Hello World"
'Single quotes'

-- None/Null
NULL, NONE
```

### Complex Types
```sql
-- Arrays
[1, 2, 3]
["red", "green", "blue"]

-- Objects
{ name: "John", age: 30 }

-- Sets (unique values)
DEFINE FIELD tags ON post TYPE set<string>;
```

### Special Types

#### UUID
```sql
-- Generate UUID
CREATE user SET id = uuid();

-- Type casting
SELECT type::uuid("550e8400-e29b-41d4-a716-446655440000");
```

#### Record IDs
```sql
-- Table:id format
person:john
article:surreal
user:⟨uuid()⟩

-- Record links
DEFINE FIELD author ON article TYPE record<person>;
```

#### Datetime & Duration
```sql
-- Datetime
"2024-01-15T09:30:00Z"
time::now()

-- Duration
1h30m45s
2w3d      -- 2 weeks, 3 days

-- Date arithmetic
SELECT * FROM event 
WHERE start_time > time::now() - 7d;
```

#### Geometry
```sql
-- Point (longitude, latitude)
DEFINE FIELD location ON store TYPE geometry<point>;
CREATE store SET location = (51.5074, 0.1278);

-- LineString
DEFINE FIELD route ON trip TYPE geometry<linestring>;

-- Polygon
DEFINE FIELD area ON region TYPE geometry<polygon>;

-- Spatial queries
SELECT * FROM store 
WHERE geo::distance(location, (51.5, 0.0)) < 10km;
```

### Type Checking & Casting
```sql
-- Type checking
type::is::string($value)
type::is::number($value)
type::is::array($value)
type::is::record($value)

-- Type casting
<string> 123        -- "123"
<number> "456"      -- 456
<datetime> "2024-01-15"
<duration> "1h30m"
```

---

## Schema Definition

### Table Configuration
```sql
-- Schemafull with permissions
DEFINE TABLE user SCHEMAFULL
    PERMISSIONS
        FOR select WHERE published = true OR author = $auth.id
        FOR create, update WHERE $auth.role = "admin"
        FOR delete NONE;

-- Drop table (for views/caching)
DEFINE TABLE temp_data DROP;

-- Table with default values
DEFINE TABLE post SCHEMALESS
    PERMISSIONS FOR select WHERE published = true;
```

### Field Constraints
```sql
-- Required field
DEFINE FIELD username ON user TYPE string 
    ASSERT $value != NONE;

-- Min/Max length
DEFINE FIELD password ON user TYPE string
    ASSERT string::len($value) >= 8;

-- Enum values
DEFINE FIELD status ON order TYPE string
    ASSERT $value IN ["pending", "processing", "completed"];

-- Array constraints
DEFINE FIELD tags ON article TYPE array<string>
    ASSERT array::len($value) <= 10;

-- Nested object validation
DEFINE FIELD address ON user TYPE object
    ASSERT $value.city != NONE AND $value.country != NONE;
```

### Advanced Schema Patterns
```sql
-- Computed fields with validation
DEFINE FIELD age ON person TYPE number
    ASSERT $value >= 0 AND $value <= 150;

DEFINE FIELD adult ON person 
    VALUE $this.age >= 18;

-- Readonly timestamp
DEFINE FIELD created_at ON TABLE user 
    VALUE time::now() 
    READONLY;

-- Auto-increment ID
DEFINE FIELD id ON product 
    VALUE fn::increment("product_sequence");

-- Virtual fields (computed on select)
DEFINE FIELD full_address ON user
    VALUE string::join(", ", [
        $this.street,
        $this.city,
        $this.country
    ]);
```

---

## Authentication & Permissions

### System Users
```sql
-- Root user (full access)
DEFINE USER root ON ROOT 
    PASSWORD "SecurePassword123!" 
    ROLES OWNER;

-- Namespace user
DEFINE USER admin ON NAMESPACE 
    PASSWORD "AdminPass456!" 
    ROLES EDITOR;

-- Database user
DEFINE USER app ON DATABASE 
    PASSWORD "AppPass789!" 
    ROLES VIEWER;
```

### JWT Authentication
```sql
-- Define JWT access with HMAC
DEFINE ACCESS token_name ON DATABASE TYPE JWT
    ALGORITHM HS512
    KEY "your-secret-key-here";

-- With RSA public key
DEFINE ACCESS api_access ON DATABASE TYPE JWT
    ALGORITHM RS256
    KEY "-----BEGIN PUBLIC KEY-----
    MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEA...
    -----END PUBLIC KEY-----";

-- With JWKS URL (for Auth0, AWS Cognito, etc.)
DEFINE ACCESS external_auth ON DATABASE TYPE JWT
    URL "https://your-domain.auth0.com/.well-known/jwks.json";
```

### Record-Based Authentication
```sql
-- User table with authentication
DEFINE TABLE user SCHEMAFULL
    PERMISSIONS 
        FOR select, update WHERE id = $auth.id
        FOR delete NONE;

DEFINE FIELD email ON user TYPE string 
    ASSERT string::is::email($value);
DEFINE FIELD password ON user TYPE string;

-- Define access method
DEFINE ACCESS user_auth ON DATABASE TYPE RECORD
    SIGNUP (
        CREATE user CONTENT {
            email: $email,
            password: crypto::argon2::generate($password),
            created_at: time::now()
        }
    )
    SIGNIN (
        SELECT * FROM user 
        WHERE email = $email 
        AND crypto::argon2::compare(password, $password)
    )
    DURATION FOR SESSION 24h
    DURATION FOR TOKEN 15m;
```

### Table Permissions
```sql
-- Public read, authenticated write
DEFINE TABLE blog_post SCHEMALESS
    PERMISSIONS
        FOR select WHERE published = true
        FOR create, update WHERE $auth != NONE
        FOR delete WHERE author = $auth.id OR $auth.role = "admin";

-- Row-level security
DEFINE TABLE private_note SCHEMAFULL
    PERMISSIONS
        FOR select WHERE owner = $auth.id
        FOR create WHERE $auth != NONE
        FOR update, delete WHERE owner = $auth.id;

-- Field-level permissions
DEFINE FIELD salary ON employee TYPE number
    PERMISSIONS
        FOR select WHERE $auth.id = id OR $auth.role = "hr"
        FOR update WHERE $auth.role = "hr";
```

---

## Advanced Features

### Functions

#### Database Functions
```sql
-- Array functions
array::len([1, 2, 3])                    -- 3
array::distinct([1, 1, 2, 3])            -- [1, 2, 3]
array::flatten([[1, 2], [3, 4]])         -- [1, 2, 3, 4]

-- String functions
string::len("hello")                      -- 5
string::lowercase("HELLO")                -- "hello"
string::split("a,b,c", ",")              -- ["a", "b", "c"]

-- Math functions
math::round(3.14159, 2)                   -- 3.14
math::sqrt(16)                            -- 4
math::rand()                              -- Random 0-1

-- Time functions
time::now()
time::day("2024-01-15")                  -- 15
time::format(time::now(), "%Y-%m-%d")

-- Crypto functions
crypto::md5("text")
crypto::sha256("text")
crypto::argon2::generate("password")
crypto::argon2::compare(hash, "password")
```

#### Custom JavaScript Functions
```sql
-- Define custom function
DEFINE FUNCTION fn::calculate_tax($amount, $rate) {
    return $amount * $rate / 100;
};

-- Use in queries
SELECT price, fn::calculate_tax(price, 20) AS tax FROM product;

-- Complex function with validation
DEFINE FUNCTION fn::validate_age($birthdate) {
    let age = new Date().getFullYear() - new Date($birthdate).getFullYear();
    if (age < 0) throw new Error("Invalid birthdate");
    return age;
};
```

### Events

```sql
-- Table events
DEFINE EVENT user_created ON TABLE user 
WHEN $event = "CREATE" 
THEN (
    CREATE log SET 
        action = "user_created",
        user = $after.id,
        timestamp = time::now()
);

-- Conditional events
DEFINE EVENT stock_alert ON TABLE product
WHEN $after.stock < 10 AND $before.stock >= 10
THEN (
    CREATE notification SET
        type = "low_stock",
        product = $after.id,
        message = "Stock below 10 units"
);
```

### Futures (Async Computations)
```sql
-- Define future
LET $data = SELECT * FROM large_table;

-- Use future result
RETURN $data;

-- Parallel futures
LET $users = (SELECT * FROM user);
LET $posts = (SELECT * FROM post);
RETURN { users: $users, posts: $posts };
```

### Full-Text Search
```sql
-- Define search index
DEFINE INDEX idx_search ON article 
    FIELDS title, content 
    SEARCH ANALYZER ascii;

-- Search queries
SELECT * FROM article 
WHERE title @@ "SurrealDB";

-- With relevance scoring
SELECT *, 
    search::score(1) AS score 
FROM article 
WHERE content @@ "database performance" 
ORDER BY score DESC;
```

---

## Best Practices

### 1. Schema Design
- Use `SCHEMAFULL` for critical tables requiring data integrity
- Define proper indexes for frequently queried fields
- Use computed fields for derived data instead of storing redundantly

### 2. Security
- Always use parameterized queries to prevent injection
- Implement row-level security with PERMISSIONS clauses
- Use crypto functions for sensitive data
- Enable SSL/TLS for production deployments

### 3. Performance
- Use appropriate indexes for query patterns
- Leverage graph RELATE for relationships instead of JOINs
- Use LIVE queries sparingly for real-time features
- Batch operations when possible

### 4. Data Modeling
```sql
-- Good: Use record links for relationships
DEFINE FIELD author ON article TYPE record<person>;

-- Good: Use RELATE for many-to-many
RELATE user:john->follows->user:jane;

-- Good: Use sets for unique collections
DEFINE FIELD tags ON post TYPE set<string>;
```

### 5. Query Optimization
```sql
-- Use projections to limit data transfer
SELECT id, name, email FROM user;

-- Use indexes for WHERE clauses
DEFINE INDEX idx_status ON order FIELDS status;
SELECT * FROM order WHERE status = "pending";

-- Paginate large result sets
SELECT * FROM product LIMIT 10 START 0;
```

### 6. Connection Patterns
```javascript
// JavaScript SDK example
import { Surreal } from 'surrealdb.js';

const db = new Surreal();

// Connect with connection pooling
await db.connect('ws://localhost:8000/rpc', {
    namespace: 'production',
    database: 'app',
    auth: {
        username: 'root',
        password: 'root'
    }
});

// Use transactions for consistency
await db.query('BEGIN');
try {
    await db.query('...');
    await db.query('COMMIT');
} catch (e) {
    await db.query('CANCEL');
}
```

---

## Common Patterns

### Soft Deletes
```sql
DEFINE FIELD deleted_at ON TABLE user TYPE option<datetime>;

-- Soft delete
UPDATE user:john SET deleted_at = time::now();

-- Query active records
SELECT * FROM user WHERE deleted_at = NONE;
```

### Audit Trails
```sql
DEFINE TABLE audit SCHEMAFULL;
DEFINE FIELD action ON audit TYPE string;
DEFINE FIELD record ON audit TYPE record;
DEFINE FIELD changes ON audit TYPE object;
DEFINE FIELD user ON audit TYPE record<user>;
DEFINE FIELD timestamp ON audit VALUE time::now();

-- Create audit on update
DEFINE EVENT audit_trail ON TABLE important_table
WHEN $event = "UPDATE"
THEN (
    CREATE audit SET
        action = "update",
        record = $after.id,
        changes = $before,
        user = $auth.id
);
```

### Multi-Tenancy
```sql
-- Tenant isolation with permissions
DEFINE FIELD tenant_id ON TABLE data TYPE record<tenant>;

DEFINE TABLE data SCHEMAFULL
    PERMISSIONS
        FOR select, update, delete 
        WHERE tenant_id = $auth.tenant_id;
```

---

## CLI Commands

```bash
# Start server
surreal start --bind 0.0.0.0:8000 memory
surreal start --bind 0.0.0.0:8000 file:data.db
surreal start --bind 0.0.0.0:8000 tikv:127.0.0.1:2379

# Import/Export
surreal import --conn http://localhost:8000 --ns test --db test data.surql
surreal export --conn http://localhost:8000 --ns test --db test > backup.surql

# SQL REPL
surreal sql --conn http://localhost:8000 --ns test --db test

# Manage users
surreal is-ready --conn http://localhost:8000
surreal version
```

---

## Resources

- [Official Documentation](https://surrealdb.com/docs)
- [SurrealQL Reference](https://surrealdb.com/docs/surrealql)
- [JavaScript SDK](https://surrealdb.com/docs/integration/sdks/javascript)
- [GitHub Repository](https://github.com/surrealdb/surrealdb)
- [Discord Community](https://discord.gg/surrealdb)