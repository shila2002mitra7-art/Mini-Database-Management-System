"""
Mini Relational Database Management System (DBMS)
Main CLI entry point.
Enhanced with buffer pool, indexing, concurrency control, and advanced SQL support.
"""

import sys
from src.parser.sql_parser import SQLParser
from src.storage.storage_engine import StorageEngine
from src.storage.schema_manager import SchemaManager
from src.executor.query_executor import QueryExecutor
from src.utils.table_formatter import TableFormatter
from src.concurrency.lock_manager import LockManager


class MiniDBMS:
    """Main DBMS class with CLI interface."""

    VERSION = "2.0"

    def __init__(self):
        """Initialize the DBMS components."""
        self.parser = SQLParser()
        self.storage = StorageEngine(use_buffer_pool=True, buffer_pool_size=64)
        self.schema = SchemaManager()
        self.lock_manager = LockManager(deadlock_detection=True)
        self.executor = QueryExecutor(self.storage, self.schema, self.lock_manager)
        self.formatter = TableFormatter()

    def start(self):
        """Start the interactive CLI."""
        print(f"Mini DBMS v{self.VERSION}")
        print("Enhanced Engine: Buffer Pool | B+ Tree & Hash Indexes | Concurrency Control")
        print("Type 'EXIT' or 'QUIT' to exit")
        print("Type 'HELP' for available commands")
        print("Type 'SHOW TABLES' to list all tables")
        print("Type 'SHOW STATS' to view buffer pool statistics")
        print()

        while True:
            try:
                # Read query
                query = self._read_query()

                if not query:
                    continue

                # Check for special commands
                upper_query = query.upper().strip()

                if upper_query in ['EXIT', 'QUIT']:
                    self.storage.flush()
                    print("Goodbye!")
                    break

                if upper_query == 'HELP':
                    self._show_help()
                    continue

                if upper_query == 'SHOW TABLES':
                    self._show_tables()
                    continue

                if upper_query == 'SHOW STATS':
                    self._show_stats()
                    continue

                if upper_query == 'SHOW LOCKS':
                    self._show_locks()
                    continue

                # Parse and execute query
                self._execute_query(query)

            except KeyboardInterrupt:
                print("\nGoodbye!")
                break
            except Exception as e:
                print(f"Error: {e}")

    def _read_query(self) -> str:
        """Read a SQL query from user input."""
        query = input("mini-db> ").strip()

        # Handle multi-line queries (ending with semicolon)
        while query and not query.endswith(';'):
            line = input("      -> ").strip()
            query += " " + line

        # Remove trailing semicolon
        if query.endswith(';'):
            query = query[:-1].strip()

        return query

    def _execute_query(self, query: str):
        """Parse and execute a SQL query."""
        try:
            # Parse query
            parsed_query = self.parser.parse(query)

            # Execute query
            result = self.executor.execute(parsed_query)

            # Display result
            if result['success']:
                if 'rows' in result:
                    # SELECT query - display table
                    if result['rows']:
                        table = self.formatter.format_table(
                            result['columns'],
                            result['rows']
                        )
                        print(table)
                    print(result['message'])
                else:
                    # Other queries - display message
                    print(result['message'])
            else:
                print(f"Error: {result.get('message', 'Unknown error')}")

        except Exception as e:
            print(f"Error: {e}")

    def _show_help(self):
        """Display help information."""
        help_text = """
Available Commands:
-------------------

=== TABLE MANAGEMENT ===
CREATE TABLE table_name (col1 TYPE1, col2 TYPE2, ...);
  - Supported types: INT, FLOAT, VARCHAR, BOOL

DROP TABLE table_name;

=== DATA MANIPULATION ===
INSERT INTO table_name VALUES (val1, val2, ...);

UPDATE table_name SET col1=val1 [WHERE condition];

DELETE FROM table_name [WHERE condition];

=== QUERIES ===
SELECT col1, col2 FROM table_name [WHERE ...] [GROUP BY ...] [ORDER BY ...];
  - Use * to select all columns

--- WHERE Clause (supports complex conditions) ---
  WHERE col = value
  WHERE col > value AND col2 < value
  WHERE col = value OR col2 = value
  WHERE NOT col = value
  WHERE col LIKE 'pattern%'
  WHERE col IN (val1, val2, val3)
  WHERE col BETWEEN val1 AND val2
  WHERE col IS NULL / IS NOT NULL
  WHERE (col1 > 10 AND col2 = 'A') OR col3 < 5

--- GROUP BY with Aggregates ---
  SELECT col, COUNT(*), SUM(col2), AVG(col3) FROM table GROUP BY col;
  Aggregates: COUNT, SUM, AVG, MIN, MAX

--- ORDER BY ---
  SELECT * FROM table ORDER BY col1 ASC, col2 DESC;

--- JOINs ---
  SELECT * FROM t1 INNER JOIN t2 ON t1.id = t2.t1_id;
  SELECT * FROM t1 LEFT JOIN t2 ON t1.id = t2.t1_id;
  SELECT * FROM t1 CROSS JOIN t2 ON t1.id = t2.t1_id;

=== INDEXING ===
CREATE INDEX idx_name ON table_name (column) [USING BTREE|HASH];
DROP INDEX idx_name ON table_name;

=== SYSTEM ===
SHOW TABLES;   - List all tables
SHOW STATS;    - Buffer pool statistics
SHOW LOCKS;    - Active lock information
HELP;          - This help message
EXIT / QUIT;   - Exit the DBMS

Examples:
---------
CREATE TABLE users (id INT, name VARCHAR, age INT, score FLOAT);
INSERT INTO users VALUES (1, 'Alice', 25, 95.5);
SELECT * FROM users WHERE age > 20 AND score >= 90;
SELECT age, COUNT(*), AVG(score) FROM users GROUP BY age;
SELECT * FROM users ORDER BY age DESC;
CREATE INDEX idx_age ON users (age) USING BTREE;
"""
        print(help_text)

    def _show_tables(self):
        """Display all tables in the database."""
        tables = self.schema.list_tables()

        if not tables:
            print("No tables found.")
            return

        print(f"\nTables ({len(tables)}):")
        print("-" * 60)
        for table in tables:
            schema = self.schema.get_schema(table)
            columns = [f"{col['name']} {col['type']}" for col in schema['columns']]
            row_count = self.storage.get_row_count(table)

            # Show index info
            indexed_cols = []
            if table in self.storage._indexes:
                for col_name in self.storage._indexes[table]:
                    idx_type = self.storage.get_index_type(table, col_name) or "?"
                    indexed_cols.append(f"{col_name}[{idx_type}]")

            idx_str = f" | Indexes: {', '.join(indexed_cols)}" if indexed_cols else ""
            print(f"  {table} ({', '.join(columns)}) - {row_count} row(s){idx_str}")
        print()

    def _show_stats(self):
        """Display buffer pool and system statistics."""
        stats = self.storage.get_buffer_stats()
        print("\nBuffer Pool Statistics:")
        print("-" * 40)
        for key, value in stats.items():
            print(f"  {key}: {value}")
        print()

    def _show_locks(self):
        """Display active lock information."""
        info = self.lock_manager.get_lock_info()
        print("\nLock Manager Info:")
        print("-" * 40)
        print(f"  Active resources: {info['active_resources']}")
        print(f"  Active transactions: {info['active_transactions']}")
        if info['resources']:
            for resource, details in info['resources'].items():
                print(f"  [{resource}]")
                print(f"    Granted: {details['granted']}")
                print(f"    Waiting: {details['waiting']}")
        else:
            print("  No active locks.")
        print()


def main():
    """Main entry point."""
    dbms = MiniDBMS()
    dbms.start()


if __name__ == "__main__":
    main()
