"""From-scratch binary max-heap with an index map for O(log n) arbitrary updates/removals.

No external heap or priority-queue library is used.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class _DescStr:
    """Wrapper reversing lexicographical order so smaller IDs win max-heap ties."""

    value: str

    def __lt__(self, other: _DescStr) -> bool:
        return self.value > other.value

    def __le__(self, other: _DescStr) -> bool:
        return self.value >= other.value

    def __gt__(self, other: _DescStr) -> bool:
        return self.value < other.value

    def __ge__(self, other: _DescStr) -> bool:
        return self.value <= other.value


@dataclass(frozen=True, order=True)
class PriorityKey:
    """Deterministic max-heap comparison key.

    Higher ``score`` wins; on ties, earlier ``created_at_ts`` wins;
    on further ties, lexicographically smaller ``item_id`` wins.
    """

    score: float
    neg_created_at_ts: float
    desc_id: _DescStr

    @classmethod
    def make(cls, score: float, created_at_ts: float, item_id: str) -> PriorityKey:
        return cls(
            score=float(score), neg_created_at_ts=-float(created_at_ts), desc_id=_DescStr(item_id)
        )


class _TinyIndexMaxHeap[T]:
    """Minimal internal binary max-heap used only by non-mutating top_k."""

    def __init__(self) -> None:
        self._data: list[tuple[PriorityKey, int]] = []

    def __bool__(self) -> bool:
        return bool(self._data)

    def push(self, key: PriorityKey, heap_idx: int) -> None:
        self._data.append((key, heap_idx))
        i = len(self._data) - 1
        while i > 0:
            parent = (i - 1) // 2
            if self._data[i][0] > self._data[parent][0]:
                self._data[i], self._data[parent] = self._data[parent], self._data[i]
                i = parent
            else:
                break

    def pop(self) -> tuple[PriorityKey, int]:
        if not self._data:
            raise IndexError("pop from empty heap")
        top = self._data[0]
        last = self._data.pop()
        if self._data:
            self._data[0] = last
            i = 0
            n = len(self._data)
            while True:
                left = 2 * i + 1
                right = 2 * i + 2
                largest = i
                if left < n and self._data[left][0] > self._data[largest][0]:
                    largest = left
                if right < n and self._data[right][0] > self._data[largest][0]:
                    largest = right
                if largest != i:
                    self._data[i], self._data[largest] = self._data[largest], self._data[i]
                    i = largest
                else:
                    break
        return top


class IndexedMaxHeap:
    """Binary max-heap paired with an ``item_id -> array_index`` dictionary.

    Invariant:
      1. For every index ``i > 0``, ``_heap[(i - 1) // 2][0] >= _heap[i][0]``.
      2. For every ``i`` in ``range(len(_heap))``, ``_index[_heap[i][1]] == i``.
      3. ``len(_index) == len(_heap)``.
    """

    def __init__(self) -> None:
        """Create an empty heap. Time: O(1), Space: O(1)."""
        self._heap: list[tuple[PriorityKey, str]] = []
        self._index: dict[str, int] = {}

    def __len__(self) -> int:
        """Return number of items in the heap. Time: O(1), Space: O(1)."""
        return len(self._heap)

    def __bool__(self) -> bool:
        """Return True if the heap is non-empty. Time: O(1), Space: O(1)."""
        return bool(self._heap)

    def contains(self, item_id: str) -> bool:
        """Check membership by item ID. Time: O(1) avg, Space: O(1)."""
        return item_id in self._index

    def _swap(self, i: int, j: int) -> None:
        if i == j:
            return
        self._heap[i], self._heap[j] = self._heap[j], self._heap[i]
        self._index[self._heap[i][1]] = i
        self._index[self._heap[j][1]] = j

    def _sift_up(self, i: int) -> None:
        while i > 0:
            parent = (i - 1) // 2
            if self._heap[i][0] > self._heap[parent][0]:
                self._swap(i, parent)
                i = parent
            else:
                break

    def _sift_down(self, i: int) -> None:
        n = len(self._heap)
        while True:
            left = 2 * i + 1
            right = 2 * i + 2
            largest = i
            if left < n and self._heap[left][0] > self._heap[largest][0]:
                largest = left
            if right < n and self._heap[right][0] > self._heap[largest][0]:
                largest = right
            if largest != i:
                self._swap(i, largest)
                i = largest
            else:
                break

    def push(self, item_id: str, key: PriorityKey) -> None:
        """Insert a new item (or update if it already exists). Time: O(log n), Space: O(1)."""
        if item_id in self._index:
            self.update_key(item_id, key)
            return
        idx = len(self._heap)
        self._heap.append((key, item_id))
        self._index[item_id] = idx
        self._sift_up(idx)

    def peek(self) -> tuple[str, PriorityKey]:
        """Return ``(item_id, key)`` with highest priority without removing it. Time: O(1), Space: O(1)."""
        if not self._heap:
            raise IndexError("peek from empty IndexedMaxHeap")
        key, item_id = self._heap[0]
        return item_id, key

    def pop(self) -> tuple[str, PriorityKey]:
        """Remove and return ``(item_id, key)`` with highest priority. Time: O(log n), Space: O(1)."""
        if not self._heap:
            raise IndexError("pop from empty IndexedMaxHeap")
        top_key, top_id = self._heap[0]
        last_idx = len(self._heap) - 1
        self._swap(0, last_idx)
        self._heap.pop()
        del self._index[top_id]
        if self._heap:
            self._sift_down(0)
        return top_id, top_key

    def update_key(self, item_id: str, new_key: PriorityKey) -> None:
        """Update an existing item's priority key in place. Time: O(log n), Space: O(1)."""
        if item_id not in self._index:
            raise KeyError(f"Item '{item_id}' not found in IndexedMaxHeap")
        idx = self._index[item_id]
        old_key = self._heap[idx][0]
        self._heap[idx] = (new_key, item_id)
        if new_key > old_key:
            self._sift_up(idx)
        elif new_key < old_key:
            self._sift_down(idx)

    def remove(self, item_id: str) -> PriorityKey:
        """Remove an arbitrary item by ID and return its key. Time: O(log n), Space: O(1)."""
        if item_id not in self._index:
            raise KeyError(f"Item '{item_id}' not found in IndexedMaxHeap")
        idx = self._index[item_id]
        removed_key = self._heap[idx][0]
        last_idx = len(self._heap) - 1
        if idx == last_idx:
            self._heap.pop()
            del self._index[item_id]
            return removed_key
        self._swap(idx, last_idx)
        self._heap.pop()
        del self._index[item_id]
        parent = (idx - 1) // 2
        if idx > 0 and self._heap[idx][0] > self._heap[parent][0]:
            self._sift_up(idx)
        else:
            self._sift_down(idx)
        return removed_key

    def heapify_from(self, items: list[tuple[str, PriorityKey]]) -> None:
        """Build the heap from ``items`` using Floyd's bottom-up heapify. Time: O(n), Space: O(n)."""
        self._heap = []
        self._index = {}
        seen: dict[str, int] = {}
        for item_id, key in items:
            if item_id in seen:
                self._heap[seen[item_id]] = (key, item_id)
            else:
                seen[item_id] = len(self._heap)
                self._heap.append((key, item_id))
        self._index = seen
        n = len(self._heap)
        for i in range((n // 2) - 1, -1, -1):
            self._sift_down(i)

    def top_k(self, k: int) -> list[tuple[str, PriorityKey]]:
        """Return the top ``k`` items in descending priority order WITHOUT mutating the heap.

        Time: O(k log k) <= O(k log n), Space: O(k).
        """
        if k <= 0 or not self._heap:
            return []
        limit = min(k, len(self._heap))
        n = len(self._heap)
        frontier: _TinyIndexMaxHeap[int] = _TinyIndexMaxHeap()
        frontier.push(self._heap[0][0], 0)
        result: list[tuple[str, PriorityKey]] = []

        while frontier and len(result) < limit:
            key, idx = frontier.pop()
            result.append((self._heap[idx][1], key))
            left = 2 * idx + 1
            right = 2 * idx + 2
            if left < n:
                frontier.push(self._heap[left][0], left)
            if right < n:
                frontier.push(self._heap[right][0], right)
        return result
