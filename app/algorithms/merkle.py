"""Pure SHA-256 binary Merkle tree and inclusion proof verifier."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

EMPTY_ROOT = "0" * 64


def _hash_leaf(leaf: str) -> str:
    return hashlib.sha256(b"\x00" + leaf.encode("utf-8")).hexdigest()


def _hash_node(left: str, right: str) -> str:
    return hashlib.sha256(b"\x01" + left.encode("utf-8") + right.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class MerkleTree:
    """Immutable binary Merkle tree over string leaves.

    Odd levels duplicate the last node.
    """

    leaves: tuple[str, ...]
    levels: tuple[tuple[str, ...], ...]

    @property
    def root(self) -> str:
        """Return the 64-char hex Merkle root. Complexity: O(1)."""
        if not self.levels:
            return EMPTY_ROOT
        return self.levels[-1][0]

    def proof(self, index: int) -> list[tuple[str, Literal["left", "right"]]]:
        """Return inclusion proof ``[(sibling_hash, sibling_side), ...]`` for leaf ``index``.

        Complexity: O(log n) time and space.
        """
        if index < 0 or index >= len(self.leaves):
            raise IndexError(f"Leaf index {index} out of range [0, {len(self.leaves)})")
        steps: list[tuple[str, Literal["left", "right"]]] = []
        cur = index
        for level in self.levels[:-1]:
            padded = list(level)
            if len(padded) % 2 == 1:
                padded.append(padded[-1])
            if cur % 2 == 0:
                steps.append((padded[cur + 1], "right"))
            else:
                steps.append((padded[cur - 1], "left"))
            cur //= 2
        return steps


def build_tree(leaves: Sequence[str]) -> MerkleTree:
    """Build a binary Merkle tree from ``leaves`` (duplicating last node on odd levels).

    Complexity: O(n) time and space for n leaves.
    """
    leaf_tuple = tuple(leaves)
    if not leaf_tuple:
        return MerkleTree(leaves=(), levels=())

    current = tuple(_hash_leaf(leaf) for leaf in leaf_tuple)
    levels: list[tuple[str, ...]] = [current]
    while len(current) > 1:
        padded = list(current)
        if len(padded) % 2 == 1:
            padded.append(padded[-1])
        next_level = tuple(_hash_node(padded[i], padded[i + 1]) for i in range(0, len(padded), 2))
        levels.append(next_level)
        current = next_level
    return MerkleTree(leaves=leaf_tuple, levels=tuple(levels))


def verify_proof(leaf: str, proof: Sequence[tuple[str, str]], root: str) -> bool:
    """Verify a Merkle inclusion proof against ``root``.

    Complexity: O(log n) time, O(1) space.
    """
    acc = _hash_leaf(leaf)
    for sibling_hash, side in proof:
        if side == "right":
            acc = _hash_node(acc, sibling_hash)
        elif side == "left":
            acc = _hash_node(sibling_hash, acc)
        else:
            return False
    return acc == root
