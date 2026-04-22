"""
B+ Tree Index Module
Implements an in-memory B+ tree for fast range and equality lookups.
Supports INSERT, DELETE, SEARCH, and RANGE SCAN operations.

The B+ tree stores (key -> list of row_ids) mappings.
All data pointers are stored in leaf nodes, with internal nodes
containing only routing keys.
"""

from typing import Any, List, Optional, Tuple
import json
import os


# Default order (max children per internal node)
DEFAULT_ORDER = 32


class BPlusNode:
    """Base node class for B+ tree."""

    def __init__(self, is_leaf: bool = False):
        self.keys: List[Any] = []
        self.is_leaf = is_leaf
        self.parent = None


class BPlusLeafNode(BPlusNode):
    """
    Leaf node stores actual key -> row_ids mappings.
    Leaf nodes are linked for efficient range scans.
    """

    def __init__(self):
        super().__init__(is_leaf=True)
        # values[i] is a list of row_ids associated with keys[i]
        self.values: List[List[int]] = []
        self.next_leaf: Optional['BPlusLeafNode'] = None
        self.prev_leaf: Optional['BPlusLeafNode'] = None


class BPlusInternalNode(BPlusNode):
    """
    Internal node stores routing keys and child pointers.
    children[i] contains keys < keys[i]
    children[len(keys)] contains keys >= keys[len(keys)-1]
    """

    def __init__(self):
        super().__init__(is_leaf=False)
        self.children: List[BPlusNode] = []


class BPlusTree:
    """
    In-memory B+ Tree index.
    
    Provides O(log n) search and O(log n + k) range scan
    where k is the number of results.
    
    Usage:
        tree = BPlusTree(order=32)
        tree.insert(42, row_id=5)
        results = tree.search(42)        # [5]
        results = tree.range_search(10, 50)  # all row_ids with keys in [10, 50]
    """

    def __init__(self, order: int = DEFAULT_ORDER):
        """
        Initialize B+ tree.
        
        Args:
            order: Maximum number of children per internal node.
                   Must be >= 3.
        """
        if order < 3:
            order = 3
        self.order = order
        self.root: Optional[BPlusNode] = None
        self._size = 0

    def insert(self, key: Any, row_id: int) -> None:
        """
        Insert a key-rowid pair into the B+ tree.
        
        Args:
            key: The search key value
            row_id: The row identifier to associate with this key
        """
        if self.root is None:
            # Create first leaf
            leaf = BPlusLeafNode()
            leaf.keys.append(key)
            leaf.values.append([row_id])
            self.root = leaf
            self._size = 1
            return

        # Find the appropriate leaf
        leaf = self._find_leaf(key)

        # Check if key already exists in leaf
        for i, k in enumerate(leaf.keys):
            if k == key:
                if row_id not in leaf.values[i]:
                    leaf.values[i].append(row_id)
                self._size += 1
                return

        # Insert key in sorted order
        insert_pos = 0
        for i, k in enumerate(leaf.keys):
            if key < k:
                break
            insert_pos = i + 1

        leaf.keys.insert(insert_pos, key)
        leaf.values.insert(insert_pos, [row_id])
        self._size += 1

        # Check if leaf needs splitting
        max_keys = self.order - 1
        if len(leaf.keys) > max_keys:
            self._split_leaf(leaf)

    def delete(self, key: Any, row_id: Optional[int] = None) -> bool:
        """
        Delete a key (and optionally a specific row_id) from the tree.
        
        Args:
            key: The key to delete
            row_id: If provided, only remove this specific row_id.
                    If None, remove the entire key entry.
                    
        Returns:
            True if something was deleted, False otherwise
        """
        if self.root is None:
            return False

        leaf = self._find_leaf(key)

        for i, k in enumerate(leaf.keys):
            if k == key:
                if row_id is not None:
                    if row_id in leaf.values[i]:
                        leaf.values[i].remove(row_id)
                        self._size -= 1
                        if not leaf.values[i]:
                            # No more row_ids for this key, remove the key
                            leaf.keys.pop(i)
                            leaf.values.pop(i)
                        return True
                    return False
                else:
                    self._size -= len(leaf.values[i])
                    leaf.keys.pop(i)
                    leaf.values.pop(i)
                    return True

        return False

    def search(self, key: Any) -> List[int]:
        """
        Search for all row_ids associated with a key.
        
        Args:
            key: The search key
            
        Returns:
            List of row_ids matching the key
        """
        if self.root is None:
            return []

        leaf = self._find_leaf(key)

        for i, k in enumerate(leaf.keys):
            if k == key:
                return list(leaf.values[i])

        return []

    def range_search(self, low: Any, high: Any) -> List[int]:
        """
        Find all row_ids with keys in the range [low, high].
        
        Args:
            low: Lower bound (inclusive)
            high: Upper bound (inclusive)
            
        Returns:
            List of row_ids within the range
        """
        if self.root is None:
            return []

        results = []
        leaf = self._find_leaf(low)

        while leaf is not None:
            for i, k in enumerate(leaf.keys):
                if k > high:
                    return results
                if k >= low:
                    results.extend(leaf.values[i])
            leaf = leaf.next_leaf

        return results

    def search_greater(self, key: Any, inclusive: bool = False) -> List[int]:
        """Find all row_ids with keys > key (or >= if inclusive)."""
        if self.root is None:
            return []

        results = []
        leaf = self._find_leaf(key)

        while leaf is not None:
            for i, k in enumerate(leaf.keys):
                if inclusive:
                    if k >= key:
                        results.extend(leaf.values[i])
                else:
                    if k > key:
                        results.extend(leaf.values[i])
            leaf = leaf.next_leaf

        return results

    def search_less(self, key: Any, inclusive: bool = False) -> List[int]:
        """Find all row_ids with keys < key (or <= if inclusive)."""
        if self.root is None:
            return []

        results = []
        # Start from the leftmost leaf
        leaf = self._find_leftmost_leaf()

        while leaf is not None:
            for i, k in enumerate(leaf.keys):
                if inclusive:
                    if k <= key:
                        results.extend(leaf.values[i])
                    else:
                        return results
                else:
                    if k < key:
                        results.extend(leaf.values[i])
                    else:
                        return results
            leaf = leaf.next_leaf

        return results

    def get_all(self) -> List[Tuple[Any, List[int]]]:
        """Get all key-rowids pairs in sorted order."""
        if self.root is None:
            return []

        result = []
        leaf = self._find_leftmost_leaf()
        while leaf is not None:
            for i, k in enumerate(leaf.keys):
                result.append((k, list(leaf.values[i])))
            leaf = leaf.next_leaf
        return result

    @property
    def size(self) -> int:
        """Return total number of entries."""
        return self._size

    def is_empty(self) -> bool:
        return self.root is None

    # ---- Internal Methods ----

    def _find_leaf(self, key: Any) -> BPlusLeafNode:
        """Traverse from root to the appropriate leaf node."""
        node = self.root

        while not node.is_leaf:
            internal = node
            # Find child to follow
            i = 0
            while i < len(internal.keys) and key >= internal.keys[i]:
                i += 1
            node = internal.children[i]

        return node

    def _find_leftmost_leaf(self) -> Optional[BPlusLeafNode]:
        """Find the leftmost leaf in the tree."""
        if self.root is None:
            return None

        node = self.root
        while not node.is_leaf:
            node = node.children[0]
        return node

    def _split_leaf(self, leaf: BPlusLeafNode) -> None:
        """Split a leaf node that has exceeded capacity."""
        mid = len(leaf.keys) // 2

        new_leaf = BPlusLeafNode()
        new_leaf.keys = leaf.keys[mid:]
        new_leaf.values = leaf.values[mid:]

        leaf.keys = leaf.keys[:mid]
        leaf.values = leaf.values[:mid]

        # Update sibling pointers
        new_leaf.next_leaf = leaf.next_leaf
        new_leaf.prev_leaf = leaf
        if leaf.next_leaf:
            leaf.next_leaf.prev_leaf = new_leaf
        leaf.next_leaf = new_leaf

        # Push up the first key of new_leaf
        push_up_key = new_leaf.keys[0]
        self._insert_into_parent(leaf, push_up_key, new_leaf)

    def _insert_into_parent(self, left: BPlusNode, key: Any, right: BPlusNode) -> None:
        """Insert a key and right child pointer into the parent."""
        if left.parent is None:
            # Create new root
            new_root = BPlusInternalNode()
            new_root.keys = [key]
            new_root.children = [left, right]
            left.parent = new_root
            right.parent = new_root
            self.root = new_root
            return

        parent = left.parent

        # Find index of left child
        idx = parent.children.index(left)

        # Insert key and right child
        parent.keys.insert(idx, key)
        parent.children.insert(idx + 1, right)
        right.parent = parent

        # Check if parent needs splitting
        max_keys = self.order - 1
        if len(parent.keys) > max_keys:
            self._split_internal(parent)

    def _split_internal(self, node: BPlusInternalNode) -> None:
        """Split an internal node."""
        mid = len(node.keys) // 2
        push_up_key = node.keys[mid]

        new_node = BPlusInternalNode()
        new_node.keys = node.keys[mid + 1:]
        new_node.children = node.children[mid + 1:]

        # Update children's parent pointers
        for child in new_node.children:
            child.parent = new_node

        node.keys = node.keys[:mid]
        node.children = node.children[:mid + 1]

        self._insert_into_parent(node, push_up_key, new_node)

    def save_to_file(self, filepath: str) -> None:
        """Serialize the B+ tree to a JSON file for persistence."""
        data = self._serialize_tree()
        os.makedirs(os.path.dirname(filepath) if os.path.dirname(filepath) else '.', exist_ok=True)
        with open(filepath, 'w') as f:
            json.dump(data, f, indent=2, default=str)

    def load_from_file(self, filepath: str) -> None:
        """Load a B+ tree from a JSON file."""
        if not os.path.exists(filepath):
            return
        with open(filepath, 'r') as f:
            data = json.load(f)
        self._deserialize_tree(data)

    def _serialize_tree(self) -> dict:
        """Serialize the tree structure to a dictionary."""
        entries = []
        leaf = self._find_leftmost_leaf()
        while leaf is not None:
            for i, k in enumerate(leaf.keys):
                entries.append({'key': k, 'row_ids': leaf.values[i]})
            leaf = leaf.next_leaf
        return {'order': self.order, 'entries': entries}

    def _deserialize_tree(self, data: dict) -> None:
        """Rebuild tree from serialized data."""
        self.root = None
        self._size = 0
        self.order = data.get('order', self.order)
        for entry in data.get('entries', []):
            key = entry['key']
            for rid in entry['row_ids']:
                self.insert(key, rid)
