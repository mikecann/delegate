"""grok_seat's fail-open check, against a fake grok (no model calls)."""
import os, pathlib, shutil, subprocess, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SEATS = os.path.join(HERE, "..", "skill", "reference", "seats.zsh")
# Grok 1.0.97 prints one of these on stderr for a --tools or --disallowed-tools
# entry it doesn't know (its binary has both forms), and runs anyway.
FAKE_GROK = """#!/bin/sh
[ -n "$FAKE_WARNING" ] && echo "$FAKE_WARNING" >&2
echo answer
exit ${FAKE_EXIT:-0}
"""


class GrokSeatTest(unittest.TestCase):
    def setUp(self):
        t = self.t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, t, True)
        self.run_dir, bin_ = os.path.join(t, "run"), os.path.join(t, "bin")
        for d in (self.run_dir, bin_):
            os.makedirs(d)
        grok = pathlib.Path(bin_, "grok")
        grok.write_text(FAKE_GROK)
        grok.chmod(0o755)
        pathlib.Path(self.run_dir, "brief-gk.md").write_text("brief")
        self.env = dict(os.environ, RUN=self.run_dir, DIR=t, SEATS=SEATS, LIMIT="60",
                        PATH=bin_ + os.pathsep + os.environ["PATH"])

    def status(self, warning, prelude=""):
        self.env["FAKE_WARNING"] = warning
        pathlib.Path(self.run_dir, "status").unlink(missing_ok=True)
        subprocess.run(["zsh", "-c", prelude + 'source "$SEATS"\ngrok_seat gk m e\nseats_wait'], env=self.env,
                       cwd=self.t, capture_output=True, text=True, timeout=60)
        return pathlib.Path(self.run_dir, "status").read_text().strip()

    def test_one_unknown_tools_name_is_unlocked(self):
        self.assertEqual(self.status("--tools: `bogus` names no tool, so other tools stay available"),
                         "gk exit UNLOCKED")

    def test_several_unknown_tools_names_are_unlocked(self):
        self.assertEqual(self.status("--tools: `a`, `b` name no tool, so other tools stay available"),
                         "gk exit UNLOCKED")

    def test_an_unknown_disallowed_name_leaves_the_connectors(self):
        self.assertEqual(self.status("--disallowed-tools: `use_tool` names no tool, so it removes nothing"),
                         "gk exit UNLOCKED")

    def test_a_failing_grok_in_an_err_exit_script_still_reports(self):
        self.env["FAKE_EXIT"] = "1"
        self.assertEqual(self.status("--tools: `bogus` names no tool, so other tools stay available",
                                     "setopt err_exit\n"), "gk exit UNLOCKED")

    def test_a_write_seat_has_no_lock_to_lose(self):
        self.env["WRITE"] = "1"
        self.assertEqual(self.status("names no tool"), "gk exit 0")

    def test_no_warning_is_a_normal_exit(self):
        self.assertEqual(self.status(""), "gk exit 0")


if __name__ == "__main__":
    unittest.main()
