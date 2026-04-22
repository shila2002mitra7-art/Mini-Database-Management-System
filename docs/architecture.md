# Architecture Overview

## System Architecture

The Mini DBMS v2.0 follows a layered architecture inspired by real-world database management systems. Each layer has a well-defined responsibility and communicates with adjacent layers through clean interfaces.

```
┌─────────────────────────────────────────────────────┐
│                   CLI Interface                      │
│                    (main.py)                          │
├─────────────────────────────────────────────────────┤
│                   SQL Parser                         │
│              (src/parser/sql_parser.py)               │
├─────────────────────────────────────────────────────┤
│                 Query Executor                       │
│           (src/executor/query_executor.py)            │
│   ┌───────────┬────────────┬──────────────────┐     │
│   │ JOIN Proc │ GROUP BY   │ ORDER BY         │     │
│   │           │ Aggregates │ Sorting          │     │
│   └───────────┴────────────┴──────────────────┘     │
├──────────────┬──────────────────────────────────────┤
│ Lock Manager │         Storage Engine                │
│  (S/X Locks) │   (src/storage/storage_engine.py)     │
│  (Deadlock)  │                                       │
├──────────────┼──────────────┬───────────────────────┤
│              │ Index Manager │                       │
│              │ B+ Tree/Hash  │   Buffer Pool         │
│              │               │   (LRU Cache)         │
├──────────────┴──────────────┴───────────────────────┤
│              Schema Manager                          │
│         (src/storage/schema_manager.py)               │
├─────────────────────────────────────────────────────┤
│              Disk Manager                            │
│         (src/disk/disk_manager.py)                    │
│         Page-based Binary Storage                    │
├─────────────────────────────────────────────────────┤
│              File System (OS)                        │
│         data/tables/*.json  data/pages/*.db          │
└─────────────────────────────────────────────────────┘
```

## Data Flow

### Query Execution Flow

```
User types SQL query
        │
        ▼
   ┌─────────┐
   │ CLI     │  Reads input, handles special commands
   └────┬────┘
        │
        ▼
   ┌─────────┐
   │ Parser  │  Tokenizes SQL → structured AST dictionary
   └────┬────┘
        │
        ▼
   ┌──────────────┐
   │Lock Manager  │  Acquires S or X locks for the transaction
   └────┬─────────┘
        │
        ▼
   ┌──────────────┐
   │ Executor     │  Routes to handler: SELECT, INSERT, UPDATE, etc.
   │              │  Handles JOINs, GROUP BY, ORDER BY
   └────┬─────────┘
        │
        ▼
   ┌──────────────┐
   │Storage Engine│  Reads/writes data, manages indexes
   └────┬─────────┘
        │
        ▼
   ┌──────────────┐
   │ Buffer Pool  │  LRU page cache → reduces disk reads
   └────┬─────────┘
        │
        ▼
   ┌──────────────┐
   │ Disk Manager │  Binary page I/O → file system
   └──────────────┘
```

### INSERT Flow (Detailed)

1. Parser extracts table name and values
2. Lock Manager acquires **exclusive** lock on the table
3. Schema Manager validates data types and column count
4. Storage Engine appends row to JSON file + page-based file
5. All relevant indexes (B+ Tree / Hash) are updated
6. Lock Manager releases the lock

### SELECT Flow (Detailed)

1. Parser extracts columns, table, WHERE, GROUP BY, ORDER BY, JOINs
2. Lock Manager acquires **shared** lock on all involved tables
3. Main table rows are loaded from storage
4. If JOINs exist: nested loop join combines rows from multiple tables
5. Complex WHERE tree is evaluated recursively (AND/OR/NOT/LIKE/IN/...)
6. If GROUP BY: rows are grouped and aggregates are computed
7. Column projection selects output columns
8. ORDER BY sorts the final result
9. Lock Manager releases all locks

## Directory Structure

```
mini-db-engine/
├── main.py                    # CLI entry point
├── demo.py                    # Feature demonstration script
├── README.md                  # Project overview
├── docs/                      # Documentation
│   ├── architecture.md        # This file
│   ├── buffer_pool.md         # Buffer pool documentation
│   ├── concurrency.md         # Concurrency control docs
│   ├── disk_manager.md        # Disk storage docs
│   ├── indexes.md             # B+ Tree & Hash Index docs
│   ├── parser.md              # SQL parser docs
│   ├── query_executor.md      # Query executor docs
│   └── sql_reference.md       # SQL syntax reference
├── src/
│   ├── __init__.py
│   ├── buffer/
│   │   ├── __init__.py
│   │   └── buffer_pool.py     # LRU buffer pool manager
│   ├── concurrency/
│   │   ├── __init__.py
│   │   └── lock_manager.py    # Lock manager with deadlock detection
│   ├── disk/
│   │   ├── __init__.py
│   │   └── disk_manager.py    # Page-based disk storage
│   ├── executor/
│   │   ├── __init__.py
│   │   └── query_executor.py  # Enhanced query executor
│   ├── index/
│   │   ├── __init__.py
│   │   ├── bplus_tree.py      # B+ Tree index
│   │   └── hash_index.py      # Extensible hash index
│   ├── parser/
│   │   ├── __init__.py
│   │   └── sql_parser.py      # SQL parser
│   ├── storage/
│   │   ├── __init__.py
│   │   ├── schema_manager.py  # Schema & catalog manager
│   │   └── storage_engine.py  # Unified storage engine
│   └── utils/
│       ├── __init__.py
│       └── table_formatter.py # ASCII table formatting
└── data/                      # Runtime data (auto-created)
    ├── schemas/               # Table schema JSON files
    ├── tables/                # Table data JSON files
    ├── pages/                 # Page-based binary files (.db)
    └── indexes/               # Persisted index files (.idx)
```

## Design Principles

1. **Layered Architecture**: Each module has a single responsibility and clear boundaries.
2. **No External Dependencies**: Built entirely on the Python 3.8+ standard library.
3. **Backward Compatibility**: JSON storage is maintained alongside binary page storage.
4. **Extensibility**: New index types, lock modes, or SQL features can be added by extending the relevant module.
5. **Educational Focus**: Code is written to be readable and well-documented, making it suitable for learning DBMS internals.
