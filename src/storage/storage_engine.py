"""
Storage Engine Module (Enhanced)
Integrates disk-based page storage, buffer pool, and index management.
Falls back to JSON-based storage for backward compatibility.
"""

import json
import os
from typing import List, Dict, Any, Optional

from src.disk.disk_manager import DiskManager
from src.buffer.buffer_pool import BufferPool
from src.index.bplus_tree import BPlusTree
from src.index.hash_index import HashIndex


class StorageEngine:
    """
    Enhanced storage engine with:
    - Page-based disk storage via DiskManager
    - In-memory page caching via BufferPool
    - B+ Tree and Hash indexes
    """

    def __init__(self, data_dir: str = "data/tables", use_buffer_pool: bool = True,
                 buffer_pool_size: int = 64):
        """
        Initialize storage engine.

        Args:
            data_dir: Directory to store table data files
            use_buffer_pool: Whether to use the buffer pool
            buffer_pool_size: Number of pages to cache in buffer pool
        """
        self.data_dir = data_dir
        self.use_buffer_pool = use_buffer_pool
        os.makedirs(data_dir, exist_ok=True)

        # Initialize disk manager
        pages_dir = os.path.join(os.path.dirname(data_dir), "pages")
        self.disk_manager = DiskManager(pages_dir)

        # Initialize buffer pool
        if use_buffer_pool:
            self.buffer_pool = BufferPool(self.disk_manager, buffer_pool_size)
        else:
            self.buffer_pool = None

        # Index storage: table_name -> { column_name -> index_object }
        self._indexes: Dict[str, Dict[str, Any]] = {}
        self._index_types: Dict[str, Dict[str, str]] = {}  # table -> {col -> "BTREE"/"HASH"}

        # Index directory
        self.index_dir = os.path.join(os.path.dirname(data_dir), "indexes")
        os.makedirs(self.index_dir, exist_ok=True)

    # ---- Table File Operations ----

    def create_table_file(self, table_name: str) -> None:
        """Create an empty data file for a table."""
        # Create JSON file (backward compat)
        data_file = self._get_data_file(table_name)
        with open(data_file, 'w') as f:
            json.dump([], f)

        # Create page-based file
        self.disk_manager.create_table_file(table_name)

    def drop_table_file(self, table_name: str) -> None:
        """Delete the data file for a table."""
        # Remove JSON file
        data_file = self._get_data_file(table_name)
        if os.path.exists(data_file):
            os.remove(data_file)

        # Remove page-based file
        if self.buffer_pool:
            self.buffer_pool.evict_table(table_name)
        self.disk_manager.drop_table_file(table_name)

        # Remove indexes
        self._drop_all_indexes(table_name)

    # ---- Row Operations ----

    def insert_row(self, table_name: str, row: List[Any]) -> None:
        """Insert a row into a table."""
        rows = self._read_table(table_name)
        row_id = len(rows)
        rows.append(row)
        self._write_table(table_name, rows)

        # Update indexes
        self._index_insert(table_name, row, row_id)

    def select_rows(self, table_name: str,
                    column_indices: Optional[List[int]] = None,
                    where_func: Optional[callable] = None) -> List[List[Any]]:
        """Select rows from a table."""
        rows = self._read_table(table_name)

        # Apply WHERE filter
        if where_func:
            rows = [row for row in rows if where_func(row)]

        # Project columns
        if column_indices is not None:
            rows = [[row[i] for i in column_indices] for row in rows]

        return rows

    def select_all_rows(self, table_name: str) -> List[List[Any]]:
        """Read all rows without any filtering."""
        return self._read_table(table_name)

    def update_rows(self, table_name: str,
                    update_func: callable,
                    where_func: Optional[callable] = None) -> int:
        """Update rows in a table."""
        rows = self._read_table(table_name)
        updated_count = 0

        for i, row in enumerate(rows):
            if where_func is None or where_func(row):
                rows[i] = update_func(row)
                updated_count += 1

        self._write_table(table_name, rows)

        # Rebuild indexes for this table
        self._rebuild_indexes(table_name, rows)

        return updated_count

    def delete_rows(self, table_name: str,
                    where_func: Optional[callable] = None) -> int:
        """Delete rows from a table."""
        rows = self._read_table(table_name)

        if where_func is None:
            deleted_count = len(rows)
            self._write_table(table_name, [])
            self._rebuild_indexes(table_name, [])
            return deleted_count

        original_count = len(rows)
        rows = [row for row in rows if not where_func(row)]
        deleted_count = original_count - len(rows)

        self._write_table(table_name, rows)
        self._rebuild_indexes(table_name, rows)

        return deleted_count

    def get_row_count(self, table_name: str) -> int:
        """Get the number of rows in a table."""
        rows = self._read_table(table_name)
        return len(rows)

    # ---- Index Operations ----

    def create_index(self, table_name: str, column_name: str,
                     column_index: int, index_type: str = "BTREE",
                     index_name: str = None) -> None:
        """
        Create an index on a column.

        Args:
            table_name: Table name
            column_name: Column to index
            column_index: Position of the column in the row
            index_type: "BTREE" or "HASH"
            index_name: Optional name for the index
        """
        if table_name not in self._indexes:
            self._indexes[table_name] = {}
            self._index_types[table_name] = {}

        # Create the index
        if index_type.upper() == "HASH":
            idx = HashIndex()
        else:
            idx = BPlusTree()

        # Populate from existing data
        rows = self._read_table(table_name)
        for row_id, row in enumerate(rows):
            if column_index < len(row):
                idx.insert(row[column_index], row_id)

        self._indexes[table_name][column_name] = idx
        self._index_types[table_name][column_name] = index_type.upper()

        # Persist index
        self._save_index(table_name, column_name)

    def drop_index(self, table_name: str, column_name: str = None,
                   index_name: str = None) -> None:
        """Drop an index."""
        if table_name in self._indexes:
            if column_name and column_name in self._indexes[table_name]:
                del self._indexes[table_name][column_name]
                if table_name in self._index_types:
                    self._index_types[table_name].pop(column_name, None)

                # Remove persisted file
                idx_file = os.path.join(self.index_dir, f"{table_name}_{column_name}.idx")
                if os.path.exists(idx_file):
                    os.remove(idx_file)

    def get_index(self, table_name: str, column_name: str) -> Optional[Any]:
        """Get an index for a table's column, if it exists."""
        if table_name in self._indexes:
            return self._indexes[table_name].get(column_name)
        return None

    def has_index(self, table_name: str, column_name: str) -> bool:
        """Check if an index exists for a column."""
        return (table_name in self._indexes and
                column_name in self._indexes[table_name])

    def get_index_type(self, table_name: str, column_name: str) -> Optional[str]:
        """Get the type of index on a column."""
        if table_name in self._index_types:
            return self._index_types[table_name].get(column_name)
        return None

    # ---- Buffer Pool Stats ----

    def get_buffer_stats(self) -> Dict[str, Any]:
        """Get buffer pool statistics."""
        if self.buffer_pool:
            return self.buffer_pool.get_stats()
        return {'status': 'Buffer pool disabled'}

    def flush(self) -> None:
        """Flush all pending writes."""
        if self.buffer_pool:
            self.buffer_pool.flush_all()

    # ---- Internal Methods ----

    def _read_table(self, table_name: str) -> List[List[Any]]:
        """Read all rows from a table file."""
        data_file = self._get_data_file(table_name)

        if not os.path.exists(data_file):
            return []

        with open(data_file, 'r') as f:
            return json.load(f)

    def _write_table(self, table_name: str, rows: List[List[Any]]) -> None:
        """Write rows to a table file."""
        data_file = self._get_data_file(table_name)

        with open(data_file, 'w') as f:
            json.dump(rows, f, indent=2)

        # Also write to page-based storage
        self.disk_manager.write_all_rows(table_name, rows)

    def _get_data_file(self, table_name: str) -> str:
        """Get the file path for a table's data."""
        return os.path.join(self.data_dir, f"{table_name}.json")

    def _index_insert(self, table_name: str, row: List[Any], row_id: int) -> None:
        """Update all indexes for a table after an insert."""
        if table_name not in self._indexes:
            return

        for col_name, idx in self._indexes[table_name].items():
            # Need column index - walk schemas if available
            # For now, assume indexes store the column index in _index_col_positions
            col_idx = self._get_index_col_position(table_name, col_name)
            if col_idx is not None and col_idx < len(row):
                idx.insert(row[col_idx], row_id)

    def _rebuild_indexes(self, table_name: str, rows: List[List[Any]]) -> None:
        """Rebuild all indexes for a table."""
        if table_name not in self._indexes:
            return

        for col_name in list(self._indexes[table_name].keys()):
            idx_type = self._index_types.get(table_name, {}).get(col_name, 'BTREE')
            col_idx = self._get_index_col_position(table_name, col_name)

            if col_idx is None:
                continue

            if idx_type == 'HASH':
                new_idx = HashIndex()
            else:
                new_idx = BPlusTree()

            for row_id, row in enumerate(rows):
                if col_idx < len(row):
                    new_idx.insert(row[col_idx], row_id)

            self._indexes[table_name][col_name] = new_idx
            self._save_index(table_name, col_name)

    def _drop_all_indexes(self, table_name: str) -> None:
        """Remove all indexes for a table."""
        if table_name in self._indexes:
            for col_name in list(self._indexes[table_name].keys()):
                idx_file = os.path.join(self.index_dir, f"{table_name}_{col_name}.idx")
                if os.path.exists(idx_file):
                    os.remove(idx_file)
            del self._indexes[table_name]
        self._index_types.pop(table_name, None)
        self._index_col_positions.pop(table_name, None) if hasattr(self, '_index_col_positions') else None

    def _save_index(self, table_name: str, col_name: str) -> None:
        """Persist an index to disk."""
        if table_name not in self._indexes or col_name not in self._indexes[table_name]:
            return
        idx = self._indexes[table_name][col_name]
        idx_file = os.path.join(self.index_dir, f"{table_name}_{col_name}.idx")
        idx.save_to_file(idx_file)

    def _get_index_col_position(self, table_name: str, col_name: str) -> Optional[int]:
        """Get the column index for an indexed column. Returns None if unknown."""
        if not hasattr(self, '_index_col_positions'):
            self._index_col_positions = {}
        return self._index_col_positions.get(table_name, {}).get(col_name)

    def register_index_column(self, table_name: str, col_name: str, col_index: int) -> None:
        """Register the column position for index lookups."""
        if not hasattr(self, '_index_col_positions'):
            self._index_col_positions = {}
        if table_name not in self._index_col_positions:
            self._index_col_positions[table_name] = {}
        self._index_col_positions[table_name][col_name] = col_index
