# Disk Manager

## Overview

The Disk Manager (`src/disk/disk_manager.py`) provides **page-based binary storage** for the DBMS. It manages reading and writing fixed-size pages to and from disk files. Each table has its own binary file (`.db`), and data is organized into contiguous pages.

## Concepts

### Pages

A **page** is the fundamental unit of disk I/O. Each page is a fixed-size block of **4096 bytes (4KB)**, matching typical OS and hardware block sizes for optimal I/O performance.

```
Page Layout (4096 bytes total):
┌──────────────────────────────────────────────┐
│ Header (12 bytes)                            │
│ ┌──────────┬───────────┬──────────────────┐  │
│ │ page_id  │ num_rows  │ next_page_id     │  │
│ │ (4 bytes)│ (4 bytes) │ (4 bytes)        │  │
│ └──────────┴───────────┴──────────────────┘  │
├──────────────────────────────────────────────┤
│ Row Data (up to 4084 bytes)                  │
│ ┌──────────┬─────────────────────────────┐   │
│ │ row_len  │ JSON-serialized row data    │   │
│ │ (4 bytes)│ (variable length)           │   │
│ ├──────────┼─────────────────────────────┤   │
│ │ row_len  │ JSON-serialized row data    │   │
│ │ (4 bytes)│ (variable length)           │   │
│ ├──────────┼─────────────────────────────┤   │
│ │  ...     │  ...                        │   │
│ └──────────┴─────────────────────────────┘   │
│ [Unused space padded with zeros]             │
└──────────────────────────────────────────────┘
```

### Table Files

Each table is stored as a single binary file containing pages laid out contiguously:

```
employees.db:
┌─────────┬─────────┬─────────┬─────────┐
│ Page 0  │ Page 1  │ Page 2  │ Page 3  │
│ (4KB)   │ (4KB)   │ (4KB)   │ (4KB)   │
└─────────┴─────────┴─────────┴─────────┘
Offset:  0     4096     8192    12288
```

### Page Linking

Pages are linked via the `next_page_id` field in the header. A value of `-1` (stored as `0xFFFFFFFF`) indicates no next page. This allows sequential scanning.

## Constants

| Constant | Value | Description |
|----------|-------|-------------|
| `PAGE_SIZE` | 4096 | Size of each page in bytes |
| `HEADER_SIZE` | 12 | Page header size (page_id + num_rows + next_page_id) |
| `MAX_ROW_SIZE` | 4080 | Maximum row size (PAGE_SIZE - HEADER_SIZE - 4) |

## Classes

### `Page`

Represents a single in-memory page.

**Attributes:**
| Attribute | Type | Description |
|-----------|------|-------------|
| `page_id` | `int` | Unique page identifier |
| `rows` | `List[List[Any]]` | List of rows stored in this page |
| `dirty` | `bool` | Whether the page has been modified |
| `pin_count` | `int` | Number of active references |
| `next_page_id` | `int` | ID of the next linked page (-1 if none) |

**Methods:**

| Method | Returns | Description |
|--------|---------|-------------|
| `add_row(row)` | `bool` | Add a row if it fits. Returns False if page is full |
| `remove_row(index)` | `Optional[List]` | Remove row at index |
| `update_row(index, new_row)` | `bool` | Replace row at index |
| `serialize()` | `bytes` | Convert page to 4096-byte binary buffer |
| `Page.deserialize(data)` | `Page` | Static: reconstruct Page from binary data |
| `is_full()` | `bool` | Check if page is nearly full |

### `DiskManager`

Manages reading/writing pages to disk files.

**Constructor:**
```python
DiskManager(data_dir: str = "data/pages")
```

**Methods:**

| Method | Description |
|--------|-------------|
| `create_table_file(table_name)` | Create a new .db file with one empty page |
| `drop_table_file(table_name)` | Delete the .db file |
| `read_page(table_name, page_id)` | Read a page from disk by ID |
| `write_page(table_name, page)` | Write a page to disk |
| `allocate_page(table_name)` | Allocate and return a new empty page |
| `get_num_pages(table_name)` | Count total pages for a table |
| `read_all_rows(table_name)` | Read all rows across all pages |
| `write_all_rows(table_name, rows)` | Bulk rewrite all rows (redistributes across pages) |

## Serialization Format

Rows are serialized using JSON encoding within each page. The binary format is:

```
[4 bytes: row_length (big-endian uint32)]
[row_length bytes: JSON-encoded row data as UTF-8]
```

The page header uses network byte order (big-endian) via Python's `struct` module with format `!III` (three unsigned 32-bit integers).

## Usage Example

```python
from src.disk.disk_manager import DiskManager, Page

dm = DiskManager("data/pages")

# Create a table file
dm.create_table_file("users")

# Read the first page
page = dm.read_page("users", 0)

# Add rows to the page
page.add_row([1, "Alice", 25])
page.add_row([2, "Bob", 30])

# Write it back
dm.write_page("users", page)

# Allocate a second page
new_page = dm.allocate_page("users")

# Read all rows
all_rows = dm.read_all_rows("users")
```
