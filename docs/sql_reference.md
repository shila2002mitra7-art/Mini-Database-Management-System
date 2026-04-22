# SQL Syntax Reference

This document provides a comprehensive guide to the SQL dialect supported by Mini DBMS v2.0.

## Table Management (DDL)

### CREATE TABLE

Creates a new table with specified columns and data types.

**Syntax:**
```sql
CREATE TABLE table_name (column1 TYPE1, column2 TYPE2, ...);
```

**Supported Types:**
- `INT`: Integer numbers
- `FLOAT`: Floating-point numbers
- `VARCHAR`: Text strings
- `BOOL`: Boolean values (TRUE/FALSE)

**Example:**
```sql
CREATE TABLE employees (id INT, name VARCHAR, salary FLOAT, is_active BOOL);
```

### DROP TABLE

Deletes a table and all its data.

**Syntax:**
```sql
DROP TABLE table_name;
```

---

## Data Manipulation (DML)

### INSERT

Inserts a new row into a table. Values must match the column order and types defined in the schema.

**Syntax:**
```sql
INSERT INTO table_name VALUES (val1, val2, ...);
```

**Values:**
- Strings must be quoted (`'value'` or `"value"`)
- Booleans are unquoted (`TRUE` or `FALSE`)
- NULL values are supported (`NULL`)

**Example:**
```sql
INSERT INTO employees VALUES (1, 'Alice Johnson', 95000.0, TRUE);
```

### UPDATE

Updates existing rows in a table.

**Syntax:**
```sql
UPDATE table_name SET col1=val1, col2=val2 [WHERE condition];
```

**Example:**
```sql
UPDATE employees SET salary = 100000.0, is_active = TRUE WHERE name = 'Alice Johnson';
```

### DELETE

Removes rows from a table.

**Syntax:**
```sql
DELETE FROM table_name [WHERE condition];
```

**Example:**
```sql
DELETE FROM employees WHERE is_active = FALSE;
```

---

## Data Querying (DQL)

### SELECT basics

Retrieves data from one or more tables.

**Syntax:**
```sql
SELECT column1, column2 FROM table_name;
SELECT * FROM table_name;
```

### Column Aliasing

You can rename output columns using the `AS` keyword.

**Example:**
```sql
SELECT name AS full_name, salary AS current_salary FROM employees;
```

---

## The WHERE Clause

The `WHERE` clause filters rows based on complex conditions. It supports nested conditions using parentheses.

### Comparison Operators

| Operator | Description |
|----------|-------------|
| `=` | Equal |
| `!=` or `<>`| Not equal |
| `<` | Less than |
| `>` | Greater than |
| `<=` | Less than or equal |
| `>=` | Greater than or equal |

### Logical Operators

Combine multiple conditions:

| Operator | Description | Example |
|----------|-------------|---------|
| `AND` | True if both are true | `salary > 50000 AND age < 30` |
| `OR` | True if either is true | `dept = 'HR' OR dept = 'Engineering'` |
| `NOT` | Reverses the condition | `NOT is_active = FALSE` |

### Special Operators

| Operator | Description | Example |
|----------|-------------|---------|
| `LIKE` | Simple pattern matching <br>`%` = any sequence of chars <br>`_` = single char | `name LIKE 'A%'`<br>`name LIKE '%son'` |
| `IN` | Matches any value in a list | `department IN ('HR', 'IT')` |
| `BETWEEN` | Matches within a range (inclusive) | `salary BETWEEN 50000 AND 90000` |
| `IS NULL` | Matches NULL values | `manager_id IS NULL` |
| `IS NOT NULL`| Matches non-NULL values | `manager_id IS NOT NULL` |

### Complex Nested Examples

```sql
SELECT * FROM employees 
WHERE (department = 'Engineering' OR department = 'Marketing') 
  AND salary > 80000 
  AND name NOT LIKE 'J%';
```

---

## Data Aggregation

### GROUP BY

Groups rows that have the same values into summary rows. Often used with aggregate functions.

**Syntax:**
```sql
SELECT column_name, aggregate_function(column_name) 
FROM table_name 
GROUP BY column_name;
```

### Aggregate Functions

| Function | Description | Example |
|----------|-------------|---------|
| `COUNT(*)` | Counts all rows in a group | `COUNT(*) AS total_employees` |
| `COUNT(col)` | Counts non-NULL values | `COUNT(manager_id)` |
| `SUM(col)` | Sum of a numeric column | `SUM(salary) AS total_payroll` |
| `AVG(col)` | Average of a numeric column | `AVG(salary) AS average_salary` |
| `MIN(col)` | Smallest value in a column | `MIN(age)` |
| `MAX(col)` | Largest value in a column | `MAX(salary)` |

**Example:**
```sql
SELECT department, COUNT(*) AS emp_count, AVG(salary) AS avg_salary
FROM employees 
GROUP BY department;
```

---

## Sorting

### ORDER BY

Sorts the result set. Can sort by multiple columns.

**Syntax:**
```sql
SELECT * FROM table_name ORDER BY column1 [ASC|DESC], column2 [ASC|DESC];
```
*(Default is `ASC`)*

**Example:**
```sql
SELECT name, department, salary 
FROM employees 
ORDER BY department ASC, salary DESC;
```

---

## JOINs

Combines rows from two or more tables based on a related column between them.

**Supported Types:**
- `INNER JOIN` (or just `JOIN`): Returns records that have matching values in both tables.
- `LEFT JOIN` (or `LEFT OUTER JOIN`): Returns all records from the left table, and matched records from the right table. (Unmatched rows return NULL for right table columns).
- `CROSS JOIN`: Returns the Cartesian product of rows from both tables.

**Syntax:**
```sql
SELECT table1.col1, table2.col2 
FROM table1 
INNER JOIN table2 ON table1.common_field = table2.common_field;
```

**Example:**
```sql
SELECT employees.name, departments.location 
FROM employees 
LEFT JOIN departments ON employees.department_id = departments.id;
```

*(Note: The ON clause must use `table1.col = table2.col` syntax. Table aliases like `t1` are not currently supported in the `FROM` clause).*

---

## Index Management

Indexes improve query performance (especially for `WHERE` and `ORDER BY` clauses).

### B+ Tree Index (Default)
Best for range queries (`>`, `<`, `BETWEEN`) and ordered scans.

```sql
CREATE INDEX idx_salary ON employees (salary) USING BTREE;
```

### Hash Index
Best for exact equality lookups (`=`, `IN`).

```sql
CREATE INDEX idx_dept ON employees (department) USING HASH;
```

### DROP INDEX
```sql
DROP INDEX idx_name ON table_name;
```

---

## System Commands

These are CLI-specific commands, not standard SQL.

| Command | Description |
|---------|-------------|
| `SHOW TABLES;` | Lists all tables, their columns, row counts, and active indexes. |
| `SHOW STATS;` | Displays Buffer Pool Manager statistics (hit rate, etc.). |
| `SHOW LOCKS;` | Displays current lock manager state (active transactions, waiting locks). |
| `HELP;` | Shows a quick syntax cheat sheet. |
| `EXIT;` or `QUIT;` | Safely shuts down the DBMS and exits. |
