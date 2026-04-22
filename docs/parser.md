# SQL Parser

## Overview

The SQL Parser (`src/parser/sql_parser.py`) converts raw SQL text into structured **AST (Abstract Syntax Tree) dictionaries** that the query executor can process. It supports a comprehensive subset of SQL including complex WHERE expressions, aggregate functions, GROUP BY, ORDER BY, and JOINs.

## Supported Statements

| Statement | Format |
|-----------|--------|
| CREATE TABLE | `CREATE TABLE name (col1 TYPE, col2 TYPE, ...)` |
| DROP TABLE | `DROP TABLE name` |
| INSERT | `INSERT INTO name VALUES (v1, v2, ...)` |
| SELECT | `SELECT cols FROM table [JOIN ...] [WHERE ...] [GROUP BY ...] [ORDER BY ...]` |
| UPDATE | `UPDATE table SET col=val [WHERE ...]` |
| DELETE | `DELETE FROM table [WHERE ...]` |
| CREATE INDEX | `CREATE [UNIQUE] INDEX name ON table (col) [USING BTREE\|HASH]` |
| DROP INDEX | `DROP INDEX name ON table` |

## Data Types

| Type | Python Type | Examples |
|------|-------------|---------|
| `INT` | `int` | `1`, `42`, `-5` |
| `FLOAT` | `float` | `3.14`, `95000.0` |
| `VARCHAR` | `str` | `'Alice'`, `"hello"` |
| `BOOL` | `bool` | `TRUE`, `FALSE` |

## Parser Output Format

Each parsed query returns a dictionary. Here are examples:

### CREATE TABLE
```python
# Input: CREATE TABLE users (id INT, name VARCHAR, age INT)
{
    'command': 'CREATE',
    'table': 'users',
    'columns': [
        {'name': 'id', 'type': 'INT'},
        {'name': 'name', 'type': 'VARCHAR'},
        {'name': 'age', 'type': 'INT'}
    ]
}
```

### INSERT
```python
# Input: INSERT INTO users VALUES (1, 'Alice', 25)
{
    'command': 'INSERT',
    'table': 'users',
    'values': [1, 'Alice', 25]
}
```

### SELECT (simple)
```python
# Input: SELECT name, age FROM users WHERE age > 20
{
    'command': 'SELECT',
    'table': 'users',
    'columns': ['name', 'age'],
    'where': {
        'type': 'comparison',
        'column': 'age',
        'operator': '>',
        'value': 20
    }
}
```

### SELECT (with GROUP BY, ORDER BY, JOIN)
```python
# Input: SELECT dept, COUNT(*) AS cnt FROM employees 
#        INNER JOIN departments ON employees.dept_id = departments.id
#        WHERE active = TRUE
#        GROUP BY dept
#        ORDER BY cnt DESC
{
    'command': 'SELECT',
    'table': 'employees',
    'columns': [
        'dept',
        {'function': 'COUNT', 'column': '*', 'alias': 'cnt'}
    ],
    'joins': [{
        'type': 'INNER JOIN',
        'table': 'departments',
        'condition': {
            'left_table': 'employees',
            'left_column': 'dept_id',
            'right_table': 'departments',
            'right_column': 'id'
        }
    }],
    'where': {
        'type': 'comparison',
        'column': 'active',
        'operator': '=',
        'value': True
    },
    'group_by': ['dept'],
    'order_by': [{'column': 'cnt', 'direction': 'DESC'}]
}
```

## Complex WHERE Clause AST

The WHERE parser produces a recursive tree structure:

### Node Types

| Type | Structure | Example |
|------|-----------|---------|
| `comparison` | `{type, column, operator, value}` | `age > 20` |
| `AND` | `{type: 'AND', conditions: [...]}` | `a > 1 AND b < 2` |
| `OR` | `{type: 'OR', conditions: [...]}` | `a = 1 OR b = 2` |
| `NOT` | `{type: 'NOT', condition: {...}}` | `NOT active = TRUE` |
| `LIKE` | `{type: 'LIKE', column, pattern}` | `name LIKE 'A%'` |
| `IN` | `{type: 'IN', column, values: [...]}` | `dept IN ('HR', 'Eng')` |
| `BETWEEN` | `{type: 'BETWEEN', column, low, high}` | `age BETWEEN 20 AND 30` |
| `IS_NULL` | `{type: 'IS_NULL', column}` | `email IS NULL` |
| `IS_NOT_NULL` | `{type: 'IS_NOT_NULL', column}` | `email IS NOT NULL` |

### Example Tree

```sql
WHERE (age > 25 OR score > 90) AND department = 'Engineering'
```

```
{
  type: 'AND',
  conditions: [
    {
      type: 'OR',
      conditions: [
        {type: 'comparison', column: 'age', operator: '>', value: 25},
        {type: 'comparison', column: 'score', operator: '>', value: 90}
      ]
    },
    {type: 'comparison', column: 'department', operator: '=', value: 'Engineering'}
  ]
}
```

### Operator Precedence

From lowest to highest:
1. `OR`
2. `AND`
3. `NOT`
4. Parenthesized expressions / atomic conditions

### BETWEEN...AND Handling

The parser correctly distinguishes `BETWEEN X AND Y` from boolean `AND`:

```sql
-- This is BETWEEN, not boolean AND:
WHERE salary BETWEEN 50000 AND 100000

-- This uses both BETWEEN and boolean AND:
WHERE salary BETWEEN 50000 AND 100000 AND department = 'HR'
```

## Aggregate Functions

| Function | Description | Column | Example |
|----------|-------------|--------|---------|
| `COUNT(*)` | Count all rows | `*` | `COUNT(*) AS total` |
| `COUNT(col)` | Count non-null values | Column name | `COUNT(name)` |
| `SUM(col)` | Sum of values | Numeric column | `SUM(salary)` |
| `AVG(col)` | Average of values | Numeric column | `AVG(score)` |
| `MIN(col)` | Minimum value | Any column | `MIN(age)` |
| `MAX(col)` | Maximum value | Any column | `MAX(salary)` |

Output format:
```python
{'function': 'COUNT', 'column': '*', 'alias': 'count_all'}
```

## JOIN Syntax

```sql
-- INNER JOIN (or just JOIN)
SELECT * FROM t1 INNER JOIN t2 ON t1.col = t2.col

-- LEFT JOIN
SELECT * FROM t1 LEFT JOIN t2 ON t1.col = t2.col

-- CROSS JOIN
SELECT * FROM t1 CROSS JOIN t2 ON t1.col = t2.col
```

Join condition must be in the form `table1.column = table2.column`.

## Value Parsing

The parser automatically converts SQL literals to Python types:

| SQL Literal | Python Type | Example |
|-------------|-------------|---------|
| `'text'` or `"text"` | `str` | `'Alice'` → `"Alice"` |
| `TRUE` / `FALSE` | `bool` | `TRUE` → `True` |
| `123` | `int` | `123` → `123` |
| `3.14` | `float` | `3.14` → `3.14` |
| `NULL` | `None` | `NULL` → `None` |
| Unquoted text | `str` | `Engineering` → `"Engineering"` |

## Internal Architecture

```
parse(query)
  │
  ├── _get_command() → Identify SQL command type
  │
  ├── _parse_create() → CREATE TABLE
  ├── _parse_drop() → DROP TABLE
  ├── _parse_insert() → INSERT INTO
  ├── _parse_select() → SELECT (complex)
  │   ├── Extract ORDER BY (from end)
  │   ├── Extract GROUP BY
  │   ├── Extract WHERE
  │   ├── Extract JOIN(s)
  │   ├── Extract SELECT columns + aggregates
  │   └── _parse_select_columns() → Handle aggregates/aliases
  ├── _parse_update() → UPDATE SET
  ├── _parse_delete() → DELETE FROM
  ├── _parse_create_index() → CREATE INDEX
  └── _parse_drop_index() → DROP INDEX

WHERE parsing:
  _parse_complex_where()
    └── _parse_or_expression()
        └── _parse_and_expression()
            └── _parse_not_expression()
                └── _parse_atom()
                    ├── Parenthesized → recurse
                    ├── IS NULL / IS NOT NULL
                    ├── BETWEEN ... AND ...
                    ├── IN (...)
                    ├── LIKE '...'
                    └── column OP value
```
