"""
Hash Index Module
Implements an extensible hash index for fast equality lookups.
Uses chained hashing with dynamic bucket resizing.

Maps key -> list of row_ids for O(1) average-case equality lookups.
"""

import json
import os
from typing import Any, List, Optional, Dict


# Default number of initial buckets
DEFAULT_NUM_BUCKETS = 16
# Load factor threshold for resizing
LOAD_FACTOR_THRESHOLD = 0.75


class HashBucket:
    """A single bucket in the hash index, containing key-value pairs."""

    def __init__(self):
        self.entries: Dict[str, List[int]] = {}  # key_str -> [row_ids]

    def insert(self, key: Any, row_id: int) -> None:
        key_str = self._key_to_str(key)
        if key_str not in self.entries:
            self.entries[key_str] = []
        if row_id not in self.entries[key_str]:
            self.entries[key_str].append(row_id)

    def search(self, key: Any) -> List[int]:
        key_str = self._key_to_str(key)
        return list(self.entries.get(key_str, []))

    def delete(self, key: Any, row_id: Optional[int] = None) -> bool:
        key_str = self._key_to_str(key)
        if key_str not in self.entries:
            return False

        if row_id is not None:
            if row_id in self.entries[key_str]:
                self.entries[key_str].remove(row_id)
                if not self.entries[key_str]:
                    del self.entries[key_str]
                return True
            return False
        else:
            del self.entries[key_str]
            return True

    @property
    def size(self) -> int:
        return sum(len(v) for v in self.entries.values())

    @staticmethod
    def _key_to_str(key: Any) -> str:
        """Convert a key to a hashable string representation."""
        if isinstance(key, bool):
            return f"BOOL:{key}"
        elif isinstance(key, int):
            return f"INT:{key}"
        elif isinstance(key, float):
            return f"FLOAT:{key}"
        else:
            return f"STR:{key}"

    @staticmethod
    def _str_to_key(key_str: str) -> Any:
        """Convert string representation back to original type."""
        if key_str.startswith("BOOL:"):
            return key_str[5:] == "True"
        elif key_str.startswith("INT:"):
            return int(key_str[4:])
        elif key_str.startswith("FLOAT:"):
            return float(key_str[6:])
        elif key_str.startswith("STR:"):
            return key_str[4:]
        return key_str


class HashIndex:
    """
    Extensible hash index for fast equality lookups.
    
    Provides O(1) average case for search, insert, and delete.
    Automatically resizes when load factor exceeds threshold.
    
    Usage:
        idx = HashIndex()
        idx.insert(42, row_id=5)
        idx.insert(42, row_id=10)
        results = idx.search(42)  # [5, 10]
    """

    def __init__(self, num_buckets: int = DEFAULT_NUM_BUCKETS):
        """
        Initialize hash index.
        
        Args:
            num_buckets: Initial number of hash buckets
        """
        self.num_buckets = max(4, num_buckets)
        self.buckets: List[HashBucket] = [
            HashBucket() for _ in range(self.num_buckets)
        ]
        self._total_entries = 0

    def insert(self, key: Any, row_id: int) -> None:
        """
        Insert a key-rowid pair.
        
        Args:
            key: The search key
            row_id: The row identifier
        """
        bucket_idx = self._hash(key)
        self.buckets[bucket_idx].insert(key, row_id)
        self._total_entries += 1

        # Check load factor
        if self._total_entries / self.num_buckets > LOAD_FACTOR_THRESHOLD:
            self._resize()

    def search(self, key: Any) -> List[int]:
        """
        Search for all row_ids matching a key.
        
        Args:
            key: The search key
            
        Returns:
            List of matching row_ids
        """
        bucket_idx = self._hash(key)
        return self.buckets[bucket_idx].search(key)

    def delete(self, key: Any, row_id: Optional[int] = None) -> bool:
        """
        Delete a key (or specific row_id) from the index.
        
        Args:
            key: The key to delete
            row_id: If provided, only remove this row_id
            
        Returns:
            True if deletion was successful
        """
        bucket_idx = self._hash(key)
        result = self.buckets[bucket_idx].delete(key, row_id)
        if result:
            self._total_entries -= 1
        return result

    def get_all(self) -> List[tuple]:
        """Get all (key, row_ids) pairs in the index."""
        results = []
        for bucket in self.buckets:
            for key_str, row_ids in bucket.entries.items():
                key = HashBucket._str_to_key(key_str)
                results.append((key, list(row_ids)))
        return results

    @property
    def size(self) -> int:
        """Total number of entries in the index."""
        return self._total_entries

    def is_empty(self) -> bool:
        return self._total_entries == 0

    def _hash(self, key: Any) -> int:
        """Hash a key to a bucket index."""
        key_str = HashBucket._key_to_str(key)
        return hash(key_str) % self.num_buckets

    def _resize(self) -> None:
        """Double the number of buckets and rehash all entries."""
        old_buckets = self.buckets
        self.num_buckets *= 2
        self.buckets = [HashBucket() for _ in range(self.num_buckets)]
        self._total_entries = 0

        for bucket in old_buckets:
            for key_str, row_ids in bucket.entries.items():
                key = HashBucket._str_to_key(key_str)
                for rid in row_ids:
                    self.insert(key, rid)

    def save_to_file(self, filepath: str) -> None:
        """Save the hash index to a JSON file."""
        data = {
            'num_buckets': self.num_buckets,
            'entries': []
        }
        for bucket in self.buckets:
            for key_str, row_ids in bucket.entries.items():
                data['entries'].append({
                    'key_str': key_str,
                    'row_ids': row_ids
                })

        os.makedirs(os.path.dirname(filepath) if os.path.dirname(filepath) else '.', exist_ok=True)
        with open(filepath, 'w') as f:
            json.dump(data, f, indent=2)

    def load_from_file(self, filepath: str) -> None:
        """Load a hash index from a JSON file."""
        if not os.path.exists(filepath):
            return

        with open(filepath, 'r') as f:
            data = json.load(f)

        self.num_buckets = data.get('num_buckets', DEFAULT_NUM_BUCKETS)
        self.buckets = [HashBucket() for _ in range(self.num_buckets)]
        self._total_entries = 0

        for entry in data.get('entries', []):
            key = HashBucket._str_to_key(entry['key_str'])
            for rid in entry['row_ids']:
                self.insert(key, rid)
