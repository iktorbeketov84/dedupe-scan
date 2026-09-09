import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from dedupe.cli import build_parser, human_bytes, run
from dedupe.scanner import find_duplicates, hash_file, summarize
from dedupe.store import ScanStore


def write(path: Path, data: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


class ScannerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_groups_identical_content(self):
        payload = b"x" * 5000
        write(self.root / "a.bin", payload)
        write(self.root / "nested" / "b.bin", payload)
        write(self.root / "unique.bin", b"y" * 5000)
        groups = find_duplicates(self.root, 1024)
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0].reclaimable, 5000)
        self.assertEqual(len(groups[0].paths), 2)

    def test_same_size_different_content_not_grouped(self):
        write(self.root / "a.bin", b"a" * 4096)
        write(self.root / "b.bin", b"b" * 4096)
        self.assertEqual(find_duplicates(self.root, 1), [])

    def test_min_bytes_filters(self):
        write(self.root / "a.bin", b"z" * 100)
        write(self.root / "b.bin", b"z" * 100)
        self.assertEqual(find_duplicates(self.root, 4096), [])
        self.assertEqual(len(find_duplicates(self.root, 1)), 1)

    def test_hash_file_matches_known_digest(self):
        target = write(self.root / "a.txt", b"abc")
        self.assertEqual(
            hash_file(target),
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
        )

    def test_summarize(self):
        write(self.root / "a.bin", b"q" * 2048)
        write(self.root / "b.bin", b"q" * 2048)
        count, total = summarize(find_duplicates(self.root, 1))
        self.assertEqual((count, total), (1, 2048))


class StoreTest(unittest.TestCase):
    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            with ScanStore(Path(tmp) / "scan.sqlite3") as store:
                scan_id = store.record_scan(Path("/data"), 4096)
                added = store.add_files(
                    scan_id,
                    [
                        (Path("/data/a.bin"), 8192, "aa"),
                        (Path("/data/b.bin"), 8192, "aa"),
                        (Path("/data/c.bin"), 8192, "bb"),
                    ],
                )
                self.assertEqual(added, 3)
                groups = store.duplicate_groups(scan_id)
                self.assertEqual(len(groups), 1)
                self.assertEqual(groups[0]["copies"], 2)
                self.assertEqual(store.total_reclaimable(scan_id), 8192)


class CliTest(unittest.TestCase):
    def test_human_bytes(self):
        self.assertEqual(human_bytes(0), "0 B")
        self.assertEqual(human_bytes(2048), "2.0 KiB")

    def test_json_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write(root / "a.bin", b"k" * 4096)
            write(root / "b.bin", b"k" * 4096)
            buffer = io.StringIO()
            argv = [str(root), "--json", "--min-bytes", "1"]
            with contextlib.redirect_stdout(buffer):
                code = run(build_parser().parse_args(argv))
            self.assertEqual(code, 0)
            payload = json.loads(buffer.getvalue())
            self.assertEqual(payload["reclaimable_bytes"], 4096)
            self.assertEqual(payload["group_count"], 1)

    def test_missing_directory_exits_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "nope"
            code = run(build_parser().parse_args([str(missing)]))
            self.assertEqual(code, 2)

    def test_db_records_scan(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "tree"
            write(root / "a.bin", b"m" * 2048)
            write(root / "b.bin", b"m" * 2048)
            db_path = Path(tmp) / "scan.sqlite3"
            argv = [str(root), "--min-bytes", "1", "--db", str(db_path), "--json"]
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = run(build_parser().parse_args(argv))
            self.assertEqual(code, 0)
            self.assertTrue(db_path.exists())
            with ScanStore(db_path) as store:
                self.assertEqual(store.total_reclaimable(1), 2048)


if __name__ == "__main__":
    unittest.main()
