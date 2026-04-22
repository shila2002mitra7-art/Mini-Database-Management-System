"""
Lock Manager Module
Implements a lock manager for concurrency control.

Supports:
- Shared (S) locks for reading
- Exclusive (X) locks for writing
- Table-level and row-level locking
- Deadlock detection via wait-for graph
- Transaction-based lock management

Bugs fixed vs original:
  1. LockTable.release() — stale granted_mode after last shared holder releases
     when waiters remain (now recomputed from actual granted state).
  2. Lock upgrade (S→X) — old shared entry was never removed before adding the
     new exclusive request, corrupting shared_count and the request queue.
  3. release_lock() — called remove_node() after releasing ONE lock, prematurely
     wiping the transaction from the wait-for graph while it might still hold others.
  4. _process_waiting() — an S-waiter sitting behind an X-waiter could be granted
     out of FIFO order. Fixed with explicit first-waiting-entry gate.
  5. has_cycle() DFS — shared mutable `path` list caused incorrect cycle slicing
     when the same node appeared in multiple DFS branches. Fixed with per-frame path.
"""

import threading
from enum import Enum
from typing import Dict, Set, Optional, List
from collections import defaultdict


class LockMode(Enum):
    """Lock modes."""
    SHARED = "S"       # Multiple readers allowed
    EXCLUSIVE = "X"    # Single writer, no readers


class LockRequest:
    """Represents a lock request from a transaction."""

    def __init__(self, txn_id: int, lock_mode: LockMode):
        self.txn_id = txn_id
        self.lock_mode = lock_mode
        self.granted = False
        self.event = threading.Event()

    def __repr__(self):
        status = "GRANTED" if self.granted else "WAITING"
        return f"LockRequest(txn={self.txn_id}, mode={self.lock_mode.value}, {status})"


class LockTable:
    """
    Lock table for a single lockable resource.
    Manages the queue of lock requests for that resource.
    """

    def __init__(self):
        self.requests: List[LockRequest] = []
        self.granted_mode: Optional[LockMode] = None
        self.shared_count = 0

    def can_grant(self, mode: LockMode) -> bool:
        """Check if a new lock request can be immediately granted."""
        if not self.requests:
            return True

        has_waiting = any(not r.granted for r in self.requests)

        if mode == LockMode.SHARED:
            if self.granted_mode == LockMode.EXCLUSIVE:
                return False
            if has_waiting:
                return False  # respect FIFO
            return True
        else:
            # Exclusive: only if nothing is currently held
            return len(self.requests) == 0

    def add_request(self, request: LockRequest) -> bool:
        """Add a lock request. Returns True if immediately granted."""
        if self.can_grant(request.lock_mode):
            request.granted = True
            request.event.set()
            self.requests.append(request)

            if request.lock_mode == LockMode.EXCLUSIVE:
                self.granted_mode = LockMode.EXCLUSIVE
            else:
                self.shared_count += 1
                self.granted_mode = LockMode.SHARED

            return True
        else:
            self.requests.append(request)
            return False

    def release(self, txn_id: int) -> None:
        """Release all locks held by a transaction on this resource."""
        released_requests = [r for r in self.requests if r.txn_id == txn_id and r.granted]
        self.requests = [r for r in self.requests if r.txn_id != txn_id]

        for r in released_requests:
            if r.lock_mode == LockMode.SHARED:
                self.shared_count -= 1
            elif r.lock_mode == LockMode.EXCLUSIVE:
                self.granted_mode = None

        # FIX 1: Recompute granted_mode from actual state rather than relying
        # on incremental updates that go stale when the last shared holder
        # releases while waiters are still in the queue.
        if not self.requests:
            self.granted_mode = None
            self.shared_count = 0
        else:
            granted = [r for r in self.requests if r.granted]
            if not granted:
                self.granted_mode = None
                self.shared_count = max(self.shared_count, 0)
            elif any(r.lock_mode == LockMode.EXCLUSIVE for r in granted):
                self.granted_mode = LockMode.EXCLUSIVE
            else:
                self.granted_mode = LockMode.SHARED
                self.shared_count = sum(
                    1 for r in granted if r.lock_mode == LockMode.SHARED
                )

        self._process_waiting()

    def _process_waiting(self) -> None:
        """
        Process waiting requests in FIFO order.

        FIX 4: Skip already-granted entries, then attempt to grant the first
        WAITING entry. If it cannot be granted yet, stop — nothing behind it
        can jump ahead (FIFO guarantee).
        """
        for request in self.requests:
            if request.granted:
                continue  # already holding, skip

            if self.can_grant_for_waiting(request.lock_mode):
                request.granted = True
                request.event.set()
                if request.lock_mode == LockMode.EXCLUSIVE:
                    self.granted_mode = LockMode.EXCLUSIVE
                    break  # only one exclusive at a time
                else:
                    self.shared_count += 1
                    self.granted_mode = LockMode.SHARED
            else:
                break  # FIFO: first blocked request blocks everything behind it

    def can_grant_for_waiting(self, mode: LockMode) -> bool:
        """Check if a waiting request can now be granted."""
        granted_exclusive = any(
            r.granted and r.lock_mode == LockMode.EXCLUSIVE
            for r in self.requests
        )
        granted_any = any(r.granted for r in self.requests)

        if mode == LockMode.SHARED:
            return not granted_exclusive
        else:
            return not granted_any


class DeadlockDetector:
    """
    Detects deadlocks using a wait-for graph.
    If transaction A is waiting for a resource held by transaction B,
    there is an edge A -> B in the wait-for graph.
    """

    def __init__(self):
        self._graph: Dict[int, Set[int]] = defaultdict(set)

    def add_edge(self, waiter: int, holder: int) -> None:
        """Add a wait-for edge."""
        if waiter != holder:
            self._graph[waiter].add(holder)

    def remove_node(self, txn_id: int) -> None:
        """Remove a transaction from the graph."""
        self._graph.pop(txn_id, None)
        for edges in self._graph.values():
            edges.discard(txn_id)

    def has_cycle(self) -> Optional[List[int]]:
        """
        Detect cycles in the wait-for graph using DFS.
        Returns a list of transaction IDs forming a cycle, or None.

        FIX 5: The original shared mutable `path` list caused stale entries to
        remain across DFS branches when early returns skipped path.pop().
        Fix: pass path as a parameter so each frame owns an immutable snapshot.
        """
        visited: Set[int] = set()
        rec_stack: Set[int] = set()

        def dfs(node: int, path: List[int]) -> Optional[List[int]]:
            visited.add(node)
            rec_stack.add(node)
            path = path + [node]  # new list per frame — no shared mutation

            for neighbor in self._graph.get(node, set()):
                if neighbor not in visited:
                    result = dfs(neighbor, path)
                    if result:
                        return result
                elif neighbor in rec_stack:
                    cycle_start = path.index(neighbor)
                    return path[cycle_start:]

            rec_stack.discard(node)
            return None

        for node in list(self._graph.keys()):
            if node not in visited:
                result = dfs(node, [])
                if result:
                    return result

        return None


class DeadlockError(Exception):
    """Raised when a deadlock is detected."""
    pass


class LockTimeoutError(Exception):
    """Raised when a lock request times out."""
    pass


class LockManager:
    """
    Central lock manager for the DBMS.

    Manages shared and exclusive locks on resources (tables, rows).
    Supports deadlock detection and lock timeout.

    Usage:
        lm = LockManager()
        lm.acquire_lock(txn_id=1, resource="users", mode=LockMode.SHARED)
        # ... do work ...
        lm.release_all_locks(txn_id=1)
    """

    def __init__(self, deadlock_detection: bool = True, lock_timeout: float = 5.0):
        """
        Initialize the lock manager.

        Args:
            deadlock_detection: Whether to detect deadlocks
            lock_timeout: Max seconds to wait for a lock
        """
        self._lock = threading.Lock()
        self._lock_tables: Dict[str, LockTable] = {}
        self._txn_locks: Dict[int, Set[str]] = defaultdict(set)
        self._deadlock_detector = DeadlockDetector() if deadlock_detection else None
        self._lock_timeout = lock_timeout
        self._next_txn_id = 1

    def begin_transaction(self) -> int:
        """Begin a new transaction. Returns a unique transaction ID."""
        with self._lock:
            txn_id = self._next_txn_id
            self._next_txn_id += 1
            return txn_id

    def acquire_lock(self, txn_id: int, resource: str,
                     mode: LockMode = LockMode.SHARED) -> bool:
        """
        Acquire a lock on a resource.

        Args:
            txn_id:   Transaction ID
            resource: Resource identifier (e.g. "table:users" or "row:users:5")
            mode:     Lock mode (SHARED or EXCLUSIVE)

        Returns:
            True if lock was acquired

        Raises:
            DeadlockError:    If acquiring would cause a deadlock
            LockTimeoutError: If lock could not be acquired within timeout
        """
        request = LockRequest(txn_id, mode)

        with self._lock:
            if resource not in self._lock_tables:
                self._lock_tables[resource] = LockTable()

            lock_table = self._lock_tables[resource]

            # Check for lock upgrade (S -> X)
            existing = [r for r in lock_table.requests
                        if r.txn_id == txn_id and r.granted]
            if existing:
                if existing[0].lock_mode == mode:
                    return True  # already hold this lock

                if existing[0].lock_mode == LockMode.SHARED and mode == LockMode.EXCLUSIVE:
                    # FIX 2: Remove the old shared entry before adding the new
                    # exclusive request so shared_count stays accurate and the
                    # queue never holds a stale granted-shared entry.
                    old_request = existing[0]
                    lock_table.requests.remove(old_request)
                    lock_table.shared_count -= 1
                    if lock_table.shared_count == 0:
                        lock_table.granted_mode = None
                    # Fall through to add_request with the X request below.

            granted = lock_table.add_request(request)

            if granted:
                self._txn_locks[txn_id].add(resource)
                return True

            # Need to wait — check for deadlock first
            if self._deadlock_detector:
                holders = [r.txn_id for r in lock_table.requests
                           if r.granted and r.txn_id != txn_id]
                for h in holders:
                    self._deadlock_detector.add_edge(txn_id, h)

                cycle = self._deadlock_detector.has_cycle()
                if cycle:
                    lock_table.requests.remove(request)
                    self._deadlock_detector.remove_node(txn_id)
                    raise DeadlockError(
                        f"Deadlock detected! Cycle: {' -> '.join(map(str, cycle))}. "
                        f"Transaction {txn_id} aborted."
                    )

        # Wait for the lock to be granted
        if request.event.wait(timeout=self._lock_timeout):
            with self._lock:
                self._txn_locks[txn_id].add(resource)
                if self._deadlock_detector:
                    self._deadlock_detector.remove_node(txn_id)
            return True
        else:
            with self._lock:
                if resource in self._lock_tables:
                    self._lock_tables[resource].requests = [
                        r for r in self._lock_tables[resource].requests
                        if r is not request
                    ]
                if self._deadlock_detector:
                    self._deadlock_detector.remove_node(txn_id)
            raise LockTimeoutError(
                f"Lock timeout for transaction {txn_id} on resource '{resource}'"
            )

    def release_lock(self, txn_id: int, resource: str) -> None:
        """Release a specific lock held by a transaction."""
        with self._lock:
            if resource in self._lock_tables:
                self._lock_tables[resource].release(txn_id)
                self._txn_locks[txn_id].discard(resource)

                if not self._lock_tables[resource].requests:
                    del self._lock_tables[resource]

            # FIX 3: Do NOT call remove_node() here. Releasing one lock does not
            # mean the transaction is finished — it may still hold other locks and
            # must remain in the wait-for graph. remove_node() belongs only in
            # release_all_locks() (i.e. at commit / rollback time).

    def release_all_locks(self, txn_id: int) -> None:
        """Release all locks held by a transaction."""
        with self._lock:
            resources = list(self._txn_locks.get(txn_id, set()))
            for resource in resources:
                if resource in self._lock_tables:
                    self._lock_tables[resource].release(txn_id)
                    if not self._lock_tables[resource].requests:
                        del self._lock_tables[resource]

            self._txn_locks.pop(txn_id, None)

            if self._deadlock_detector:
                self._deadlock_detector.remove_node(txn_id)

    def get_lock_info(self) -> Dict:
        """Get current lock state for monitoring."""
        with self._lock:
            info = {
                'active_resources': len(self._lock_tables),
                'active_transactions': len(self._txn_locks),
                'resources': {}
            }
            for resource, lt in self._lock_tables.items():
                info['resources'][resource] = {
                    'granted': [str(r) for r in lt.requests if r.granted],
                    'waiting': [str(r) for r in lt.requests if not r.granted],
                }
            return info

    def table_lock(self, txn_id: int, table_name: str,
                   mode: LockMode = LockMode.SHARED) -> bool:
        """Convenience method to lock an entire table."""
        return self.acquire_lock(txn_id, f"table:{table_name}", mode)

    def row_lock(self, txn_id: int, table_name: str, row_id: int,
                 mode: LockMode = LockMode.SHARED) -> bool:
        """Convenience method to lock a specific row."""
        return self.acquire_lock(txn_id, f"row:{table_name}:{row_id}", mode)