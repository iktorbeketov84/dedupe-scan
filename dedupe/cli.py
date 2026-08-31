"""Command line entry point for the duplicate finder."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .scanner import find_duplicates, summarize
from .store import ScanStore


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dedupe",
        description="Group duplicate files by size and content hash.",
    )
    parser.add_argument("root", type=Path, help="directory to scan")
    parser.add_argument(
        "--min-bytes",
        type=int,
        default=4096,
        help="ignore files smaller than this many bytes",
    )
    parser.add_argument("--db", type=Path, default=None, help="sqlite file used to keep scan rows")
    parser.add_argument("--json", action="store_true", help="emit JSON instead of text")
    return parser


def human_bytes(value: int) -> str:
    """Format a byte count with a binary unit suffix."""
    units = ("B", "KiB", "MiB", "GiB", "TiB")
    size = float(value)
    for unit in units:
        if size < 1024 or unit == units[-1]:
            if unit == "B":
                return f"{int(size)} B"
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{value} B"


def run(args: argparse.Namespace) -> int:
    """Execute one scan and print either text or JSON output."""
    if args.min_bytes < 0:
        print("min-bytes must be zero or greater", file=sys.stderr)
        return 2
    if not args.root.is_dir():
        print(f"not a directory: {args.root}", file=sys.stderr)
        return 2

    groups = find_duplicates(args.root, args.min_bytes)
    count, total = summarize(groups)

    if args.db is not None:
        with ScanStore(args.db) as store:
            scan_id = store.record_scan(args.root, args.min_bytes)
            rows = []
            for group in groups:
                for path in group.paths:
                    rows.append((path, group.size, group.digest))
            store.add_files(scan_id, rows)

    if args.json:
        payload = {
            "root": str(args.root),
            "groups": [
                {
                    "size": group.size,
                    "digest": group.digest,
                    "paths": [str(path) for path in group.paths],
                    "reclaimable": group.reclaimable,
                }
                for group in groups
            ],
            "group_count": count,
            "reclaimable_bytes": total,
        }
        print(json.dumps(payload, indent=2))
        return 0

    for group in groups:
        print(f"{group.digest[:12]}  {human_bytes(group.size)} each")
        for path in group.paths:
            print(f"  {path}")
    print(f"{count} duplicate groups, {human_bytes(total)} reclaimable")
    return 0


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
