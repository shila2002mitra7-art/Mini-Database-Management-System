"""
Query Executor Module (Enhanced)
Executes parsed SQL commands using the storage engine and schema manager.

Supports:
- All basic CRUD operations
- Complex WHERE evaluation (AND, OR, NOT, LIKE, IN, BETWEEN, IS NULL)
- GROUP BY with aggregate functions (COUNT, SUM, AVG, MIN, MAX)
- ORDER BY with ASC/DESC
- JOINs (INNER, LEFT, CROSS)
- CREATE/DROP INDEX
- Index-based query acceleration
"""

import re
from typing import Dict, List, Any, Optional, Callable
from src.storage.storage_engine import StorageEngine
from src.storage.schema_manager import SchemaManager
from src.concurrency.lock_manager import LockManager, LockMode


class QueryExecutor:
    """Enhanced query executor with GROUP BY, ORDER BY, JOIN, and complex WHERE."""

    def __init__(self, storage_engine: StorageEngine, schema_manager: SchemaManager,
                 lock_manager: LockManager = None):
        """
        Initialize query executor.

        Args:
            storage_engine: Storage engine instance
            schema_manager: Schema manager instance
            lock_manager: Optional lock manager for concurrency control
        """
        self.storage = storage_engine
        self.schema = schema_manager
        self.lock_manager = lock_manager or LockManager()

    def execute(self, parsed_query: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute a parsed SQL command.

        Args:
            parsed_query: Parsed query dictionary from SQLParser

        Returns:
            Execution result dictionary
        """
        command = parsed_query['command']

        if command == 'CREATE':
            return self._execute_create(parsed_query)
        elif command == 'DROP':
            return self._execute_drop(parsed_query)
        elif command == 'INSERT':
            return self._execute_insert(parsed_query)
        elif command == 'SELECT':
            return self._execute_select(parsed_query)
        elif command == 'UPDATE':
            return self._execute_update(parsed_query)
        elif command == 'DELETE':
            return self._execute_delete(parsed_query)
        elif command == 'CREATE_INDEX':
            return self._execute_create_index(parsed_query)
        elif command == 'DROP_INDEX':
            return self._execute_drop_index(parsed_query)
        else:
            raise ValueError(f"Unsupported command: {command}")

    # ---- CREATE / DROP ----

    def _execute_create(self, query: Dict[str, Any]) -> Dict[str, Any]:
        """Execute CREATE TABLE command."""
        table_name = query['table']
        columns = query['columns']

        txn_id = self.lock_manager.begin_transaction()
        try:
            self.lock_manager.table_lock(txn_id, table_name, LockMode.EXCLUSIVE)
            self.schema.create_table(table_name, columns)
            self.storage.create_table_file(table_name)
            return {
                'success': True,
                'message': f"Table '{table_name}' created successfully.",
                'rows_affected': 0
            }
        finally:
            self.lock_manager.release_all_locks(txn_id)

    def _execute_drop(self, query: Dict[str, Any]) -> Dict[str, Any]:
        """Execute DROP TABLE command."""
        table_name = query['table']

        txn_id = self.lock_manager.begin_transaction()
        try:
            self.lock_manager.table_lock(txn_id, table_name, LockMode.EXCLUSIVE)
            self.schema.drop_table(table_name)
            self.storage.drop_table_file(table_name)
            return {
                'success': True,
                'message': f"Table '{table_name}' dropped successfully.",
                'rows_affected': 0
            }
        finally:
            self.lock_manager.release_all_locks(txn_id)

    # ---- INSERT ----

    def _execute_insert(self, query: Dict[str, Any]) -> Dict[str, Any]:
        """Execute INSERT command."""
        table_name = query['table']
        values = query['values']

        txn_id = self.lock_manager.begin_transaction()
        try:
            self.lock_manager.table_lock(txn_id, table_name, LockMode.EXCLUSIVE)
            validated_row = self.schema.validate_row(table_name, values)
            self.storage.insert_row(table_name, validated_row)
            return {
                'success': True,
                'message': "1 row inserted.",
                'rows_affected': 1
            }
        finally:
            self.lock_manager.release_all_locks(txn_id)

    # ---- SELECT (with JOIN, GROUP BY, ORDER BY) ----

    def _execute_select(self, query: Dict[str, Any]) -> Dict[str, Any]:
        """Execute SELECT command with full support for JOINs, GROUP BY, ORDER BY."""
        table_name = query['table']
        columns_spec = query['columns']
        where_clause = query.get('where')
        joins = query.get('joins', [])
        group_by = query.get('group_by')
        order_by = query.get('order_by')

        txn_id = self.lock_manager.begin_transaction()
        try:
            self.lock_manager.table_lock(txn_id, table_name, LockMode.SHARED)

            # Get schema for the main table
            schema = self.schema.get_schema(table_name)
            schema_columns = [col['name'] for col in schema['columns']]
            column_defs = schema['columns']

            # Read all rows from the main table
            all_rows = self.storage.select_all_rows(table_name)

            # If there are JOINs, process them
            if joins:
                all_rows, schema_columns, column_defs = self._process_joins(
                    table_name, all_rows, schema_columns, column_defs,
                    joins, txn_id
                )

            # Apply WHERE filter
            if where_clause:
                where_func = self._build_complex_where_function(
                    where_clause, schema_columns, column_defs
                )
                all_rows = [row for row in all_rows if where_func(row)]

            # Apply GROUP BY
            has_aggregates = any(isinstance(c, dict) and 'function' in c for c in columns_spec)

            if group_by or has_aggregates:
                all_rows, result_columns = self._process_group_by(
                    all_rows, schema_columns, column_defs, columns_spec, group_by
                )
            else:
                # Standard column projection
                if columns_spec == ['*']:
                    result_columns = schema_columns
                else:
                    result_columns = []
                    project_indices = []
                    for col_spec in columns_spec:
                        if isinstance(col_spec, str):
                            col_name = col_spec
                            if col_name in schema_columns:
                                project_indices.append(schema_columns.index(col_name))
                                result_columns.append(col_name)
                            elif '.' in col_name:
                                # table.column notation
                                if col_name in schema_columns:
                                    project_indices.append(schema_columns.index(col_name))
                                    result_columns.append(col_name)
                                else:
                                    # Try just the column part
                                    simple_name = col_name.split('.')[-1]
                                    if simple_name in schema_columns:
                                        project_indices.append(schema_columns.index(simple_name))
                                        result_columns.append(col_name)
                                    else:
                                        raise ValueError(f"Column '{col_name}' not found")
                            else:
                                raise ValueError(f"Column '{col_name}' not found")
                        elif isinstance(col_spec, dict):
                            if 'alias' in col_spec and 'function' not in col_spec:
                                col_name = col_spec['column']
                                alias = col_spec['alias']
                                if col_name in schema_columns:
                                    project_indices.append(schema_columns.index(col_name))
                                    result_columns.append(alias)
                                else:
                                    raise ValueError(f"Column '{col_name}' not found")

                    if project_indices:
                        all_rows = [[row[i] for i in project_indices] for row in all_rows]

            # Apply ORDER BY
            if order_by:
                all_rows = self._apply_order_by(all_rows, result_columns, order_by)

            return {
                'success': True,
                'columns': result_columns,
                'rows': all_rows,
                'message': f"{len(all_rows)} row(s) returned.",
                'rows_affected': len(all_rows)
            }
        finally:
            self.lock_manager.release_all_locks(txn_id)

    # ---- JOIN Processing ----

    def _process_joins(self, main_table: str, main_rows: List[List[Any]],
                       main_columns: List[str], main_col_defs: List[Dict],
                       joins: List[Dict], txn_id: int) -> tuple:
        """
        Process JOIN operations.
        Returns (joined_rows, combined_columns, combined_col_defs).
        """
        current_rows = main_rows
        current_columns = list(main_columns)
        current_col_defs = list(main_col_defs)

        for join_spec in joins:
            join_type = join_spec['type']
            join_table = join_spec['table']
            join_cond = join_spec['condition']

            # Lock the join table
            self.lock_manager.table_lock(txn_id, join_table, LockMode.SHARED)

            # Get schema and data for join table
            join_schema = self.schema.get_schema(join_table)
            join_columns = [col['name'] for col in join_schema['columns']]
            join_col_defs = join_schema['columns']
            join_rows = self.storage.select_all_rows(join_table)

            # Resolve join condition column indices
            left_col = join_cond['left_column']
            right_col = join_cond['right_column']

            # Find left column index in current_columns
            left_idx = None
            if left_col in current_columns:
                left_idx = current_columns.index(left_col)
            else:
                # Try with table prefix
                prefixed = f"{join_cond['left_table']}.{left_col}"
                if prefixed in current_columns:
                    left_idx = current_columns.index(prefixed)

            if left_idx is None:
                raise ValueError(f"Join column '{left_col}' not found in current result set")

            # Find right column index in join table
            right_idx = None
            if right_col in join_columns:
                right_idx = join_columns.index(right_col)

            if right_idx is None:
                raise ValueError(f"Join column '{right_col}' not found in table '{join_table}'")

            # Build combined column set
            combined_columns = list(current_columns)
            combined_col_defs = list(current_col_defs)
            for jc, jd in zip(join_columns, join_col_defs):
                # Prefix with table name if collision
                if jc in combined_columns:
                    combined_columns.append(f"{join_table}.{jc}")
                else:
                    combined_columns.append(jc)
                combined_col_defs.append(jd)

            # Perform join
            result_rows = []

            if join_type == 'INNER JOIN':
                for left_row in current_rows:
                    for right_row in join_rows:
                        if left_row[left_idx] == right_row[right_idx]:
                            result_rows.append(list(left_row) + list(right_row))

            elif join_type == 'LEFT JOIN':
                for left_row in current_rows:
                    matched = False
                    for right_row in join_rows:
                        if left_row[left_idx] == right_row[right_idx]:
                            result_rows.append(list(left_row) + list(right_row))
                            matched = True
                    if not matched:
                        # No match - fill with NULLs
                        null_row = [None] * len(join_columns)
                        result_rows.append(list(left_row) + null_row)

            elif join_type == 'CROSS JOIN':
                for left_row in current_rows:
                    for right_row in join_rows:
                        result_rows.append(list(left_row) + list(right_row))

            else:
                raise ValueError(f"Unsupported join type: {join_type}")

            current_rows = result_rows
            current_columns = combined_columns
            current_col_defs = combined_col_defs

        return current_rows, current_columns, current_col_defs

    # ---- GROUP BY with Aggregates ----

    def _process_group_by(self, rows: List[List[Any]],
                          schema_columns: List[str],
                          column_defs: List[Dict],
                          columns_spec: List,
                          group_by_cols: Optional[List[str]]) -> tuple:
        """
        Process GROUP BY with aggregate functions.
        Returns (result_rows, result_columns).
        """
        if not group_by_cols:
            # No GROUP BY but has aggregates - treat entire result as one group
            group_by_cols = []

        # Find group key column indices
        group_indices = []
        for gc in group_by_cols:
            if gc in schema_columns:
                group_indices.append(schema_columns.index(gc))
            else:
                raise ValueError(f"GROUP BY column '{gc}' not found")

        # Group rows
        groups: Dict[tuple, List[List[Any]]] = {}
        for row in rows:
            key = tuple(row[i] for i in group_indices) if group_indices else ()
            if key not in groups:
                groups[key] = []
            groups[key].append(row)

        # Process output columns
        result_columns = []
        column_processors = []

        for col_spec in columns_spec:
            if isinstance(col_spec, str):
                if col_spec == '*':
                    # With GROUP BY, * doesn't make sense generally
                    for gc in group_by_cols:
                        result_columns.append(gc)
                        idx = schema_columns.index(gc)
                        column_processors.append(('group_key', idx))
                    continue

                # Must be a GROUP BY column
                if col_spec in group_by_cols:
                    result_columns.append(col_spec)
                    idx = schema_columns.index(col_spec)
                    column_processors.append(('group_key', idx))
                else:
                    raise ValueError(
                        f"Column '{col_spec}' must be in GROUP BY or use an aggregate function"
                    )

            elif isinstance(col_spec, dict) and 'function' in col_spec:
                func = col_spec['function']
                col = col_spec['column']
                alias = col_spec.get('alias', f"{func.lower()}_{col}")

                result_columns.append(alias)

                if col == '*':
                    col_idx = None
                elif col in schema_columns:
                    col_idx = schema_columns.index(col)
                else:
                    raise ValueError(f"Aggregate column '{col}' not found")

                column_processors.append(('aggregate', func, col_idx))

            elif isinstance(col_spec, dict) and 'alias' in col_spec:
                col_name = col_spec['column']
                alias = col_spec['alias']
                if col_name in group_by_cols:
                    result_columns.append(alias)
                    idx = schema_columns.index(col_name)
                    column_processors.append(('group_key', idx))
                else:
                    raise ValueError(
                        f"Column '{col_name}' must be in GROUP BY or use an aggregate"
                    )

        # Build result rows
        result_rows = []
        for key, group_rows in groups.items():
            result_row = []
            for proc in column_processors:
                if proc[0] == 'group_key':
                    col_idx = proc[1]
                    result_row.append(group_rows[0][col_idx])
                elif proc[0] == 'aggregate':
                    func = proc[1]
                    col_idx = proc[2]
                    value = self._compute_aggregate(func, col_idx, group_rows)
                    result_row.append(value)
            result_rows.append(result_row)

        return result_rows, result_columns

    def _compute_aggregate(self, func: str, col_idx: Optional[int],
                           rows: List[List[Any]]) -> Any:
        """Compute an aggregate function on a group of rows."""
        if func == 'COUNT':
            if col_idx is None:
                return len(rows)
            return sum(1 for row in rows if col_idx < len(row) and row[col_idx] is not None)

        if col_idx is None:
            raise ValueError(f"{func} requires a column (not *)")

        values = [row[col_idx] for row in rows
                  if col_idx < len(row) and row[col_idx] is not None]

        if not values:
            return None

        if func == 'SUM':
            return sum(values)
        elif func == 'AVG':
            return round(sum(values) / len(values), 2)
        elif func == 'MIN':
            return min(values)
        elif func == 'MAX':
            return max(values)
        else:
            raise ValueError(f"Unknown aggregate function: {func}")

    # ---- ORDER BY ----

    def _apply_order_by(self, rows: List[List[Any]], columns: List[str],
                        order_by: List[Dict]) -> List[List[Any]]:
        """Apply ORDER BY sorting."""
        if not order_by:
            return rows

        # Build sort key
        sort_specs = []
        for spec in order_by:
            col = spec['column']
            direction = spec.get('direction', 'ASC')

            if col in columns:
                idx = columns.index(col)
            else:
                # Try without table prefix
                simple = col.split('.')[-1] if '.' in col else col
                if simple in columns:
                    idx = columns.index(simple)
                else:
                    raise ValueError(f"ORDER BY column '{col}' not found")

            sort_specs.append((idx, direction == 'DESC'))

        def sort_key(row):
            keys = []
            for idx, desc in sort_specs:
                val = row[idx] if idx < len(row) else None
                # Handle None values
                if val is None:
                    keys.append((1, None))  # NULLs last
                else:
                    keys.append((0, val))
            return keys

        # Multi-pass sort for mixed ASC/DESC
        # Python's sort is stable, so we can sort from last to first
        for idx, desc in reversed(sort_specs):
            rows.sort(
                key=lambda row: (
                    (1, '') if (idx >= len(row) or row[idx] is None)
                    else (0, row[idx])
                ),
                reverse=desc
            )

        return rows

    # ---- Complex WHERE Function Builder ----

    def _build_complex_where_function(self, where_clause: Dict[str, Any],
                                       schema_columns: List[str],
                                       column_defs: List[Dict[str, str]]) -> Callable:
        """
        Build a filter function from a complex WHERE clause tree.
        Supports AND, OR, NOT, LIKE, IN, BETWEEN, IS NULL, comparison.
        """
        clause_type = where_clause.get('type', 'comparison')

        if clause_type == 'comparison':
            return self._build_comparison_func(where_clause, schema_columns, column_defs)

        elif clause_type == 'AND':
            sub_funcs = [
                self._build_complex_where_function(c, schema_columns, column_defs)
                for c in where_clause['conditions']
            ]
            return lambda row: all(f(row) for f in sub_funcs)

        elif clause_type == 'OR':
            sub_funcs = [
                self._build_complex_where_function(c, schema_columns, column_defs)
                for c in where_clause['conditions']
            ]
            return lambda row: any(f(row) for f in sub_funcs)

        elif clause_type == 'NOT':
            inner_func = self._build_complex_where_function(
                where_clause['condition'], schema_columns, column_defs
            )
            return lambda row: not inner_func(row)

        elif clause_type == 'LIKE':
            column = where_clause['column']
            pattern = where_clause['pattern']
            col_idx = self._resolve_column_index(column, schema_columns)

            # Convert SQL LIKE pattern to regex
            regex_pattern = '^' + re.escape(pattern).replace('%', '.*').replace('_', '.') + '$'
            compiled = re.compile(regex_pattern, re.IGNORECASE)

            return lambda row, ci=col_idx, rp=compiled: (
                ci < len(row) and row[ci] is not None and
                bool(rp.match(str(row[ci])))
            )

        elif clause_type == 'IN':
            column = where_clause['column']
            values = where_clause['values']
            col_idx = self._resolve_column_index(column, schema_columns)

            return lambda row, ci=col_idx, vs=values: (
                ci < len(row) and row[ci] in vs
            )

        elif clause_type == 'BETWEEN':
            column = where_clause['column']
            low = where_clause['low']
            high = where_clause['high']
            col_idx = self._resolve_column_index(column, schema_columns)

            # Type-cast bounds
            if col_idx < len(column_defs):
                col_type = column_defs[col_idx]['type']
                low = self.schema._cast_value(low, col_type)
                high = self.schema._cast_value(high, col_type)

            return lambda row, ci=col_idx, lo=low, hi=high: (
                ci < len(row) and row[ci] is not None and
                lo <= row[ci] <= hi
            )

        elif clause_type == 'IS_NULL':
            column = where_clause['column']
            col_idx = self._resolve_column_index(column, schema_columns)
            return lambda row, ci=col_idx: ci < len(row) and row[ci] is None

        elif clause_type == 'IS_NOT_NULL':
            column = where_clause['column']
            col_idx = self._resolve_column_index(column, schema_columns)
            return lambda row, ci=col_idx: ci < len(row) and row[ci] is not None

        else:
            raise ValueError(f"Unknown WHERE clause type: {clause_type}")

    def _build_comparison_func(self, where_clause: Dict[str, Any],
                                schema_columns: List[str],
                                column_defs: List[Dict[str, str]]) -> Callable:
        """Build a comparison filter function."""
        column = where_clause['column']
        operator = where_clause['operator']
        value = where_clause['value']

        col_idx = self._resolve_column_index(column, schema_columns)

        # Type-cast the comparison value
        if col_idx < len(column_defs):
            col_type = column_defs[col_idx]['type']
            try:
                value = self.schema._cast_value(value, col_type)
            except (ValueError, TypeError):
                pass  # Keep original value

        def where_func(row, ci=col_idx, op=operator, v=value):
            if ci >= len(row) or row[ci] is None:
                return False
            row_value = row[ci]

            if op == '=':
                return row_value == v
            elif op == '!=':
                return row_value != v
            elif op == '<':
                return row_value < v
            elif op == '>':
                return row_value > v
            elif op == '<=':
                return row_value <= v
            elif op == '>=':
                return row_value >= v
            else:
                raise ValueError(f"Unsupported operator: {op}")

        return where_func

    def _resolve_column_index(self, column: str, schema_columns: List[str]) -> int:
        """Resolve a column name to its index in the schema."""
        if column in schema_columns:
            return schema_columns.index(column)

        # Try with table.column notation - match just the column part
        for i, sc in enumerate(schema_columns):
            if '.' in sc and sc.split('.')[-1] == column:
                return i
            if '.' in column and column.split('.')[-1] == sc:
                return i

        raise ValueError(f"Column '{column}' does not exist")

    # ---- UPDATE ----

    def _execute_update(self, query: Dict[str, Any]) -> Dict[str, Any]:
        """Execute UPDATE command."""
        table_name = query['table']
        updates = query['updates']
        where_clause = query.get('where')

        txn_id = self.lock_manager.begin_transaction()
        try:
            self.lock_manager.table_lock(txn_id, table_name, LockMode.EXCLUSIVE)

            validated_updates = self.schema.validate_update(table_name, updates)
            schema = self.schema.get_schema(table_name)
            schema_columns = [col['name'] for col in schema['columns']]

            def update_func(row):
                new_row = row.copy()
                for col_name, value in validated_updates.items():
                    col_index = schema_columns.index(col_name)
                    new_row[col_index] = value
                return new_row

            where_func = None
            if where_clause:
                where_func = self._build_complex_where_function(
                    where_clause, schema_columns, schema['columns']
                )

            rows_updated = self.storage.update_rows(table_name, update_func, where_func)

            return {
                'success': True,
                'message': f"{rows_updated} row(s) updated.",
                'rows_affected': rows_updated
            }
        finally:
            self.lock_manager.release_all_locks(txn_id)

    # ---- DELETE ----

    def _execute_delete(self, query: Dict[str, Any]) -> Dict[str, Any]:
        """Execute DELETE command."""
        table_name = query['table']
        where_clause = query.get('where')

        txn_id = self.lock_manager.begin_transaction()
        try:
            self.lock_manager.table_lock(txn_id, table_name, LockMode.EXCLUSIVE)

            schema = self.schema.get_schema(table_name)
            schema_columns = [col['name'] for col in schema['columns']]

            where_func = None
            if where_clause:
                where_func = self._build_complex_where_function(
                    where_clause, schema_columns, schema['columns']
                )

            rows_deleted = self.storage.delete_rows(table_name, where_func)

            return {
                'success': True,
                'message': f"{rows_deleted} row(s) deleted.",
                'rows_affected': rows_deleted
            }
        finally:
            self.lock_manager.release_all_locks(txn_id)

    # ---- CREATE/DROP INDEX ----

    def _execute_create_index(self, query: Dict[str, Any]) -> Dict[str, Any]:
        """Execute CREATE INDEX command."""
        table_name = query['table']
        column_name = query['column']
        index_type = query.get('index_type', 'BTREE')
        index_name = query.get('index_name', f"idx_{table_name}_{column_name}")

        txn_id = self.lock_manager.begin_transaction()
        try:
            self.lock_manager.table_lock(txn_id, table_name, LockMode.EXCLUSIVE)

            # Validate column exists
            schema = self.schema.get_schema(table_name)
            schema_columns = [col['name'] for col in schema['columns']]
            if column_name not in schema_columns:
                raise ValueError(f"Column '{column_name}' does not exist in table '{table_name}'")

            col_idx = schema_columns.index(column_name)

            # Register and create the index
            self.storage.register_index_column(table_name, column_name, col_idx)
            self.storage.create_index(table_name, column_name, col_idx, index_type, index_name)

            return {
                'success': True,
                'message': f"{index_type} index '{index_name}' created on {table_name}({column_name}).",
                'rows_affected': 0
            }
        finally:
            self.lock_manager.release_all_locks(txn_id)

    def _execute_drop_index(self, query: Dict[str, Any]) -> Dict[str, Any]:
        """Execute DROP INDEX command."""
        table_name = query['table']
        index_name = query['index_name']

        txn_id = self.lock_manager.begin_transaction()
        try:
            self.lock_manager.table_lock(txn_id, table_name, LockMode.EXCLUSIVE)

            # Find the column for this index name
            # Convention: index_name is usually idx_table_column
            # Try to extract column name
            prefix = f"idx_{table_name}_"
            if index_name.startswith(prefix):
                column_name = index_name[len(prefix):]
            else:
                column_name = index_name

            self.storage.drop_index(table_name, column_name, index_name)

            return {
                'success': True,
                'message': f"Index '{index_name}' dropped.",
                'rows_affected': 0
            }
        finally:
            self.lock_manager.release_all_locks(txn_id)
