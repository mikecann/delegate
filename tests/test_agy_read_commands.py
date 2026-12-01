"""Which shell commands a read-only agy seat lets through, against a fake ACP server."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
CLIENT = HERE.parent / "skill" / "reference" / "agy-acp.py"
SERVER = HERE / "fake-acp-server.py"
PY = "/usr/bin/python3" if pathlib.Path("/usr/bin/python3").exists() else sys.executable


class ReadCommandsTest(unittest.TestCase):
    def picks(self, commands):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            brief, out = root / "brief.md", root / "out.md"
            brief.write_text("review this")
            env = dict(os.environ, AGY_STALL="5", FAKE_PROMPT="commands",
                       FAKE_COMMANDS=json.dumps(commands),
                       FAKE_COUNT=str(root / "count"), FAKE_PIDS=str(root / "pids"))
            result = subprocess.run([PY, "-I", str(CLIENT), str(SERVER), folder, str(brief),
                                     str(out), "", "ro"], env=env, capture_output=True,
                                    text=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)
            return dict(zip(commands, json.loads(out.read_text())))

    def test_nl_for_line_numbers_is_allowed_but_not_with_a_redirect(self):
        self.assertEqual(self.picks(["nl -ba some/file", "nl -ba file > out", "cat -n some/file"]),
                         {"nl -ba some/file": "allow", "nl -ba file > out": "reject",
                          "cat -n some/file": "allow"})


if __name__ == "__main__":
    unittest.main()
