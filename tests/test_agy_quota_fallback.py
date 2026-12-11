"""agy_seat out of the plan's quota: the brief goes to gemini_seat instead (fakes, no model calls)."""
import os, pathlib, shutil, subprocess, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SEATS = os.path.join(HERE, "..", "skill", "reference", "seats.zsh")
FAKE_OPENCODE = """#!/bin/sh
[ "$1" = --version ] && { echo 2.0.0; exit 0; }
echo "$@" >> "$FAKE_RAN"
echo answer from the key
"""
# The Antigravity server and its signature check, faked: it always says the quota is out.
FAKES = """
_agy_signed() { return 0 }
_agy_env() { print -u2 -r -- "agent error: Usage Limit Reached"; return 4 }
"""


class AgyQuotaFallbackTest(unittest.TestCase):
    def setUp(self):
        t = self.t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, t, True)
        self.home, self.run_dir, bin_ = (os.path.join(t, d) for d in ("home", "run", "bin"))
        for d in (self.run_dir, bin_, os.path.join(self.home, ".config", "gemini"),
                  os.path.join(self.home, ".gemini", "antigravity-acp")):
            os.makedirs(d)
        pathlib.Path(self.home, ".config", "gemini", "api-key").write_text("fake")
        pathlib.Path(self.home, ".gemini", "antigravity-acp", "acp_token.json").write_text("{}")
        pathlib.Path(self.run_dir, "brief-op.md").write_text("- Working directory: here\n\nWhat do you think?\n")
        oc = pathlib.Path(bin_, "opencode")
        oc.write_text(FAKE_OPENCODE)
        oc.chmod(0o755)
        self.ran = os.path.join(t, "ran")
        self.env = dict(os.environ, HOME=self.home, RUN=self.run_dir, DIR=t, SEATS=SEATS,
                        OPENCODE_BIN=str(oc), FAKE_RAN=self.ran, LIMIT="60")
        for k in ("WRITE", "RESEARCH", "AGY_NO_FALLBACK"):
            self.env.pop(k, None)

    def zsh(self, body):
        return subprocess.run(["zsh", "-c", 'source "$SEATS"\n' + FAKES + body], env=self.env, cwd=self.t,
                              capture_output=True, text=True, timeout=90)

    def read(self, name):
        return pathlib.Path(self.run_dir, name).read_text()

    def test_quota_out_runs_the_same_brief_on_the_gemini_key(self):
        result = self.zsh("agy_seat op gemini-4-neon\nseats_wait")
        self.assertEqual(self.read("status").strip(), "op exit 0")
        self.assertIn("answer from the key", self.read("out-op.md"))
        self.assertIn("google/gemini-4-neon#high", pathlib.Path(self.ran).read_text())
        self.assertIn("Usage Limit Reached", self.read("err-op-agy.log"))
        self.assertIn("ok      op", result.stdout)
        self.assertIn("Convex's Gemini key", result.stdout)
        self.assertNotIn("FAILED", result.stdout)

    def test_a_write_job_does_not_fall_back(self):
        self.env["WRITE"] = "1"
        result = self.zsh("agy_seat op gemini-4-neon\nseats_wait")
        self.assertEqual(self.read("status").strip(), "op exit 4")
        self.assertFalse(os.path.exists(self.ran), "a write job reached the Gemini key")
        self.assertIn("quota ran out", result.stdout)

    def test_another_failure_does_not_fall_back(self):
        result = self.zsh('_agy_env() { print -u2 -r -- "agent error: something else"; return 4 }\n'
                          "agy_seat op gemini-4-neon\nseats_wait")
        self.assertEqual(self.read("status").strip(), "op exit 4")
        self.assertFalse(os.path.exists(self.ran))
        self.assertIn("FAILED  op (exit 4", result.stdout)


if __name__ == "__main__":
    unittest.main()
