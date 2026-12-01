"""opencode_seat passes the brief as the message even when it starts with a dash."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest


SEATS = pathlib.Path(__file__).resolve().parents[1] / "skill/reference/seats.zsh"
# Every brief from SKILL.md's template starts like this. On 1 Dec 2026 OpenCode 2.4.2 read
# it as a cluster of short flags and printed its help instead of running.
BRIEF = "- Working directory: /tmp/x\n- 151 occurrences of -h\n\nReview this."


class OpenCodeBriefTest(unittest.TestCase):
    def run_seat(self, version):
        with tempfile.TemporaryDirectory() as temporary:
            root = pathlib.Path(temporary)
            for name in ("run", "work"):
                (root / name).mkdir()
            (root / "run/brief-probe.md").write_text(BRIEF)
            fake = root / "opencode"
            fake.write_text(
                f"#!{sys.executable}\n"
                "import json, os, sys\n"
                f"if sys.argv[1:] == ['--version']: print({version!r}); sys.exit(0)\n"
                "open(os.environ['ARGV_LOG'], 'w').write(json.dumps(sys.argv[1:]))\n"
            )
            fake.chmod(0o755)
            log = root / "argv.json"
            env = dict(os.environ, HOME=str(root), OPENCODE_BIN=str(fake), ARGV_LOG=str(log),
                       WRITE="", RESEARCH="")
            script = 'source "$1"; RUN=$2; DIR=$3; LIMIT=10; opencode_seat probe test/model high; wait'
            process = subprocess.run(["zsh", "-c", script, "zsh", str(SEATS), str(root / "run"), str(root / "work")],
                                     env=env, capture_output=True, text=True, timeout=20)
            self.assertEqual(process.returncode, 0, process.stderr)
            self.assertIn("probe exit 0", (root / "run/status").read_text())
            return json.loads(log.read_text())

    def test_brief_follows_end_of_options(self):
        for version, flags in (("opencode v2.4.2", ["--standalone", "-m", "test/model#high"]),
                               ("1.19.6", ["-m", "test/model", "--variant", "high"])):
            with self.subTest(version=version):
                argv = self.run_seat(version)
                self.assertEqual(argv[0], "run")
                for flag in flags:
                    self.assertIn(flag, argv[:argv.index("--")])
                self.assertEqual(argv[argv.index("--"):], ["--", BRIEF])


if __name__ == "__main__":
    unittest.main()
