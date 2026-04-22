# Query Executor

## Overview

The Query Executor (`src/executor/query_executor.py`) is the central brain of the DBMS. It receives parsed SQL ASTs from the parser and orchestrates execution across the storage engine, schema manager, and lock manager.

## Responsibilities

1. **Validate** queries against the schema
2. **Acquire locks** for concurrency safety
3. **Execute** CRUD operations
4. **Process JOINs** — merging rows from multiple tables
5. **Evaluate complex WHERE** — recursive tree evaluation
6. **Compute GROUP BY** — aggregation and grouping
7. **Apply ORDER BY** — multi-column sorting
8. **Manage indexes** — CREATE/DROP INDEX execution
9. **Release locks** when done

## Execution Flow

```
execute(parsed_query)
  │
  ├── command == 'CREATE'  → _execute_create()
  ├── command == 'DROP'    → _execute_drop()
  ├── command == 'INSERT'  → _execute_insert()
  ├── command == 'SELECT'  → _execute_select()   ← most complex
  ├── command == 'UPDATE'  → _execute_update()
  ├── command == 'DELETE'  → _execute_delete()
  ├── command == 'CREATE_INDEX' → _execute_create_index()
  └── command == 'DROP_INDEX'   → _execute_drop_index()
```

## SELECT Execution Pipeline

The SELECT command has the most complex execution pipeline:

```
_execute_select()
  │
  ├── 1. Acquire SHARED lock on main table
  │
  ├── 2. Load all rows from main table
  │
  ├── 3. Process JOINs (if any)
  │   └── _process_joins()
  │       ├── For each JOIN:
  │       │   ├── Lock the join table (SHARED)
  │       │   ├── Load join table rows
  │       │   ├── Resolve join column indices
  │       │   ├── Build combined column set
  │       │   └── Execute join (nested loop)
  │       │       ├── INNER JOIN: matching rows only
  │       │       ├── LEFT JOIN: all left + matching right (NULL fill)
  │       │       └── CROSS JOIN: cartesian product
  │       └── Return (joined_rows, combined_columns)
  │
  ├── 4. Apply WHERE filter
  │   └── _build_complex_where_function()
  │       ├── 'comparison' → direct comparison (=, !=, <, >, <=, >=)
  │       ├── 'AND' → all sub-conditions must be True
  │       ├── 'OR'  → any sub-condition must be True
  │       ├── 'NOT' → negate inner condition
  │       ├── 'LIKE' → SQL pattern → regex conversion
  │       ├── 'IN' → value in list check
  │       ├── 'BETWEEN' → low <= value <= high
  │       ├── 'IS_NULL' → value is None
  │       └── 'IS_NOT_NULL' → value is not None
  │
  ├── 5. Process GROUP BY / Aggregates (if any)
  │   └── _process_group_by()
  │       ├── Group rows by GROUP BY columns
  │       ├── For each group, compute aggregates:
  │       │   ├── COUNT(*) / COUNT(col)
  │       │   ├── SUM(col)
  │       │   ├── AVG(col)
  │       │   ├── MIN(col)
  │       │   └── MAX(col)
  │       └── Return aggregated result rows
  │
  ├── 6. Column projection (if no GROUP BY)
  │   └── Select only requested columns
  │
  ├── 7. Apply ORDER BY (if any)
  │   └── _apply_order_by()
  │       ├── Multi-column stable sort
  │       ├── ASC / DESC per column
  │       └── NULL values sorted last
  │
  └── 8. Release all locks
```

## JOIN Processing

### Supported Join Types

| Type | SQL | Behavior |
|------|-----|----------|
| INNER JOIN | `t1 INNER JOIN t2 ON t1.a = t2.b` | Only matching rows |
| LEFT JOIN | `t1 LEFT JOIN t2 ON t1.a = t2.b` | All left rows + matching right (NULL for no match) |
| CROSS JOIN | `t1 CROSS JOIN t2 ON t1.a = t2.b` | Cartesian product |

### Algorithm

Uses **nested loop join**:
```
for each row in left_table:
    for each row in right_table:
        if join_condition matches:
            emit combined row
```

### Column Naming After JOIN

When tables have overlapping column names, the joined result prefixes with the table name:
```
employees.id, employees.name, departments.id, departments.name
```

## Complex WHERE Evaluation

The WHERE evaluator recursively processes an AST tree:

### Example

```sql
WHERE (salary > 90000 AND department = 'Engineering') OR active = FALSE
```

This produces:
```
OR
├── AND
│   ├── salary > 90000
│   └── department = 'Engineering'
└── active = FALSE
```

Evaluation is done using closures (lambda functions) for efficiency:
```python
# AND: all must be true
lambda row: all(f(row) for f in sub_funcs)

# OR: any must be true
lambda row: any(f(row) for f in sub_funcs)

# NOT: negate
lambda row: not inner_func(row)
```

### LIKE Pattern Conversion

SQL LIKE patterns are converted to Python regular expressions:
- `%` → `.*` (any string)
- `_` → `.` (any character)
- Other characters are escaped

```python
# LIKE 'A%'   → regex '^A.*$'
# LIKE '%son'  → regex '^.*son$'
# LIKE '_ob'   → regex '^.ob$'
```

## GROUP BY with Aggregates

### Grouping

Rows are grouped by the GROUP BY columns into a dictionary:
```python
groups = {
    ('Engineering',): [row1, row2, row5],
    ('Marketing',): [row3, row4],
    ('HR',): [row6, row7]
}
```

### Aggregate Computation

| Function | NULL Handling | Return for Empty |
|----------|--------------|------------------|
| `COUNT(*)` | Counts all rows | 0 |
| `COUNT(col)` | Skips NULLs | 0 |
| `SUM(col)` | Skips NULLs | None |
| `AVG(col)` | Skips NULLs | None |
| `MIN(col)` | Skips NULLs | None |
| `MAX(col)` | Skips NULLs | None |

`AVG` rounds to 2 decimal places.

## ORDER BY

### Multi-Column Sorting

Uses Python's stable sort algorithm (Timsort). For multiple ORDER BY columns, the executor sorts **from last to first** — since Timsort is stable, this produces correct multi-column ordering.

```sql
ORDER BY department ASC, salary DESC
```
→ First sort by salary DESC, then by department ASC (stable).

### NULL Handling

NULL values are always sorted last, regardless of ASC/DESC direction.

## Lock Usage

| Command | Lock Mode | Scope |
|---------|-----------|-------|
| SELECT | SHARED | Main table + all JOINed tables |
| INSERT | EXCLUSIVE | Target table |
| UPDATE | EXCLUSIVE | Target table |
| DELETE | EXCLUSIVE | Target table |
| CREATE TABLE | EXCLUSIVE | New table name |
| DROP TABLE | EXCLUSIVE | Target table |
| CREATE INDEX | EXCLUSIVE | Target table |
| DROP INDEX | EXCLUSIVE | Target table |

All locks are released in a `finally` block to ensure cleanup even on errors.

## Result Format

All execute methods return a dictionary:

```python
# Success (non-SELECT)
{'success': True, 'message': '1 row inserted.', 'rows_affected': 1}

# Success (SELECT)
{
    'success': True,
    'columns': ['name', 'salary'],
    'rows': [['Alice', 95000.0], ['Bob', 87000.0]],
    'message': '2 row(s) returned.',
    'rows_affected': 2
}
```
