"""Duplicate file finder built on the standard library."""

from .scanner import DuplicateGroup, find_duplicates, hash_file, iter_files, summarize

__all__ = ["DuplicateGroup", "find_duplicates", "hash_file", "iter_files", "summarize"]
__version__ = "0.1.0"
