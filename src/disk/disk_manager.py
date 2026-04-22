"""
Disk Manager Module
Manages page-based binary storage on disk.
Each table is stored as a binary file with fixed-size pages.
Pages contain serialized rows using struct packing and JSON fallback.
"""

import os
import json
import struct
from typing import List, Any, Optional, Tuple


# Page and storage constants
PAGE_SIZE = 4096  # 4KB pages
HEADER_SIZE = 12  # page_id (4) + num_rows (4) + next_page (4)
MAX_ROW_SIZE = PAGE_SIZE - HEADER_SIZE - 4  # reserve 4 bytes for row length prefix


class Page:
    """
    Represents a single page in the storage system.
    A page is a fixed-size block of bytes containing serialized rows.
    """

    def __init__(self, page_id: int):
        self.page_id = page_id
        self.rows: List[List[Any]] = []
        self.dirty = False
        self.pin_count = 0
        self.next_page_id = -1  # -1 means no next page

    def add_row(self, row: List[Any]) -> bool:
        """
        Try to add a row to this page.
        Returns True if the row fits, False otherwise.
        """
        serialized = json.dumps(row).encode('utf-8')
        current_size = self._current_data_size()
        # 4 bytes for row length prefix + row data
        if current_size + 4 + len(serialized) > PAGE_SIZE - HEADER_SIZE:
            return False
        self.rows.append(row)
        self.dirty = True
        return True

    def remove_row(self, index: int) -> Optional[List[Any]]:
        """Remove a row by index."""
        if 0 <= index < len(self.rows):
            row = self.rows.pop(index)
            self.dirty = True
            return row
        return None

    def update_row(self, index: int, new_row: List[Any]) -> bool:
        """Update a row at the given index."""
        if 0 <= index < len(self.rows):
            self.rows[index] = new_row
            self.dirty = True
            return True
        return False

    def serialize(self) -> bytes:
        """Serialize the page to a fixed-size byte buffer."""
        buf = bytearray(PAGE_SIZE)

        # Header: page_id, num_rows, next_page_id
        struct.pack_into('!III', buf, 0, self.page_id, len(self.rows), 
                         self.next_page_id & 0xFFFFFFFF)

        offset = HEADER_SIZE
        for row in self.rows:
            row_bytes = json.dumps(row).encode('utf-8')
            row_len = len(row_bytes)
            if offset + 4 + row_len > PAGE_SIZE:
                break  # page full, skip remaining
            struct.pack_into('!I', buf, offset, row_len)
            offset += 4
            buf[offset:offset + row_len] = row_bytes
            offset += row_len

        return bytes(buf)

    @staticmethod
    def deserialize(data: bytes) -> 'Page':
        """Deserialize a page from a byte buffer."""
        if len(data) < HEADER_SIZE:
            raise ValueError("Invalid page data: too short")

        page_id, num_rows, next_page_raw = struct.unpack_from('!III', data, 0)

        page = Page(page_id)
        # Handle signed next_page_id
        if next_page_raw == 0xFFFFFFFF:
            page.next_page_id = -1
        else:
            page.next_page_id = next_page_raw

        offset = HEADER_SIZE
        for _ in range(num_rows):
            if offset + 4 > len(data):
                break
            row_len = struct.unpack_from('!I', data, offset)[0]
            offset += 4
            if offset + row_len > len(data):
                break
            row_bytes = data[offset:offset + row_len]
            row = json.loads(row_bytes.decode('utf-8'))
            page.rows.append(row)
            offset += row_len

        return page

    def _current_data_size(self) -> int:
        """Calculate current data size in the page."""
        size = 0
        for row in self.rows:
            row_bytes = json.dumps(row).encode('utf-8')
            size += 4 + len(row_bytes)
        return size

    def is_full(self) -> bool:
        """Check if the page cannot accept a typical row."""
        return self._current_data_size() > (PAGE_SIZE - HEADER_SIZE - 100)


class DiskManager:
    """
    Manages reading and writing pages to/from disk.
    Each table has its own file. Pages are stored contiguously.
    """

    def __init__(self, data_dir: str = "data/pages"):
        self.data_dir = data_dir
        os.makedirs(data_dir, exist_ok=True)
        # Track the number of pages per table
        self._page_counts = {}

    def _get_file_path(self, table_name: str) -> str:
        return os.path.join(self.data_dir, f"{table_name}.db")

    def create_table_file(self, table_name: str) -> None:
        """Create an empty table file with one empty page."""
        filepath = self._get_file_path(table_name)
        page = Page(0)
        with open(filepath, 'wb') as f:
            f.write(page.serialize())
        self._page_counts[table_name] = 1

    def drop_table_file(self, table_name: str) -> None:
        """Delete a table's data file."""
        filepath = self._get_file_path(table_name)
        if os.path.exists(filepath):
            os.remove(filepath)
        self._page_counts.pop(table_name, None)

    def read_page(self, table_name: str, page_id: int) -> Optional[Page]:
        """Read a specific page from disk."""
        filepath = self._get_file_path(table_name)
        if not os.path.exists(filepath):
            return None

        file_size = os.path.getsize(filepath)
        offset = page_id * PAGE_SIZE

        if offset >= file_size:
            return None

        with open(filepath, 'rb') as f:
            f.seek(offset)
            data = f.read(PAGE_SIZE)

        if len(data) < PAGE_SIZE:
            # Pad with zeros if the last page is short
            data = data + b'\x00' * (PAGE_SIZE - len(data))

        return Page.deserialize(data)

    def write_page(self, table_name: str, page: Page) -> None:
        """Write a page to disk."""
        filepath = self._get_file_path(table_name)
        data = page.serialize()

        # Ensure file is large enough
        if not os.path.exists(filepath):
            with open(filepath, 'wb') as f:
                pass  # create empty

        file_size = os.path.getsize(filepath)
        offset = page.page_id * PAGE_SIZE

        with open(filepath, 'r+b') as f:
            if offset > file_size:
                # Extend file with empty pages
                f.seek(file_size)
                f.write(b'\x00' * (offset - file_size))
            f.seek(offset)
            f.write(data)

        # Update page count
        new_count = page.page_id + 1
        current_count = self._page_counts.get(table_name, 0)
        if new_count > current_count:
            self._page_counts[table_name] = new_count

    def allocate_page(self, table_name: str) -> Page:
        """Allocate a new page for a table."""
        page_id = self.get_num_pages(table_name)
        page = Page(page_id)
        self.write_page(table_name, page)
        return page

    def get_num_pages(self, table_name: str) -> int:
        """Get the number of pages for a table."""
        if table_name in self._page_counts:
            return self._page_counts[table_name]

        filepath = self._get_file_path(table_name)
        if not os.path.exists(filepath):
            return 0

        file_size = os.path.getsize(filepath)
        count = max(1, (file_size + PAGE_SIZE - 1) // PAGE_SIZE)
        self._page_counts[table_name] = count
        return count

    def read_all_rows(self, table_name: str) -> List[List[Any]]:
        """Read all rows from all pages of a table."""
        all_rows = []
        num_pages = self.get_num_pages(table_name)

        for page_id in range(num_pages):
            page = self.read_page(table_name, page_id)
            if page:
                all_rows.extend(page.rows)

        return all_rows

    def write_all_rows(self, table_name: str, rows: List[List[Any]]) -> None:
        """Rewrite all rows to a table (used for bulk operations)."""
        # Remove old file
        filepath = self._get_file_path(table_name)
        if os.path.exists(filepath):
            os.remove(filepath)

        if not rows:
            self.create_table_file(table_name)
            return

        page_id = 0
        page = Page(page_id)
        pages = []

        for row in rows:
            if not page.add_row(row):
                # Page is full, start a new one
                pages.append(page)
                page_id += 1
                page = Page(page_id)
                page.add_row(row)

        pages.append(page)

        # Link pages
        for i in range(len(pages) - 1):
            pages[i].next_page_id = pages[i + 1].page_id

        # Write all pages
        with open(filepath, 'wb') as f:
            for p in pages:
                f.write(p.serialize())

        self._page_counts[table_name] = len(pages)
