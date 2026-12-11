import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from dedupe.cli import build_parser, run


class CliEdgeTest(unittest.TestCase):
    def test_negative_min_bytes_exits_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            argv = [tmp, "--min-bytes", "-1"]
            with contextlib.redirect_stderr(io.StringIO()):
                code = run(build_parser().parse_args(argv))
            self.assertEqual(code, 2)

    def test_empty_tree_reports_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = run(build_parser().parse_args([tmp, "--json"]))
            self.assertEqual(code, 0)
            self.assertIn('"group_count": 0', buffer.getvalue())


if __name__ == "__main__":
    unittest.main()
