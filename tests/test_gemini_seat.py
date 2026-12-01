"""gemini_seat's own checks, against a fake opencode (no model calls, no real key)."""
import os, pathlib, shutil, sqlite3, subprocess, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SEATS = os.path.join(HERE, "..", "skill", "reference", "seats.zsh")
FAKE_OPENCODE = """#!/bin/sh
[ "$1" = --version ] && { echo 2.0.0; exit 0; }
echo ran >> "$FAKE_RAN"
echo answer
"""


class GeminiSeatTest(unittest.TestCase):
    def setUp(self):
        t = self.t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, t, True)
        self.home, self.run_dir, bin_ = (os.path.join(t, d) for d in ("home", "run", "bin"))
        for d in (self.run_dir, bin_, os.path.join(self.home, ".config", "gemini")):
            os.makedirs(d)
        pathlib.Path(self.home, ".config", "gemini", "api-key").write_text("fake")
        oc = pathlib.Path(bin_, "opencode")
        oc.write_text(FAKE_OPENCODE)
        oc.chmod(0o755)
        self.ran = os.path.join(t, "ran")
        self.env = dict(os.environ, HOME=self.home, RUN=self.run_dir, DIR=t, SEATS=SEATS,
                        OPENCODE_BIN=str(oc), FAKE_RAN=self.ran, LIMIT="60")

    def zsh(self, body):
        return subprocess.run(["zsh", "-c", 'source "$SEATS"\n' + body], env=self.env, cwd=self.t,
                              capture_output=True, text=True, timeout=60)

    def test_missing_brief_fails_instead_of_sending_only_the_reading_budget(self):
        result = self.zsh("gemini_seat gm m e\nseats_wait")
        self.assertIn("gm exit NOBRIEF", pathlib.Path(self.run_dir, "status").read_text())
        self.assertFalse(os.path.exists(self.ran), "opencode was called with no brief")
        self.assertFalse(os.path.exists(os.path.join(self.run_dir, "brief-gm.md")))
        self.assertIn("FAILED", result.stdout)

    def test_cost_says_so_when_no_session_was_recorded(self):
        db = pathlib.Path(self.home, ".local", "share", "opencode", "opencode.db")
        db.parent.mkdir(parents=True)
        with sqlite3.connect(db) as conn:
            conn.execute("create table session_v2 (directory text, time_created integer, model text, cost real,"
                         " tokens_input integer, tokens_cache_read integer, tokens_output integer,"
                         " tokens_reasoning integer)")
        self.zsh("_gemini_cost gm 0")
        cost = pathlib.Path(self.run_dir, "cost-gm.txt").read_text()
        self.assertNotIn("US$0.00", cost)
        self.assertIn("no OpenCode session", cost)

    def test_cost_counts_only_this_seats_model_in_a_folder_with_an_apostrophe(self):
        self.env["DIR"] = folder = os.path.join(self.t, "Mike's repo")
        os.makedirs(folder)
        db = pathlib.Path(self.home, ".local", "share", "opencode", "opencode.db")
        db.parent.mkdir(parents=True)
        with sqlite3.connect(db) as conn:
            conn.execute("create table session_v2 (directory text, time_created integer, model text, cost real,"
                         " tokens_input integer, tokens_cache_read integer, tokens_output integer,"
                         " tokens_reasoning integer)")
            for model, cost in (("gemini-4-neon", 1.25), ("gpt-6.1-sol", 9.0)):
                conn.execute("insert into session_v2 values (?, 10, ?, ?, 1000, 0, 2000, null)",
                             (folder, '{"id":"%s","providerID":"google"}' % model, cost))
        self.zsh("_gemini_cost gm 0 gemini-4-neon")
        cost = pathlib.Path(self.run_dir, "cost-gm.txt").read_text()
        self.assertIn("US$1.25", cost)
        self.assertIn("2k output", cost)


if __name__ == "__main__":
    unittest.main()
