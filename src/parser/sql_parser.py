"""
SQL Parser Module (Enhanced)
Parses SQL-like queries into structured command objects.

Supports:
- Basic CRUD: CREATE, DROP, INSERT, SELECT, UPDATE, DELETE
- Complex WHERE: AND, OR, NOT, LIKE, IN, BETWEEN, IS NULL/IS NOT NULL
- GROUP BY with aggregates: COUNT, SUM, AVG, MIN, MAX
- ORDER BY with ASC/DESC
- JOINs: INNER JOIN, LEFT JOIN, CROSS JOIN
- CREATE INDEX / DROP INDEX
"""

import re
from typing import Dict, List, Any, Optional, Tuple


class SQLParser:
    """Enhanced parser for SQL-like queries."""

    # Supported SQL commands
    COMMANDS = ['CREATE', 'DROP', 'INSERT', 'SELECT', 'UPDATE', 'DELETE']

    # Supported data types
    DATA_TYPES = ['INT', 'FLOAT', 'VARCHAR', 'BOOL']

    # Comparison operators (ordered by length, longest first)
    OPERATORS = ['<=', '>=', '!=', '<>', '=', '<', '>']

    # Aggregate functions
    AGGREGATES = ['COUNT', 'SUM', 'AVG', 'MIN', 'MAX']

    def __init__(self):
        self.query = ""

    def parse(self, query: str) -> Dict[str, Any]:
        """
        Parse a SQL query and return a structured command object.

        Args:
            query: SQL query string

        Returns:
            Dictionary containing parsed command details

        Raises:
            ValueError: If query is invalid
        """
        self.query = query.strip()

        if not self.query:
            raise ValueError("Empty query")

        # Check for CREATE INDEX / DROP INDEX
        upper_query = self.query.upper().strip()
        if upper_query.startswith('CREATE INDEX') or upper_query.startswith('CREATE UNIQUE INDEX'):
            return self._parse_create_index()
        if upper_query.startswith('DROP INDEX'):
            return self._parse_drop_index()

        # Extract command type
        command = self._get_command()

        # Route to appropriate parser
        if command == 'CREATE':
            return self._parse_create()
        elif command == 'DROP':
            return self._parse_drop()
        elif command == 'INSERT':
            return self._parse_insert()
        elif command == 'SELECT':
            return self._parse_select()
        elif command == 'UPDATE':
            return self._parse_update()
        elif command == 'DELETE':
            return self._parse_delete()
        else:
            raise ValueError(f"Unsupported command: {command}")

    def _get_command(self) -> str:
        """Extract the command type from the query."""
        first_word = self.query.split()[0].upper()
        if first_word not in self.COMMANDS:
            raise ValueError(f"Invalid command: {first_word}")
        return first_word

    # ---- CREATE / DROP ----

    def _parse_create(self) -> Dict[str, Any]:
        """
        Parse CREATE TABLE statement.
        Format: CREATE TABLE table_name (col1 TYPE1, col2 TYPE2, ...);
        """
        pattern = r'CREATE\s+TABLE\s+(\w+)\s*\((.*)\)'
        match = re.search(pattern, self.query, re.IGNORECASE)

        if not match:
            raise ValueError("Invalid CREATE TABLE syntax")

        table_name = match.group(1)
        columns_str = match.group(2)

        # Parse column definitions
        columns = []
        for col_def in columns_str.split(','):
            col_def = col_def.strip()
            parts = col_def.split()

            if len(parts) != 2:
                raise ValueError(f"Invalid column definition: {col_def}")

            col_name, col_type = parts[0], parts[1].upper()

            if col_type not in self.DATA_TYPES:
                raise ValueError(f"Unsupported data type: {col_type}")

            columns.append({
                'name': col_name,
                'type': col_type
            })

        return {
            'command': 'CREATE',
            'table': table_name,
            'columns': columns
        }

    def _parse_drop(self) -> Dict[str, Any]:
        """
        Parse DROP TABLE statement.
        Format: DROP TABLE table_name;
        """
        pattern = r'DROP\s+TABLE\s+(\w+)'
        match = re.search(pattern, self.query, re.IGNORECASE)

        if not match:
            raise ValueError("Invalid DROP TABLE syntax")

        return {
            'command': 'DROP',
            'table': match.group(1)
        }

    def _parse_create_index(self) -> Dict[str, Any]:
        """
        Parse CREATE INDEX statement.
        Format: CREATE [UNIQUE] INDEX index_name ON table_name (column) [USING BTREE|HASH];
        """
        pattern = (
            r'CREATE\s+(?:(UNIQUE)\s+)?INDEX\s+(\w+)\s+ON\s+(\w+)\s*\(\s*(\w+)\s*\)'
            r'(?:\s+USING\s+(BTREE|HASH))?'
        )
        match = re.search(pattern, self.query, re.IGNORECASE)

        if not match:
            raise ValueError("Invalid CREATE INDEX syntax")

        return {
            'command': 'CREATE_INDEX',
            'unique': match.group(1) is not None,
            'index_name': match.group(2),
            'table': match.group(3),
            'column': match.group(4),
            'index_type': (match.group(5) or 'BTREE').upper()
        }

    def _parse_drop_index(self) -> Dict[str, Any]:
        """
        Parse DROP INDEX statement.
        Format: DROP INDEX index_name ON table_name;
        """
        pattern = r'DROP\s+INDEX\s+(\w+)\s+ON\s+(\w+)'
        match = re.search(pattern, self.query, re.IGNORECASE)

        if not match:
            raise ValueError("Invalid DROP INDEX syntax")

        return {
            'command': 'DROP_INDEX',
            'index_name': match.group(1),
            'table': match.group(2)
        }

    # ---- INSERT ----

    def _parse_insert(self) -> Dict[str, Any]:
        """
        Parse INSERT statement.
        Format: INSERT INTO table_name VALUES (val1, val2, ...);
        """
        pattern = r'INSERT\s+INTO\s+(\w+)\s+VALUES\s*\((.*)\)'
        match = re.search(pattern, self.query, re.IGNORECASE)

        if not match:
            raise ValueError("Invalid INSERT syntax")

        table_name = match.group(1)
        values_str = match.group(2)

        # Parse values
        values = self._parse_values(values_str)

        return {
            'command': 'INSERT',
            'table': table_name,
            'values': values
        }

    # ---- SELECT (with JOIN, GROUP BY, ORDER BY) ----

    def _parse_select(self) -> Dict[str, Any]:
        """
        Parse SELECT statement with optional JOIN, WHERE, GROUP BY, ORDER BY.
        Format: SELECT cols FROM table [JOIN ...] [WHERE ...] [GROUP BY ...] [ORDER BY ...];
        """
        query = self.query

        # Extract ORDER BY first (at the end)
        order_by = None
        order_match = re.search(r'\bORDER\s+BY\s+(.*?)$', query, re.IGNORECASE)
        if order_match:
            order_by = self._parse_order_by(order_match.group(1).strip())
            query = query[:order_match.start()].strip()

        # Extract GROUP BY
        group_by = None
        group_match = re.search(r'\bGROUP\s+BY\s+(.*?)(?:$)', query, re.IGNORECASE)
        if group_match:
            group_by_str = group_match.group(1).strip()
            group_by = [col.strip() for col in group_by_str.split(',')]
            query = query[:group_match.start()].strip()

        # Extract WHERE clause
        where_clause = None
        where_match = re.search(r'\bWHERE\s+(.*?)$', query, re.IGNORECASE)
        if where_match:
            where_str = where_match.group(1).strip()
            where_clause = self._parse_complex_where(where_str)
            query = query[:where_match.start()].strip()

        # Extract JOIN(s)
        joins = []
        join_pattern = r'\b(INNER\s+JOIN|LEFT\s+JOIN|LEFT\s+OUTER\s+JOIN|RIGHT\s+JOIN|CROSS\s+JOIN|JOIN)\s+(\w+)\s+ON\s+(.*?)(?=\bINNER\s+JOIN|\bLEFT\s+JOIN|\bRIGHT\s+JOIN|\bCROSS\s+JOIN|\bJOIN\b|$)'
        join_matches = re.finditer(join_pattern, query, re.IGNORECASE)

        join_start = None
        for jm in join_matches:
            if join_start is None:
                join_start = jm.start()

            join_type_str = jm.group(1).upper().strip()
            if join_type_str == 'JOIN':
                join_type_str = 'INNER JOIN'
            elif 'LEFT' in join_type_str:
                join_type_str = 'LEFT JOIN'
            elif 'RIGHT' in join_type_str:
                join_type_str = 'RIGHT JOIN'

            join_table = jm.group(2)
            join_condition_str = jm.group(3).strip()

            # Parse join condition: table1.col = table2.col
            join_cond_match = re.match(r'(\w+)\.(\w+)\s*=\s*(\w+)\.(\w+)', join_condition_str)
            if join_cond_match:
                join_condition = {
                    'left_table': join_cond_match.group(1),
                    'left_column': join_cond_match.group(2),
                    'right_table': join_cond_match.group(3),
                    'right_column': join_cond_match.group(4),
                }
            else:
                raise ValueError(f"Invalid JOIN condition: {join_condition_str}")

            joins.append({
                'type': join_type_str,
                'table': join_table,
                'condition': join_condition
            })

        if join_start is not None:
            query = query[:join_start].strip()

        # Now parse SELECT ... FROM table
        select_pattern = r'SELECT\s+(.*?)\s+FROM\s+(\w+)'
        match = re.search(select_pattern, query, re.IGNORECASE)

        if not match:
            raise ValueError("Invalid SELECT syntax")

        columns_str = match.group(1).strip()
        table_name = match.group(2)

        # Parse columns (including aggregate functions)
        columns = self._parse_select_columns(columns_str)

        result = {
            'command': 'SELECT',
            'table': table_name,
            'columns': columns,
            'where': where_clause,
        }

        if joins:
            result['joins'] = joins
        if group_by:
            result['group_by'] = group_by
        if order_by:
            result['order_by'] = order_by

        return result

    def _parse_select_columns(self, columns_str: str) -> List:
        """
        Parse SELECT column list, handling aggregates.
        Returns list of column specs. Each is either:
          - A string like '*', 'col_name', 'table.col_name'
          - A dict like {'function': 'COUNT', 'column': '*', 'alias': 'count_all'}
        """
        if columns_str.strip() == '*':
            return ['*']

        columns = []
        # Split by comma, but respect parentheses
        parts = self._split_respecting_parens(columns_str)

        for part in parts:
            part = part.strip()

            # Check for aggregate function: FUNC(col) [AS alias]
            agg_pattern = r'(COUNT|SUM|AVG|MIN|MAX)\s*\(\s*([\w.*]+)\s*\)(?:\s+AS\s+(\w+))?'
            agg_match = re.match(agg_pattern, part, re.IGNORECASE)

            if agg_match:
                func_name = agg_match.group(1).upper()
                col = agg_match.group(2).strip()
                alias = agg_match.group(3)
                if alias is None:
                    alias = f"{func_name.lower()}_{col.replace('.', '_').replace('*', 'all')}"

                columns.append({
                    'function': func_name,
                    'column': col,
                    'alias': alias
                })
            else:
                # Check for alias: col AS alias
                alias_match = re.match(r'([\w.]+)\s+AS\s+(\w+)', part, re.IGNORECASE)
                if alias_match:
                    columns.append({
                        'column': alias_match.group(1).strip(),
                        'alias': alias_match.group(2).strip()
                    })
                else:
                    columns.append(part)

        return columns

    def _parse_order_by(self, order_str: str) -> List[Dict[str, str]]:
        """Parse ORDER BY clause into list of {column, direction}."""
        result = []
        for part in order_str.split(','):
            part = part.strip()
            tokens = part.split()
            col = tokens[0]
            direction = 'ASC'
            if len(tokens) > 1 and tokens[1].upper() in ('ASC', 'DESC'):
                direction = tokens[1].upper()
            result.append({'column': col, 'direction': direction})
        return result

    # ---- Complex WHERE parsing ----

    def _parse_complex_where(self, where_str: str) -> Dict[str, Any]:
        """
        Parse a complex WHERE clause supporting:
        AND, OR, NOT, LIKE, IN, BETWEEN, IS NULL, IS NOT NULL,
        and nested parentheses.

        Returns a tree structure:
        - Simple: {'type': 'comparison', 'column': ..., 'operator': ..., 'value': ...}
        - AND/OR: {'type': 'AND'/'OR', 'conditions': [...]}
        - NOT: {'type': 'NOT', 'condition': ...}
        - LIKE: {'type': 'LIKE', 'column': ..., 'pattern': ...}
        - IN: {'type': 'IN', 'column': ..., 'values': [...]}
        - BETWEEN: {'type': 'BETWEEN', 'column': ..., 'low': ..., 'high': ...}
        - IS NULL: {'type': 'IS_NULL', 'column': ...}
        - IS NOT NULL: {'type': 'IS_NOT_NULL', 'column': ...}
        """
        where_str = where_str.strip()
        return self._parse_or_expression(where_str)

    def _parse_or_expression(self, expr: str) -> Dict[str, Any]:
        """Parse OR expressions (lowest precedence)."""
        parts = self._split_by_keyword(expr, 'OR')
        if len(parts) == 1:
            return self._parse_and_expression(parts[0].strip())

        conditions = [self._parse_and_expression(p.strip()) for p in parts]
        return {'type': 'OR', 'conditions': conditions}

    def _parse_and_expression(self, expr: str) -> Dict[str, Any]:
        """Parse AND expressions."""
        parts = self._split_by_keyword(expr, 'AND')
        if len(parts) == 1:
            return self._parse_not_expression(parts[0].strip())

        conditions = [self._parse_not_expression(p.strip()) for p in parts]
        return {'type': 'AND', 'conditions': conditions}

    def _parse_not_expression(self, expr: str) -> Dict[str, Any]:
        """Parse NOT expression."""
        stripped = expr.strip()
        if stripped.upper().startswith('NOT '):
            inner = stripped[4:].strip()
            return {'type': 'NOT', 'condition': self._parse_atom(inner)}
        return self._parse_atom(stripped)

    def _parse_atom(self, expr: str) -> Dict[str, Any]:
        """Parse an atomic condition or parenthesized expression."""
        expr = expr.strip()

        # Handle parenthesized expression
        if expr.startswith('(') and self._find_matching_paren(expr, 0) == len(expr) - 1:
            return self._parse_or_expression(expr[1:-1].strip())

        # IS NOT NULL
        is_not_null_match = re.match(r'(\w+(?:\.\w+)?)\s+IS\s+NOT\s+NULL', expr, re.IGNORECASE)
        if is_not_null_match:
            return {'type': 'IS_NOT_NULL', 'column': is_not_null_match.group(1)}

        # IS NULL
        is_null_match = re.match(r'(\w+(?:\.\w+)?)\s+IS\s+NULL', expr, re.IGNORECASE)
        if is_null_match:
            return {'type': 'IS_NULL', 'column': is_null_match.group(1)}

        # BETWEEN
        between_match = re.match(
            r'(\w+(?:\.\w+)?)\s+BETWEEN\s+(.*?)\s+AND\s+(.*?)$',
            expr, re.IGNORECASE
        )
        if between_match:
            return {
                'type': 'BETWEEN',
                'column': between_match.group(1),
                'low': self._parse_value(between_match.group(2).strip()),
                'high': self._parse_value(between_match.group(3).strip())
            }

        # NOT IN
        not_in_match = re.match(
            r'(\w+(?:\.\w+)?)\s+NOT\s+IN\s*\((.*?)\)',
            expr, re.IGNORECASE
        )
        if not_in_match:
            values = self._parse_values(not_in_match.group(2))
            return {
                'type': 'NOT',
                'condition': {
                    'type': 'IN',
                    'column': not_in_match.group(1),
                    'values': values
                }
            }

        # IN
        in_match = re.match(
            r'(\w+(?:\.\w+)?)\s+IN\s*\((.*?)\)',
            expr, re.IGNORECASE
        )
        if in_match:
            values = self._parse_values(in_match.group(2))
            return {
                'type': 'IN',
                'column': in_match.group(1),
                'values': values
            }

        # NOT LIKE
        not_like_match = re.match(
            r"(\w+(?:\.\w+)?)\s+NOT\s+LIKE\s+'(.*?)'",
            expr, re.IGNORECASE
        )
        if not_like_match:
            return {
                'type': 'NOT',
                'condition': {
                    'type': 'LIKE',
                    'column': not_like_match.group(1),
                    'pattern': not_like_match.group(2)
                }
            }

        # LIKE
        like_match = re.match(
            r"(\w+(?:\.\w+)?)\s+LIKE\s+'(.*?)'",
            expr, re.IGNORECASE
        )
        if like_match:
            return {
                'type': 'LIKE',
                'column': like_match.group(1),
                'pattern': like_match.group(2)
            }

        # Standard comparison: column OP value
        for op in self.OPERATORS:
            # Use regex that won't confuse <= with < + = etc.
            escaped_op = re.escape(op)
            comp_match = re.match(
                r'(\w+(?:\.\w+)?)\s*' + escaped_op + r'\s*(.*?)$',
                expr
            )
            if comp_match:
                column = comp_match.group(1).strip()
                value_str = comp_match.group(2).strip()
                value = self._parse_value(value_str)
                actual_op = op
                if actual_op == '<>':
                    actual_op = '!='
                return {
                    'type': 'comparison',
                    'column': column,
                    'operator': actual_op,
                    'value': value
                }

        raise ValueError(f"Cannot parse WHERE condition: {expr}")

    def _split_by_keyword(self, expr: str, keyword: str) -> List[str]:
        """
        Split expression by a keyword (AND/OR), respecting parentheses,
        quoted strings, and BETWEEN...AND... constructs.
        """
        parts = []
        depth = 0
        in_quotes = False
        quote_char = None
        current = ""
        i = 0
        kw_len = len(keyword)
        in_between = False  # Track BETWEEN...AND context

        while i < len(expr):
            ch = expr[i]

            if in_quotes:
                current += ch
                if ch == quote_char:
                    in_quotes = False
                i += 1
                continue

            if ch in ("'", '"'):
                in_quotes = True
                quote_char = ch
                current += ch
                i += 1
                continue

            if ch == '(':
                depth += 1
                current += ch
                i += 1
                continue

            if ch == ')':
                depth -= 1
                current += ch
                i += 1
                continue

            if depth == 0:
                # Check for BETWEEN keyword to track context
                remaining_upper = expr[i:].upper()
                if remaining_upper.startswith('BETWEEN') and (
                    i == 0 or not expr[i - 1].isalnum()
                ) and (
                    i + 7 >= len(expr) or not expr[i + 7].isalnum()
                ):
                    in_between = True

                # Check if current position starts with the keyword
                remaining = expr[i:]
                pattern = re.compile(r'\b' + keyword + r'\b', re.IGNORECASE)
                m = pattern.match(remaining)
                if m:
                    before_ok = (i == 0 or expr[i - 1] in (' ', '\t', ')'))
                    after_pos = i + m.end()
                    after_ok = (after_pos >= len(expr) or expr[after_pos] in (' ', '\t', '('))
                    if before_ok and after_ok:
                        # If this AND is part of BETWEEN...AND, skip it
                        if keyword.upper() == 'AND' and in_between:
                            in_between = False  # consume the BETWEEN context
                            current += expr[i:i + m.end()]
                            i += m.end()
                            continue

                        parts.append(current)
                        current = ""
                        i += m.end()
                        continue

            current += ch
            i += 1

        parts.append(current)
        return parts

    def _find_matching_paren(self, s: str, start: int) -> int:
        """Find the matching closing parenthesis."""
        depth = 0
        for i in range(start, len(s)):
            if s[i] == '(':
                depth += 1
            elif s[i] == ')':
                depth -= 1
                if depth == 0:
                    return i
        return -1

    # ---- UPDATE ----

    def _parse_update(self) -> Dict[str, Any]:
        """
        Parse UPDATE statement.
        Format: UPDATE table_name SET col1=val1, col2=val2 [WHERE condition];
        """
        # Split at WHERE if present
        query_upper = self.query.upper()
        where_pos = self._find_keyword_pos(self.query, 'WHERE')

        if where_pos >= 0:
            main_part = self.query[:where_pos].strip()
            where_str = self.query[where_pos + 5:].strip()  # len('WHERE') == 5
            where_clause = self._parse_complex_where(where_str)
        else:
            main_part = self.query
            where_clause = None

        pattern = r'UPDATE\s+(\w+)\s+SET\s+(.*?)$'
        match = re.search(pattern, main_part, re.IGNORECASE)

        if not match:
            raise ValueError("Invalid UPDATE syntax")

        table_name = match.group(1)
        set_clause = match.group(2)

        # Parse SET clause
        updates = {}
        for assignment in set_clause.split(','):
            assignment = assignment.strip()
            if '=' not in assignment:
                raise ValueError(f"Invalid SET clause: {assignment}")

            col, val = assignment.split('=', 1)
            col = col.strip()
            val = val.strip()
            updates[col] = self._parse_value(val)

        return {
            'command': 'UPDATE',
            'table': table_name,
            'updates': updates,
            'where': where_clause
        }

    # ---- DELETE ----

    def _parse_delete(self) -> Dict[str, Any]:
        """
        Parse DELETE statement.
        Format: DELETE FROM table_name [WHERE condition];
        """
        pattern = r'DELETE\s+FROM\s+(\w+)'
        match = re.search(pattern, self.query, re.IGNORECASE)

        if not match:
            raise ValueError("Invalid DELETE syntax")

        table_name = match.group(1)

        # Parse WHERE clause if present
        where_clause = None
        where_pos = self._find_keyword_pos(self.query, 'WHERE')
        if where_pos >= 0:
            where_str = self.query[where_pos + 5:].strip()
            where_clause = self._parse_complex_where(where_str)

        return {
            'command': 'DELETE',
            'table': table_name,
            'where': where_clause
        }

    # ---- Utility Methods ----

    def _find_keyword_pos(self, query: str, keyword: str) -> int:
        """Find the position of a top-level keyword (not inside parens/quotes)."""
        depth = 0
        in_quotes = False
        quote_char = None
        kw_upper = keyword.upper()
        kw_len = len(keyword)

        for i in range(len(query)):
            ch = query[i]

            if in_quotes:
                if ch == quote_char:
                    in_quotes = False
                continue

            if ch in ("'", '"'):
                in_quotes = True
                quote_char = ch
                continue

            if ch == '(':
                depth += 1
            elif ch == ')':
                depth -= 1

            if depth == 0 and query[i:i + kw_len].upper() == kw_upper:
                # Check word boundaries
                before_ok = (i == 0 or not query[i - 1].isalnum())
                after_ok = (i + kw_len >= len(query) or not query[i + kw_len].isalnum())
                if before_ok and after_ok:
                    return i

        return -1

    def _split_respecting_parens(self, s: str) -> List[str]:
        """Split by comma, respecting parentheses and quotes."""
        parts = []
        depth = 0
        in_quotes = False
        quote_char = None
        current = ""

        for ch in s:
            if in_quotes:
                current += ch
                if ch == quote_char:
                    in_quotes = False
                continue

            if ch in ("'", '"'):
                in_quotes = True
                quote_char = ch
                current += ch
                continue

            if ch == '(':
                depth += 1
                current += ch
            elif ch == ')':
                depth -= 1
                current += ch
            elif ch == ',' and depth == 0:
                parts.append(current)
                current = ""
            else:
                current += ch

        if current.strip():
            parts.append(current)

        return parts

    def _parse_values(self, values_str: str) -> List[Any]:
        """Parse comma-separated values."""
        values = []
        current = ""
        in_quotes = False

        for char in values_str:
            if char == "'" or char == '"':
                in_quotes = not in_quotes
            elif char == ',' and not in_quotes:
                values.append(self._parse_value(current.strip()))
                current = ""
                continue
            current += char

        if current.strip():
            values.append(self._parse_value(current.strip()))

        return values

    def _parse_value(self, value_str: str) -> Any:
        """Parse a single value and convert to appropriate type."""
        value_str = value_str.strip()

        # NULL
        if value_str.upper() == 'NULL':
            return None

        # String (quoted)
        if (value_str.startswith("'") and value_str.endswith("'")) or \
           (value_str.startswith('"') and value_str.endswith('"')):
            return value_str[1:-1]

        # Boolean
        if value_str.upper() in ['TRUE', 'FALSE']:
            return value_str.upper() == 'TRUE'

        # Integer
        try:
            return int(value_str)
        except ValueError:
            pass

        # Float
        try:
            return float(value_str)
        except ValueError:
            pass

        # Return as string if all else fails
        return value_str
