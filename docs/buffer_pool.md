# Buffer Pool Manager

## Overview

The Buffer Pool Manager (`src/buffer/buffer_pool.py`) implements an **LRU (Least Recently Used) page cache** that sits between the query executor and the disk manager. It caches frequently accessed pages in memory to reduce costly disk I/O operations.

## Concepts

### Why a Buffer Pool?

Disk reads are orders of magnitude slower than memory access. A buffer pool keeps frequently accessed pages in RAM, avoiding repeated disk reads for the same data.

```
Without Buffer Pool:        With Buffer Pool:
Every access = Disk I/O     First access = Disk I/O
                            Subsequent = Memory access (fast!)

Query → Disk → Return       Query → Buffer Pool ─┬─ HIT → Return (fast)
                                                  └─ MISS → Disk → Cache → Return
```

### LRU Eviction Policy

When the buffer pool is full and a new page needs to be loaded, the **least recently used** unpinned page is evicted:

```
Buffer Pool (size=4):
┌───────────────────────────────────────────┐
│ Frame 0  │ Frame 1  │ Frame 2  │ Frame 3 │
│ users:0  │ users:1  │ orders:0 │ items:0 │
│ LRU ←────────────────────────────→ MRU   │
└───────────────────────────────────────────┘
             ↑ This gets evicted first
             (if not pinned)
```

### Pin Count

A page is **pinned** when it's actively being used. Pinned pages cannot be evicted. The pin count tracks how many references exist to a page. Users must explicitly unpin pages when done.

### Dirty Flag

A page is **dirty** when it has been modified in memory but not yet written to disk. Dirty pages must be flushed to disk before eviction.

## Classes

### `BufferFrame`

Wraps a `Page` with buffer management metadata.

| Attribute | Type | Description |
|-----------|------|-------------|
| `page` | `Page` | The cached page |
| `table_name` | `str` | Table this page belongs to |
| `pin_count` | `int` | Active reference count |
| `dirty` | `bool` | Modified since last flush |
| `ref_bit` | `bool` | Reference bit (for future clock replacement) |

### `BufferPool`

Main buffer pool manager.

**Constructor:**
```python
BufferPool(disk_manager: DiskManager, pool_size: int = 64)
```

| Parameter | Default | Description |
|-----------|---------|-------------|
| `disk_manager` | required | Underlying disk manager |
| `pool_size` | 64 | Maximum number of pages to cache |

**Core Methods:**

| Method | Returns | Description |
|--------|---------|-------------|
| `fetch_page(table, page_id)` | `Optional[Page]` | Get a page (from cache or disk) |
| `unpin_page(table, page_id, dirty)` | `None` | Release a reference to a page |
| `new_page(table)` | `Page` | Allocate and cache a new page |

**Flush Methods:**

| Method | Description |
|--------|-------------|
| `flush_page(table, page_id)` | Write a specific dirty page to disk |
| `flush_table(table)` | Write all dirty pages for a table |
| `flush_all()` | Write all dirty pages to disk |
| `evict_table(table)` | Remove all pages for a table from the pool |

**Monitoring:**

| Method | Returns | Description |
|--------|---------|-------------|
| `get_stats()` | `Dict` | Pool statistics (hit rate, frames used, etc.) |

## Statistics

The buffer pool tracks performance metrics accessible via `get_stats()`:

| Metric | Description |
|--------|-------------|
| `pool_size` | Maximum number of frames |
| `frames_used` | Currently occupied frames |
| `hits` | Number of cache hits |
| `misses` | Number of cache misses (disk reads) |
| `hit_rate` | Percentage of requests served from cache |
| `dirty_pages` | Pages modified but not yet flushed |
| `pinned_pages` | Pages currently in use (cannot be evicted) |

## Thread Safety

All buffer pool operations are protected by a `threading.Lock()`. This ensures safe concurrent access from multiple threads. The lock is acquired at the beginning of each public method and released when it returns.

## Error Handling

If the buffer pool is full and all pages are pinned (no page can be evicted), a `RuntimeError` is raised:

```
RuntimeError: Buffer pool is full and all pages are pinned.
              Cannot evict any page.
```

This indicates that the application is holding too many pages simultaneously. Increase `pool_size` or ensure pages are unpinned promptly.

## Usage Example

```python
from src.disk.disk_manager import DiskManager
from src.buffer.buffer_pool import BufferPool

disk = DiskManager()
pool = BufferPool(disk, pool_size=32)

# Fetch a page (auto-loads from disk if not cached)
page = pool.fetch_page("users", 0)

# Modify the page
page.add_row([1, "Alice", 25])

# Unpin with dirty flag
pool.unpin_page("users", 0, dirty=True)

# Flush modified pages to disk
pool.flush_all()

# Check hit rate
stats = pool.get_stats()
print(f"Hit rate: {stats['hit_rate']}")
```

## Internal Implementation

The pool uses Python's `OrderedDict` to implement LRU ordering:
- **Access**: `move_to_end(key)` moves an accessed page to the end (MRU position)
- **Eviction**: Iteration from the front finds the LRU candidate
- The first unpinned page from the front is selected for eviction
- Dirty pages are flushed to disk before eviction
