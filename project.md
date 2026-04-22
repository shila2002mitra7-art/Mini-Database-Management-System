# Mini Relational Database Management System (DBMS) Project Plan

## Overview
This project is a simplified Relational Database Management System (DBMS) that mimics core database functionalities typical of engines like MySQL or PostgreSQL. 

### What It Does
- **Table Management**: Allows creating custom tables with specific schemas (`CREATE TABLE`) and removing them (`DROP TABLE`).
- **Data Manipulation**: Supports inserting new records (`INSERT`), updating existing records (`UPDATE`), and deleting records (`DELETE`).
- **Query Processing**: Enables querying data with specific column selection and conditional filtering using `WHERE` clauses (`SELECT`).
- **Persistent Storage**: All schemas and data records are persistently stored on disk across sessions.
- **Interactive Interface**: Provides an interactive Command Line Interface (CLI) to input SQL-like queries and view tabular results.

### How It Works
The architecture mimics a traditional RDBMS engine operating sequentially:
1. **User Input / CLI**: The user enters an SQL command through the CLI.
2. **SQL Parser**: Extracts the command type and variables (table names, columns, conditions) using Regular Expressions (Regex).
3. **Query Executor**: Coordinates the action by deciding what needs to be verified and executed.
4. **Schema Manager**: Validates queries against the table's schema, enforcing correct data types (INT, FLOAT, VARCHAR, BOOL).
5. **Storage Engine**: Translates the execution goals into file-system operations, storing and retrieving data sets encoded in JSON format.
6. **Table Formatter**: Parses the executed result rows back into a formatted ASCII table on the terminal.

### Tech Stack Used
- **Programming Language**: Python 3.8+ (Standard Library only, without external dependencies).
- **Storage Layer**: File-System base, utilizing JSON representations.
- **Interface**: Python CLI.

### Purpose
The main purpose of this project is educational. It serves as a comprehensive tool to understand under-the-hood functioning of database systems ranging from parsing a string of SQL text, validating data against stored definitions, to handling the manipulation and retrieval of persistent bits on physical storage.

---

## Development Plan (Phased Execution)

*Assuming the project is to be developed from scratch, the development plan relies on the following phased approach:*

### Phase 1: Planning and Storage Foundation
- **Objective**: Establish the directory structure and implement the durable storage layer.
- **Tasks**:
  - Setup core directories: `src/parser`, `src/executor`, `src/storage`, `src/utils`.
  - Implement **StorageEngine** (`src/storage/storage_engine.py`): Write JSON read/write handlers to persist schemas and data in a `data/` directory.
  - Implement **SchemaManager** (`src/storage/schema_manager.py`): Add capabilities to load schemas, define tables, validate types (INT, FLOAT, VARCHAR, BOOL) and ensure column integrity.

### Phase 2: SQL Parsing Engine
- **Objective**: Convert raw SQL string inputs into structured, actionable JSON/dictionary objects.
- **Tasks**:
  - Implement **SQLParser** (`src/parser/sql_parser.py`): Build Regex mechanisms to identify commands like `CREATE`, `DROP`, `INSERT`, `SELECT`, `UPDATE`, and `DELETE`.
  - Develop parsing algorithms to extract `WHERE` clauses, variable assignments (`SET`), and multiple inserted values gracefully converting types where necessary.

### Phase 3: Query Execution Logic
- **Objective**: Validate, orchestrate, and apply logic between the Storage and the parsed SQL object.
- **Tasks**:
  - Implement **QueryExecutor** (`src/executor/query_executor.py`): Connect the parser output with the Schema & Storage layers.
  - Add logic to handle `CREATE TABLE` and `DROP TABLE` correctly assigning files.
  - Implement data retrieval scanning (`SELECT`) supporting `WHERE` filters (`=`, `!=`, `<`, `>`, `<=`, `>=`).
  - Introduce record modifications (`INSERT`, `UPDATE`, `DELETE`) with type-safe operations ensuring JSON files are synchronized.

### Phase 4: Interface and Presentation Layer
- **Objective**: Establish user interactability and beautify data outcomes.
- **Tasks**:
  - Implement **TableFormatter** (`src/utils/table_formatter.py`): A utility to process dictionary list data into structured ASCII tables.
  - Create the Interactive Prompt (`main.py`): Launch an infinite loop listening for user input, handling multiple-line inputs and processing exit signals.
  - Build `demo.py`: Deliver an out-of-the-box demonstration script mapping out a Library Management scenario for quick-start validation.

---

## How to Run This Project

### 1. Run the Demo (Recommended Quick Start)
To launch a pre-configured scenario that will create dummy tables (e.g., books, members), insert mock data, and execute test queries showing off the capabilities automatically:
```bash
python demo.py
```
*(Note: Running this will wipe existing tables and reset the `data/` directory configuration.)*

### 2. Run the Interactive CLI
To launch the interactive mini-database query environment where you can freely type custom SQL commands:
```bash
python main.py
```
You will immediately be greeted with a `mini-db>` prompt.

**Try inserting this block as a test:**
```sql
CREATE TABLE users (id INT, name VARCHAR, age INT, active BOOL);
INSERT INTO users VALUES (1, 'Alice', 25, TRUE);
INSERT INTO users VALUES (2, 'Bob', 19, FALSE);
SELECT * FROM users WHERE age > 20;
```

**Commands to manage environment:**
- To see all existing tables, run: `SHOW TABLES;`
- To get syntax help, run: `HELP;`
- To leave the CLI safely, run: `EXIT;` or `QUIT;`
