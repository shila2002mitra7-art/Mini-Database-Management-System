# Concurrency Control

## Overview

The Concurrency Control module (`src/concurrency/lock_manager.py`) implements a **lock-based concurrency control** system that ensures data consistency when multiple operations or threads access the database simultaneously.

## Concepts

### Lock Modes

| Mode | Symbol | Allows Concurrent | Use Case |
|------|--------|-------------------|----------|
| **Shared** | S | Yes (with other S locks) | Reading data |
| **Exclusive** | X | No (blocks all others) | Writing data |

**Compatibility Matrix:**

|  | S (held) | X (held) |
|--|----------|----------|
| **S (requested)** | ✅ Compatible | ❌ Conflict |
| **X (requested)** | ❌ Conflict | ❌ Conflict |

### FIFO Lock Granting

Locks are granted in **FIFO order** to prevent starvation. Even if a new shared lock could technically be granted while an exclusive lock is waiting, it will be queued behind the exclusive lock request.

```
Timeline:
  T1 acquires S lock ✅
  T2 requests X lock → WAIT (T1 holds S)
  T3 requests S lock → WAIT (queued behind T2, even though S+S is compatible)
  T1 releases S lock
  T2 granted X lock ✅ (was first in queue)
  T2 releases X lock
  T3 granted S lock ✅
```

### Transactions

Every database operation is wrapped in a transaction. The transaction lifecycle is:

```
txn_id = lock_manager.begin_transaction()
│
├── lock_manager.table_lock(txn_id, "users", LockMode.SHARED)
│
├── ... perform operations ...
│
└── lock_manager.release_all_locks(txn_id)
```

The query executor automatically handles this for every SQL command.

## Deadlock Detection

### Wait-For Graph

The lock manager builds a **wait-for graph** where:
- Nodes = transactions
- Edge A → B means "transaction A is waiting for a resource held by transaction B"

A **cycle** in this graph indicates a deadlock.

```
Example Deadlock:
  T1 holds S(users), wants X(orders)
  T2 holds X(orders), wants S(users)

  Wait-for graph:
  T1 → T2 → T1  ← cycle detected!
```

### Detection Algorithm

Deadlock detection uses **DFS (Depth-First Search)** with a recursion stack:
1. For each unvisited node, perform DFS
2. Maintain a recursion stack of the current path
3. If a neighbor is already in the recursion stack → **cycle found**
4. Return the cycle path for error reporting

### Resolution

When a deadlock is detected, the **requesting transaction** (the one that would create the cycle) is selected as the victim and receives a `DeadlockError`:

```python
DeadlockError: Deadlock detected! Cycle: 1 -> 2 -> 1. Transaction 2 aborted.
```

The application should catch this error and retry the transaction.

## Classes

### `LockMode` (Enum)

| Value | Symbol | Description |
|-------|--------|-------------|
| `SHARED` | "S" | Read lock |
| `EXCLUSIVE` | "X" | Write lock |

### `LockRequest`

Represents a single lock request from a transaction.

| Attribute | Type | Description |
|-----------|------|-------------|
| `txn_id` | `int` | Transaction ID |
| `lock_mode` | `LockMode` | S or X |
| `granted` | `bool` | Whether the lock has been granted |
| `event` | `Event` | Threading event for blocking wait |

### `LockTable`

Manages lock requests for a single resource.

| Method | Description |
|--------|-------------|
| `can_grant(mode)` | Check if a new request can be immediately granted |
| `add_request(request)` | Add a request (grants immediately if possible) |
| `release(txn_id)` | Release all locks held by a transaction |

### `DeadlockDetector`

Wait-for graph analyzer.

| Method | Description |
|--------|-------------|
| `add_edge(waiter, holder)` | Add wait-for dependency |
| `remove_node(txn_id)` | Remove transaction from graph |
| `has_cycle()` | Returns cycle path or None |

### `LockManager`

Central lock management coordinator.

**Constructor:**
```python
LockManager(deadlock_detection: bool = True, lock_timeout: float = 5.0)
```

| Parameter | Default | Description |
|-----------|---------|-------------|
| `deadlock_detection` | `True` | Enable wait-for graph analysis |
| `lock_timeout` | `5.0` | Max seconds to wait for a lock |

**Methods:**

| Method | Description |
|--------|-------------|
| `begin_transaction()` | Start a new transaction, returns txn_id |
| `acquire_lock(txn_id, resource, mode)` | Acquire a lock (blocks if necessary) |
| `release_lock(txn_id, resource)` | Release a specific lock |
| `release_all_locks(txn_id)` | Release all locks for a transaction |
| `table_lock(txn_id, table, mode)` | Convenience: lock `table:{name}` |
| `row_lock(txn_id, table, row_id, mode)` | Convenience: lock `row:{table}:{row_id}` |
| `get_lock_info()` | Get current lock state for monitoring |

## Resource Naming Convention

Lockable resources use a hierarchical naming scheme:

| Level | Format | Example |
|-------|--------|---------|
| Table | `table:{name}` | `table:employees` |
| Row | `row:{table}:{row_id}` | `row:employees:5` |

## Error Types

| Exception | When |
|-----------|------|
| `DeadlockError` | Acquiring a lock would create a deadlock |
| `LockTimeoutError` | Lock could not be acquired within timeout period |

## How the Executor Uses Locks

Every SQL command follows this pattern:

```python
# SELECT — needs SHARED lock (allows concurrent reads)
txn_id = self.lock_manager.begin_transaction()
try:
    self.lock_manager.table_lock(txn_id, table_name, LockMode.SHARED)
    # ... read data ...
    return result
finally:
    self.lock_manager.release_all_locks(txn_id)

# INSERT/UPDATE/DELETE — needs EXCLUSIVE lock (blocks everything)
txn_id = self.lock_manager.begin_transaction()
try:
    self.lock_manager.table_lock(txn_id, table_name, LockMode.EXCLUSIVE)
    # ... modify data ...
    return result
finally:
    self.lock_manager.release_all_locks(txn_id)
```

## Monitoring

Use `SHOW LOCKS;` in the CLI to see active lock state:

```
Lock Manager Info:
----------------------------------------
  Active resources: 1
  Active transactions: 2
  [table:employees]
    Granted: [LockRequest(txn=1, mode=S, GRANTED)]
    Waiting: [LockRequest(txn=2, mode=X, WAITING)]
```

## Thread Safety

The `LockManager` uses a `threading.Lock()` to protect all internal state. Lock requests use `threading.Event` for efficient blocking waits.
