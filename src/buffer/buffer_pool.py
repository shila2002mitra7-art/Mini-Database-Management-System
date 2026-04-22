"""
Buffer Pool Manager Module
Implements an LRU-based buffer pool that caches pages in memory
to reduce disk I/O. Pages are evicted using LRU policy when the
pool is full.
"""

import threading
from collections import OrderedDict
from typing import Optional, Dict, List, Any

from src.disk.disk_manager import DiskManager, Page


class BufferFrame:
    """
    Represents a frame in the buffer pool holding a single page.
    Tracks pin count and dirty status.
    """

    def __init__(self, page: Page, table_name: str):
        self.page = page
        self.table_name = table_name
        self.pin_count = 0
        self.dirty = False
        self.ref_bit = False  # for clock replacement (future)

    def pin(self):
        self.pin_count += 1
        self.ref_bit = True

    def unpin(self):
        if self.pin_count > 0:
            self.pin_count -= 1

    def mark_dirty(self):
        self.dirty = True


class BufferPool:
    """
    LRU-based buffer pool manager.
    Caches disk pages in memory and manages eviction.
    
    Usage:
        pool = BufferPool(disk_manager, pool_size=64)
        page = pool.fetch_page("users", 0)
        # ... use page ...
        pool.unpin_page("users", 0, dirty=True)
    """

    def __init__(self, disk_manager: DiskManager, pool_size: int = 64):
        """
        Initialize the buffer pool.
        
        Args:
            disk_manager: The underlying disk manager
            pool_size: Maximum number of pages to cache
        """
        self.disk_manager = disk_manager
        self.pool_size = pool_size
        self._lock = threading.Lock()

        # frame_key = (table_name, page_id) -> BufferFrame
        # OrderedDict for LRU: most recently used at the end
        self._frames: OrderedDict[tuple, BufferFrame] = OrderedDict()

        # Statistics
        self.hits = 0
        self.misses = 0

    def fetch_page(self, table_name: str, page_id: int) -> Optional[Page]:
        """
        Fetch a page from the buffer pool.
        If not cached, read from disk and cache it.
        
        Args:
            table_name: Name of the table
            page_id: Page identifier
            
        Returns:
            The requested Page, or None if it doesn't exist
        """
        key = (table_name, page_id)

        with self._lock:
            if key in self._frames:
                # Cache hit
                self.hits += 1
                frame = self._frames[key]
                frame.pin()
                # Move to end (most recently used)
                self._frames.move_to_end(key)
                return frame.page

            # Cache miss - read from disk
            self.misses += 1
            page = self.disk_manager.read_page(table_name, page_id)
            if page is None:
                return None

            # Evict if necessary
            self._ensure_capacity()

            # Add to buffer pool
            frame = BufferFrame(page, table_name)
            frame.pin()
            self._frames[key] = frame

            return page

    def unpin_page(self, table_name: str, page_id: int, dirty: bool = False) -> None:
        """
        Unpin a page in the buffer pool.
        
        Args:
            table_name: Name of the table
            page_id: Page identifier
            dirty: Whether the page was modified
        """
        key = (table_name, page_id)

        with self._lock:
            if key in self._frames:
                frame = self._frames[key]
                frame.unpin()
                if dirty:
                    frame.mark_dirty()

    def flush_page(self, table_name: str, page_id: int) -> None:
        """Write a specific page to disk if dirty."""
        key = (table_name, page_id)

        with self._lock:
            if key in self._frames:
                frame = self._frames[key]
                if frame.dirty:
                    self.disk_manager.write_page(table_name, frame.page)
                    frame.dirty = False

    def flush_table(self, table_name: str) -> None:
        """Flush all dirty pages for a table to disk."""
        with self._lock:
            for key, frame in list(self._frames.items()):
                if frame.table_name == table_name and frame.dirty:
                    self.disk_manager.write_page(table_name, frame.page)
                    frame.dirty = False

    def flush_all(self) -> None:
        """Flush all dirty pages to disk."""
        with self._lock:
            for key, frame in list(self._frames.items()):
                if frame.dirty:
                    self.disk_manager.write_page(frame.table_name, frame.page)
                    frame.dirty = False

    def evict_table(self, table_name: str) -> None:
        """Remove all pages for a table from the buffer pool."""
        with self._lock:
            keys_to_remove = [
                key for key in self._frames
                if key[0] == table_name
            ]
            for key in keys_to_remove:
                frame = self._frames[key]
                if frame.dirty:
                    self.disk_manager.write_page(table_name, frame.page)
                del self._frames[key]

    def new_page(self, table_name: str) -> Page:
        """
        Allocate a new page for a table and add it to the pool.
        
        Args:
            table_name: Name of the table
            
        Returns:
            The newly allocated Page
        """
        with self._lock:
            page = self.disk_manager.allocate_page(table_name)
            self._ensure_capacity()

            key = (table_name, page.page_id)
            frame = BufferFrame(page, table_name)
            frame.pin()
            frame.mark_dirty()
            self._frames[key] = frame

            return page

    def get_stats(self) -> Dict[str, Any]:
        """Get buffer pool statistics."""
        total_requests = self.hits + self.misses
        hit_rate = (self.hits / total_requests * 100) if total_requests > 0 else 0.0

        return {
            'pool_size': self.pool_size,
            'frames_used': len(self._frames),
            'hits': self.hits,
            'misses': self.misses,
            'hit_rate': f"{hit_rate:.1f}%",
            'dirty_pages': sum(1 for f in self._frames.values() if f.dirty),
            'pinned_pages': sum(1 for f in self._frames.values() if f.pin_count > 0),
        }

    def _ensure_capacity(self) -> None:
        """Evict pages if buffer pool is full (LRU policy)."""
        while len(self._frames) >= self.pool_size:
            evicted = False
            # Iterate from least recently used (front)
            for key in list(self._frames.keys()):
                frame = self._frames[key]
                if frame.pin_count == 0:
                    # Flush if dirty
                    if frame.dirty:
                        self.disk_manager.write_page(frame.table_name, frame.page)
                    del self._frames[key]
                    evicted = True
                    break

            if not evicted:
                # All pages are pinned - cannot evict
                raise RuntimeError(
                    "Buffer pool is full and all pages are pinned. "
                    "Cannot evict any page."
                )
