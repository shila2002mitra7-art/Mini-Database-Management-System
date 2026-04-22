# Indexes: B+ Tree & Hash Index

## Overview

The index module (`src/index/`) provides two index structures for accelerating data access:

| Index Type | Best For | Time Complexity | File |
|------------|----------|-----------------|------|
| **B+ Tree** | Range queries, ordered scans | O(log n) search, O(log n + k) range | `bplus_tree.py` |
| **Hash Index** | Equality lookups | O(1) average case | `hash_index.py` |

## SQL Syntax

```sql
-- Create a B+ Tree index
CREATE INDEX idx_salary ON employees (salary) USING BTREE;

-- Create a Hash index
CREATE INDEX idx_dept ON employees (department) USING HASH;

-- Drop an index
DROP INDEX idx_salary ON employees;
```

---

## B+ Tree Index

### Concept

A B+ tree is a balanced, multi-way search tree where:
- **All data pointers are in leaf nodes** (unlike B-trees)
- **Leaf nodes are linked** via sibling pointers for efficient range scans
- **Internal nodes** contain only routing keys to guide searches
- The tree remains balanced — every leaf is at the same depth

```
                     [30 | 60]                    ← Internal Node
                    /    |     \
            [10|20]   [30|40|50]   [60|70|80]     ← Internal Nodes
           / |  \     / | | \     / | | \
         L1  L2  L3  L4 L5 L6  L7 L8 L9 L10     ← Leaf Nodes
                                                    (linked list →)
```

### Structure

**`BPlusNode`** — Base class
- `keys: List[Any]` — Sorted list of keys
- `is_leaf: bool` — Whether this is a leaf node
- `parent` — Parent node reference

**`BPlusLeafNode(BPlusNode)`** — Leaf node
- `values: List[List[int]]` — `values[i]` = row_ids for `keys[i]`
- `next_leaf` — Pointer to right sibling leaf
- `prev_leaf` — Pointer to left sibling leaf

**`BPlusInternalNode(BPlusNode)`** — Internal node
- `children: List[BPlusNode]` — Child pointers
- `children[i]` routes keys < `keys[i]`

### Operations

| Operation | Method | Complexity | Description |
|-----------|--------|------------|-------------|
| Insert | `insert(key, row_id)` | O(log n) | Insert key → row_id mapping |
| Delete | `delete(key, row_id?)` | O(log n) | Remove specific row_id or entire key |
| Search | `search(key)` | O(log n) | Find all row_ids for a key |
| Range | `range_search(low, high)` | O(log n + k) | Find row_ids where low ≤ key ≤ high |
| Greater | `search_greater(key, inclusive)` | O(log n + k) | Find row_ids where key > value |
| Less | `search_less(key, inclusive)` | O(log n + k) | Find row_ids where key < value |
| Get All | `get_all()` | O(n) | Return all entries sorted by key |

### Configuration

| Parameter | Default | Description |
|-----------|---------|-------------|
| `order` | 32 | Max children per internal node (minimum 3) |

The **order** determines the branching factor. Higher order = shallower tree but larger nodes. With order 32, each internal node can have up to 31 keys and 32 children.

### Leaf-Level Linked List

Leaf nodes form a doubly-linked list, enabling efficient sequential scans:

```
[Leaf 1] ←→ [Leaf 2] ←→ [Leaf 3] ←→ [Leaf 4] → None
   ↑
Start here for range_search(low, high)
Scan right until key > high
```

### Node Splitting

When a leaf exceeds capacity (`order - 1` keys):
1. Split at the midpoint
2. New leaf gets the upper half
3. First key of the new leaf is **pushed up** to the parent
4. If the parent overflows, it splits recursively (promoting the middle key)

### Persistence

```python
tree.save_to_file("data/indexes/employees_salary.idx")
tree.load_from_file("data/indexes/employees_salary.idx")
```

The tree serializes to JSON as a list of `{key, row_ids}` entries. On load, entries are re-inserted to rebuild the tree structure.

### Usage

```python
from src.index.bplus_tree import BPlusTree

tree = BPlusTree(order=32)

# Build index
tree.insert(25, row_id=0)
tree.insert(30, row_id=1)
tree.insert(25, row_id=2)    # Duplicate key, different row

# Exact lookup
tree.search(25)              # [0, 2]

# Range scan
tree.range_search(20, 30)    # [0, 2, 1]

# Greater than
tree.search_greater(25)      # [1]  (keys > 25)
tree.search_greater(25, inclusive=True)  # [0, 2, 1]  (keys >= 25)
```

---

## Hash Index

### Concept

A hash index provides **O(1) average-case** equality lookups using a hash function to map keys to buckets. It uses **chained hashing** with dynamic resizing.

```
Hash Function: h(key) = hash(key) % num_buckets

Bucket 0: [("INT:25", [0, 2])]
Bucket 1: []
Bucket 2: [("STR:Alice", [0]), ("STR:Bob", [1])]
Bucket 3: [("INT:30", [1])]
...
```

### Structure

**`HashBucket`** — Single bucket with key-value entries
- `entries: Dict[str, List[int]]` — Maps key_string → list of row_ids

**`HashIndex`** — Main hash index
- `num_buckets` — Number of hash buckets
- `buckets` — List of `HashBucket` objects
- Auto-resizes when load factor exceeds 0.75

### Operations

| Operation | Method | Avg. Complexity | Description |
|-----------|--------|-----------------|-------------|
| Insert | `insert(key, row_id)` | O(1) | Add key → row_id |
| Search | `search(key)` | O(1) | Find all row_ids for key |
| Delete | `delete(key, row_id?)` | O(1) | Remove entry |
| Get All | `get_all()` | O(n) | Return all entries |

### Configuration

| Parameter | Default | Description |
|-----------|---------|-------------|
| `num_buckets` | 16 | Initial number of hash buckets |
| `LOAD_FACTOR_THRESHOLD` | 0.75 | Resize threshold |

### Auto-Resizing

When `total_entries / num_buckets > 0.75`, the index doubles its bucket count and rehashes all entries. This keeps the average chain length short.

### Type-Safe Key Serialization

Keys are converted to typed string representations for consistent hashing:

| Python Type | Serialized Form | Example |
|-------------|-----------------|---------|
| `bool` | `"BOOL:True"` | `True` → `"BOOL:True"` |
| `int` | `"INT:42"` | `42` → `"INT:42"` |
| `float` | `"FLOAT:3.14"` | `3.14` → `"FLOAT:3.14"` |
| `str` | `"STR:Alice"` | `"Alice"` → `"STR:Alice"` |

This prevents hash collisions between, e.g., the integer `1` and the string `"1"`.

### Usage

```python
from src.index.hash_index import HashIndex

idx = HashIndex(num_buckets=16)

idx.insert("Engineering", row_id=0)
idx.insert("Engineering", row_id=2)
idx.insert("Marketing", row_id=1)

idx.search("Engineering")   # [0, 2]
idx.search("Marketing")     # [1]
idx.search("HR")            # []

idx.delete("Engineering", row_id=0)
idx.search("Engineering")   # [2]
```

---

## When to Use Which Index?

| Use Case | Recommended Index |
|----------|-------------------|
| `WHERE col = value` | **Hash** (O(1)) |
| `WHERE col > value` | **B+ Tree** (range scan) |
| `WHERE col BETWEEN a AND b` | **B+ Tree** (range scan) |
| `ORDER BY col` | **B+ Tree** (sorted leaf scan) |
| `WHERE col IN (a, b, c)` | **Hash** (multiple O(1) lookups) |
| `WHERE col LIKE 'prefix%'` | **B+ Tree** (prefix range) |
| High cardinality columns (IDs) | **Hash** |
| Low cardinality (status, type) | **B+ Tree** |
