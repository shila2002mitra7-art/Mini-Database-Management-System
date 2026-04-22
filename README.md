# Mini Relational Database Management System (DBMS) v2.0

A simplified yet powerful Relational Database Management System (DBMS) built in Python, mimicking core database functionalities typical of engines like MySQL or PostgreSQL.

## Features

### Core Database Operations
- **Table Management**: `CREATE TABLE`, `DROP TABLE`
- **Data Manipulation**: `INSERT`, `UPDATE`, `DELETE`
- **Query Processing**: `SELECT` with column projection and filtering

### Advanced Query Processing
- **Complex WHERE Clauses**: `AND`, `OR`, `NOT`, `LIKE`, `IN`, `BETWEEN`, `IS NULL`, `IS NOT NULL`, nested conditions with parentheses
- **GROUP BY**: With aggregate functions `COUNT`, `SUM`, `AVG`, `MIN`, `MAX`
- **ORDER BY**: Multi-column sorting with `ASC`/`DESC`
- **JOINs**: `INNER JOIN`, `LEFT JOIN`, `CROSS JOIN`

### Storage & Performance
- **Buffer Pool Manager**: LRU-based page caching to minimize disk I/O
- **Disk Storage Manager**: Page-based binary storage with fixed-size 4KB pages
- **B+ Tree Index**: For fast range and equality lookups with O(log n) search
- **Hash Index**: For O(1) average-case equality lookups
- **Index Management**: `CREATE INDEX` / `DROP INDEX` with BTREE or HASH type

### Concurrency Control
- **Lock Manager**: Shared (S) and Exclusive (X) locks
- **Table-Level Locking**: Automatic lock acquisition per transaction
- **Deadlock Detection**: Wait-for graph cycle detection
- **Transaction Management**: Automatic begin/commit/rollback

### Persistent Storage
- All schemas and data are persistently stored on disk across sessions
- Dual storage: JSON-based (backward compatible) + page-based binary files

### Interactive CLI
- `mini-db>` interactive prompt with multi-line query support
- `SHOW TABLES`, `SHOW STATS`, `SHOW LOCKS` system commands
- `HELP` command with comprehensive syntax reference

## Architecture

```
src/
├── buffer/
│   └── buffer_pool.py       # LRU buffer pool manager
├── concurrency/
│   └── lock_manager.py      # Lock manager with S/X locks & deadlock detection
├── disk/
│   └── disk_manager.py      # Page-based disk storage manager
├── executor/
│   └── query_executor.py    # Enhanced query executor (JOIN, GROUP BY, ORDER BY)
├── index/
│   ├── bplus_tree.py        # B+ Tree index implementation
│   └── hash_index.py        # Extensible hash index implementation
├── parser/
│   └── sql_parser.py        # SQL parser (complex WHERE, aggregates, JOINs)
├── storage/
│   ├── schema_manager.py    # Schema management & validation
│   └── storage_engine.py    # Storage engine integrating all components
└── utils/
    └── table_formatter.py   # ASCII table formatter
```

### How It Works
1. **User Input / CLI**: User enters SQL commands through the interactive CLI
2. **SQL Parser**: Tokenizes and parses SQL into an AST (supporting complex expressions)
3. **Lock Manager**: Acquires appropriate locks (S/X) before execution
4. **Query Executor**: Plans and executes queries, handling JOINs, GROUP BY, ORDER BY
5. **Buffer Pool**: Caches pages in memory using LRU eviction policy
6. **Storage Engine**: Coordinates between indexes, disk storage, and page cache
7. **Index Manager**: Uses B+ trees and hash indexes for accelerated lookups
8. **Table Formatter**: Renders results as formatted ASCII tables

## How to Run

### Prerequisites
- Python 3.8+ (Standard Library only, no external dependencies)

### 1. Run the Demo (Recommended Quick Start)
```bash
python demo.py
```
This showcases all features: complex WHERE, GROUP BY, ORDER BY, JOINs, indexes, and system stats.

### 2. Run the Interactive CLI
```bash
python main.py
```

### Example Queries

```sql
-- Table management
CREATE TABLE users (id INT, name VARCHAR, age INT, score FLOAT);
DROP TABLE users;

-- Data manipulation
INSERT INTO users VALUES (1, 'Alice', 25, 95.5);
UPDATE users SET score = 98.0 WHERE id = 1;
DELETE FROM users WHERE age < 18;

-- Complex WHERE
SELECT * FROM users WHERE age > 20 AND score >= 90;
SELECT * FROM users WHERE score BETWEEN 80 AND 100;
SELECT * FROM users WHERE (age > 25 OR score > 90) AND name != 'Bob';

-- GROUP BY with aggregates
SELECT department, COUNT(*), AVG(salary), MAX(salary) FROM employees GROUP BY department;

-- ORDER BY
SELECT * FROM users ORDER BY score DESC, name ASC;

-- JOINs
SELECT u.name, o.product FROM users INNER JOIN orders ON users.id = orders.user_id;
SELECT d.name, e.name FROM departments LEFT JOIN employees ON departments.id = employees.dept_id;

-- Index management
CREATE INDEX idx_age ON users (age) USING BTREE;
CREATE INDEX idx_name ON users (name) USING HASH;
DROP INDEX idx_age ON users;

-- System commands
SHOW TABLES;
SHOW STATS;
SHOW LOCKS;
HELP;
EXIT;
```

## Tech Stack
- **Language**: Python 3.8+ (Standard Library only)
- **Storage**: Dual-layer (JSON + page-based binary files)
- **Indexing**: In-memory B+ Tree and Hash indexes with disk persistence
- **Concurrency**: Threading-based lock manager
- **Interface**: Interactive CLI
