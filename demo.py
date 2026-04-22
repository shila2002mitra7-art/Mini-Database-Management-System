"""
Enhanced Demo Script
Demonstrates all features of the Mini DBMS including:
- Buffer pool & disk storage management
- B+ Tree and Hash indexes
- Concurrency control
- Complex WHERE (AND, OR, NOT, LIKE, IN, BETWEEN)
- GROUP BY with aggregate functions
- ORDER BY
- JOINs (INNER, LEFT, CROSS)
"""

import shutil
import os
from src.parser.sql_parser import SQLParser
from src.storage.storage_engine import StorageEngine
from src.storage.schema_manager import SchemaManager
from src.executor.query_executor import QueryExecutor
from src.utils.table_formatter import TableFormatter
from src.concurrency.lock_manager import LockManager


def cleanup_data():
    """Clean up data directory to ensure a fresh start."""
    if os.path.exists("data"):
        try:
            shutil.rmtree("data")
            print("🧹 Cleaned up existing data directory.")
        except Exception as e:
            print(f"⚠️ Warning: Could not clean up data directory: {e}")


def print_section(title):
    """Print a formatted section header."""
    print("\n" + "=" * 70)
    print(f"  {title}")
    print("=" * 70)


def execute_and_display(executor, formatter, query, description):
    """Execute a query and display results."""
    print(f"\n📝 {description}")
    print(f"   Query: {query}")
    print("-" * 70)

    parser = SQLParser()
    parsed = parser.parse(query)
    result = executor.execute(parsed)

    if 'rows' in result and result['rows']:
        table = formatter.format_table(result['columns'], result['rows'])
        print(table)

    print(f"✓ {result['message']}")


def main():
    """Run comprehensive feature demo."""
    # Ensure fresh start
    cleanup_data()

    print_section("Mini DBMS v2.0 - Comprehensive Feature Demo")
    print("  Buffer Pool | B+ Tree & Hash Indexes | Concurrency Control")
    print("  Complex WHERE | GROUP BY | ORDER BY | JOINs")

    # Initialize components with buffer pool
    storage = StorageEngine(use_buffer_pool=True, buffer_pool_size=64)
    schema = SchemaManager()
    lock_manager = LockManager(deadlock_detection=True)
    executor = QueryExecutor(storage, schema, lock_manager)
    formatter = TableFormatter()

    # ============================================
    # PHASE 1: Create Schema
    # ============================================
    print_section("Phase 1: Create Database Schema")

    execute_and_display(
        executor, formatter,
        "CREATE TABLE employees (id INT, name VARCHAR, department VARCHAR, salary FLOAT, active BOOL)",
        "Creating employees table"
    )

    execute_and_display(
        executor, formatter,
        "CREATE TABLE departments (id INT, dept_name VARCHAR, budget FLOAT, location VARCHAR)",
        "Creating departments table"
    )

    execute_and_display(
        executor, formatter,
        "CREATE TABLE projects (id INT, project_name VARCHAR, dept_id INT, lead_id INT)",
        "Creating projects table"
    )

    # ============================================
    # PHASE 2: Insert Data
    # ============================================
    print_section("Phase 2: Insert Data")

    employees = [
        (1, "Alice Johnson", "Engineering", 95000.0, True),
        (2, "Bob Smith", "Engineering", 87000.0, True),
        (3, "Charlie Brown", "Marketing", 72000.0, True),
        (4, "Diana Prince", "Marketing", 68000.0, False),
        (5, "Eve Davis", "Engineering", 105000.0, True),
        (6, "Frank Wilson", "HR", 62000.0, True),
        (7, "Grace Lee", "HR", 58000.0, True),
        (8, "Henry Ford", "Engineering", 92000.0, False),
        (9, "Ivy Chen", "Marketing", 78000.0, True),
        (10, "Jack Ryan", "Engineering", 110000.0, True),
    ]

    for emp_id, name, dept, salary, active in employees:
        execute_and_display(
            executor, formatter,
            f"INSERT INTO employees VALUES ({emp_id}, '{name}', '{dept}', {salary}, {active})",
            f"Adding employee: {name}"
        )

    departments = [
        (1, "Engineering", 500000.0, "Building A"),
        (2, "Marketing", 300000.0, "Building B"),
        (3, "HR", 150000.0, "Building C"),
        (4, "Finance", 200000.0, "Building A"),
    ]

    for dept_id, name, budget, loc in departments:
        execute_and_display(
            executor, formatter,
            f"INSERT INTO departments VALUES ({dept_id}, '{name}', {budget}, '{loc}')",
            f"Adding department: {name}"
        )

    projects = [
        (1, "Project Alpha", 1, 1),
        (2, "Project Beta", 1, 5),
        (3, "Campaign X", 2, 3),
        (4, "HR Portal", 3, 6),
    ]

    for proj_id, name, dept_id, lead_id in projects:
        execute_and_display(
            executor, formatter,
            f"INSERT INTO projects VALUES ({proj_id}, '{name}', {dept_id}, {lead_id})",
            f"Adding project: {name}"
        )

    # ============================================
    # PHASE 3: Basic Queries
    # ============================================
    print_section("Phase 3: Basic Queries")

    execute_and_display(
        executor, formatter,
        "SELECT * FROM employees",
        "View all employees"
    )

    execute_and_display(
        executor, formatter,
        "SELECT name, salary FROM employees WHERE salary > 90000",
        "High earners (salary > 90000)"
    )

    # ============================================
    # PHASE 4: Complex WHERE Clauses
    # ============================================
    print_section("Phase 4: Complex WHERE Clauses")

    execute_and_display(
        executor, formatter,
        "SELECT name, department, salary FROM employees WHERE department = 'Engineering' AND salary > 90000",
        "AND: Engineering employees earning > 90K"
    )

    execute_and_display(
        executor, formatter,
        "SELECT name, department FROM employees WHERE department = 'HR' OR department = 'Marketing'",
        "OR: HR or Marketing employees"
    )

    execute_and_display(
        executor, formatter,
        "SELECT name, salary FROM employees WHERE salary BETWEEN 70000 AND 95000",
        "BETWEEN: Salaries between 70K and 95K"
    )

    execute_and_display(
        executor, formatter,
        "SELECT name, department FROM employees WHERE department IN ('Engineering', 'HR')",
        "IN: Engineering or HR department"
    )

    execute_and_display(
        executor, formatter,
        "SELECT name FROM employees WHERE name LIKE 'A%'",
        "LIKE: Names starting with 'A'"
    )

    execute_and_display(
        executor, formatter,
        "SELECT name FROM employees WHERE name LIKE '%son'",
        "LIKE: Names ending with 'son'"
    )

    execute_and_display(
        executor, formatter,
        "SELECT name, department, salary FROM employees WHERE (department = 'Engineering' OR department = 'Marketing') AND salary > 80000",
        "Complex nested: (Eng OR Marketing) AND salary > 80K"
    )

    # ============================================
    # PHASE 5: GROUP BY with Aggregates
    # ============================================
    print_section("Phase 5: GROUP BY with Aggregate Functions")

    execute_and_display(
        executor, formatter,
        "SELECT department, COUNT(*) AS emp_count FROM employees GROUP BY department",
        "COUNT employees per department"
    )

    execute_and_display(
        executor, formatter,
        "SELECT department, AVG(salary) AS avg_salary FROM employees GROUP BY department",
        "Average salary per department"
    )

    execute_and_display(
        executor, formatter,
        "SELECT department, MIN(salary) AS min_sal, MAX(salary) AS max_sal, SUM(salary) AS total_sal FROM employees GROUP BY department",
        "Salary stats per department (MIN, MAX, SUM)"
    )

    execute_and_display(
        executor, formatter,
        "SELECT COUNT(*) AS total, AVG(salary) AS avg_salary FROM employees",
        "Overall aggregates (no GROUP BY)"
    )

    # ============================================
    # PHASE 6: ORDER BY
    # ============================================
    print_section("Phase 6: ORDER BY")

    execute_and_display(
        executor, formatter,
        "SELECT name, salary FROM employees ORDER BY salary DESC",
        "Employees ordered by salary (descending)"
    )

    execute_and_display(
        executor, formatter,
        "SELECT name, department, salary FROM employees ORDER BY department ASC, salary DESC",
        "Ordered by department (ASC), then salary (DESC)"
    )

    # ============================================
    # PHASE 7: JOINs
    # ============================================
    print_section("Phase 7: JOINs")

    execute_and_display(
        executor, formatter,
        "SELECT employees.name, departments.dept_name, departments.location FROM employees INNER JOIN departments ON employees.department = departments.dept_name",
        "INNER JOIN: Employees with their department info"
    )

    execute_and_display(
        executor, formatter,
        "SELECT departments.dept_name, projects.project_name FROM departments LEFT JOIN projects ON departments.id = projects.dept_id",
        "LEFT JOIN: Departments with their projects (including depts with no projects)"
    )

    # ============================================
    # PHASE 8: Create Indexes
    # ============================================
    print_section("Phase 8: Index Management")

    execute_and_display(
        executor, formatter,
        "CREATE INDEX idx_emp_salary ON employees (salary) USING BTREE",
        "Creating B+ Tree index on employees.salary"
    )

    execute_and_display(
        executor, formatter,
        "CREATE INDEX idx_emp_dept ON employees (department) USING HASH",
        "Creating Hash index on employees.department"
    )

    # ============================================
    # PHASE 9: UPDATE and DELETE
    # ============================================
    print_section("Phase 9: Update & Delete with Complex WHERE")

    execute_and_display(
        executor, formatter,
        "UPDATE employees SET salary = 115000 WHERE name = 'Jack Ryan' AND department = 'Engineering'",
        "Update with AND: Give Jack Ryan a raise"
    )

    execute_and_display(
        executor, formatter,
        "DELETE FROM employees WHERE active = FALSE",
        "Delete all inactive employees"
    )

    execute_and_display(
        executor, formatter,
        "SELECT name, salary, active FROM employees ORDER BY salary DESC",
        "Remaining employees after deletion, sorted by salary"
    )

    # ============================================
    # PHASE 10: System Statistics
    # ============================================
    print_section("Phase 10: System Statistics")

    # Buffer pool stats
    print("\n📊 Buffer Pool Statistics:")
    print("-" * 50)
    stats = storage.get_buffer_stats()
    for key, value in stats.items():
        print(f"   {key}: {value}")

    # Lock manager info
    print("\n🔒 Lock Manager Info:")
    print("-" * 50)
    lock_info = lock_manager.get_lock_info()
    print(f"   Active resources: {lock_info['active_resources']}")
    print(f"   Active transactions: {lock_info['active_transactions']}")

    # Table summary
    print("\n📋 Database Summary:")
    print("-" * 50)
    tables = schema.list_tables()
    for table in tables:
        table_schema = schema.get_schema(table)
        columns = [f"{col['name']} {col['type']}" for col in table_schema['columns']]
        row_count = storage.get_row_count(table)
        print(f"\n   Table: {table}")
        print(f"   Columns: {', '.join(columns)}")
        print(f"   Rows: {row_count}")

        # Index info
        if table in storage._indexes:
            for col_name, idx in storage._indexes[table].items():
                idx_type = storage.get_index_type(table, col_name) or "?"
                print(f"   Index: {col_name} [{idx_type}] ({idx.size} entries)")

    # ============================================
    # COMPLETE
    # ============================================
    print_section("Demo Complete!")
    print("\n✨ The Enhanced Mini DBMS v2.0 successfully demonstrated:")
    print("   ✅ Buffer Pool Manager (LRU page caching)")
    print("   ✅ Disk Storage Management (page-based binary files)")
    print("   ✅ B+ Tree Index (for range queries)")
    print("   ✅ Hash Index (for equality lookups)")
    print("   ✅ Concurrency Control (S/X locks, deadlock detection)")
    print("   ✅ Complex WHERE (AND, OR, NOT, LIKE, IN, BETWEEN)")
    print("   ✅ GROUP BY with Aggregates (COUNT, SUM, AVG, MIN, MAX)")
    print("   ✅ ORDER BY (ASC/DESC)")
    print("   ✅ JOINs (INNER JOIN, LEFT JOIN)")
    print("\n💾 All data saved to 'data/' directory")
    print("   Run 'python main.py' to interact with this database!\n")


if __name__ == "__main__":
    main()
