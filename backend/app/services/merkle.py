"""A Merkle tree: one short root hash that stands for a long list of items.

Each item is hashed (a leaf). Neighbouring hashes are joined and hashed again (a node),
level by level, until one hash is left at the top (the root). Change any item and the
hashes above it change all the way up to the root. So:

  * equal roots  -> nothing changed, no need to look at the items at all
  * unequal roots -> walk down only the branches whose hashes differ, which finds the
                     changed items in about (changes x log n) steps instead of n.

Leaves and nodes are hashed with different prefixes, so a node can never be passed off as a leaf.
An unpaired node is carried up unchanged (never duplicated), which avoids a known Merkle forgery.
"""
import hashlib


def leaf_hash(data: bytes) -> bytes:
    return hashlib.sha256(b"\x00" + data).digest()


def node_hash(left: bytes, right: bytes) -> bytes:
    return hashlib.sha256(b"\x01" + left + right).digest()


class MerkleTree:
    def __init__(self, leaves: list[bytes]):
        """`leaves` are already hashed (use leaf_hash)."""
        self.levels: list[list[bytes]] = [list(leaves)]
        level = self.levels[0]
        while len(level) > 1:
            level = [
                node_hash(level[i], level[i + 1]) if i + 1 < len(level) else level[i]
                for i in range(0, len(level), 2)
            ]
            self.levels.append(level)

    def __len__(self) -> int:
        return len(self.levels[0])

    @property
    def root(self) -> bytes:
        return self.levels[-1][0] if self.levels[0] else leaf_hash(b"")

    def changed(self, other: "MerkleTree") -> list[int]:
        """Indexes of leaves that differ. Both trees must have the same number of leaves."""
        if len(self) != len(other):
            raise ValueError("Trees must have the same number of leaves to compare by position.")
        found: list[int] = []

        def walk(level: int, index: int) -> None:
            if self.levels[level][index] == other.levels[level][index]:
                return  # this whole branch is identical: skip everything below it
            if level == 0:
                found.append(index)
                return
            for child in (2 * index, 2 * index + 1):
                if child < len(self.levels[level - 1]):
                    walk(level - 1, child)

        if len(self):
            walk(len(self.levels) - 1, 0)
        return sorted(found)

    def proof(self, index: int) -> list[tuple[bytes, bool]]:
        """The few hashes needed to show leaf `index` belongs to this root: (sibling, sibling_is_right)."""
        if not 0 <= index < len(self):
            raise IndexError(index)
        steps = []
        for level in self.levels[:-1]:
            sibling = index ^ 1
            if sibling < len(level):
                steps.append((level[sibling], sibling > index))
            index //= 2
        return steps

    @staticmethod
    def verify(leaf: bytes, proof: list[tuple[bytes, bool]], root: bytes) -> bool:
        current = leaf
        for sibling, sibling_is_right in proof:
            current = node_hash(current, sibling) if sibling_is_right else node_hash(sibling, current)
        return current == root
