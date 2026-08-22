"""Scan a directory tree and group duplicate files by size then sha256."""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator

CHUNK_SIZE = 1 << 20


@dataclass(frozen=True)
class FileEntry:
    """A regular file with the size recorded at scan time."""

    path: Path
    size: int


@dataclass(frozen=True)
class DuplicateGroup:
    """Files sharing the same size and content digest."""

    size: int
    digest: str
    paths: tuple[Path, ...]

    @property
    def reclaimable(self) -> int:
        """Bytes freed if every copy but one is removed."""
        return self.size * (len(self.paths) - 1)


def hash_file(path: Path, chunk_size: int = CHUNK_SIZE) -> str:
    """Return the sha256 hex digest of a file, read in fixed chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            block = handle.read(chunk_size)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def iter_files(root: Path, min_bytes: int = 1) -> Iterator[FileEntry]:
    """Yield candidate files under root, skipping small and unreadable ones."""
    root = Path(root)
    for dirpath, dirnames, filenames in os.walk(root, onerror=lambda _err: None):
        dirnames.sort()
        for name in sorted(filenames):
            candidate = Path(dirpath) / name
            try:
                stat = candidate.stat()
            except OSError:
                continue
            if not candidate.is_file() or stat.st_size < min_bytes:
                continue
            yield FileEntry(candidate, stat.st_size)


def size_buckets(entries: Iterable[FileEntry]) -> dict[int, list[Path]]:
    """Group paths by exact size; single-member buckets cannot be duplicates."""
    buckets: dict[int, list[Path]] = {}
    for entry in entries:
        buckets.setdefault(entry.size, []).append(entry.path)
    return {size: paths for size, paths in buckets.items() if len(paths) > 1}


def find_duplicates(root: Path, min_bytes: int = 1) -> list[DuplicateGroup]:
    """Hash only size collisions and return groups ordered by reclaimable bytes."""
    by_size: dict[int, list[FileEntry]] = {}
    for entry in iter_files(root, min_bytes):
        by_size.setdefault(entry.size, []).append(entry)

    groups: list[DuplicateGroup] = []
    for size, bucket in by_size.items():
        if len(bucket) < 2:
            continue
        by_digest: dict[str, list[Path]] = {}
        for entry in bucket:
            try:
                digest = hash_file(entry.path)
            except OSError:
                continue
            by_digest.setdefault(digest, []).append(entry.path)
        for digest, paths in by_digest.items():
            if len(paths) > 1:
                groups.append(DuplicateGroup(size, digest, tuple(paths)))

    groups.sort(key=lambda group: (-group.reclaimable, str(group.paths[0])))
    return groups


def summarize(groups: Iterable[DuplicateGroup]) -> tuple[int, int]:
    """Return (group_count, reclaimable_bytes) for a set of groups."""
    total = 0
    count = 0
    for group in groups:
        total += group.reclaimable
        count += 1
    return count, total
