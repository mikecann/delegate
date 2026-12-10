"""Stall watchdog in skill/reference/agy-acp.py, against a fake ACP server.

python3 -m unittest discover -s tests   (from the repo root; takes about 35 seconds)
"""
import os, pathlib, shutil, subprocess, sys, tempfile, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CLIENT = os.path.join(HERE, "..", "skill", "reference", "agy-acp.py")
SEATS = os.path.join(HERE, "..", "skill", "reference", "seats.zsh")
SERVER = os.path.join(HERE, "fake-acp-server.py")
# seats.zsh runs the client on the system Python
PY = "/usr/bin/python3" if os.path.exists("/usr/bin/python3") else sys.executable


class StallTest(unittest.TestCase):
    term_after = 0
    def run_client(self, mode="ro", brief="review this", **env):
        t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, t, True)
        brief_path, out = os.path.join(t, "brief.md"), os.path.join(t, "out.md")
        pathlib.Path(brief_path).write_text(brief)
        self.pids = os.path.join(t, "pids")
        self.count = os.path.join(t, "count")
        e = dict(os.environ, **{"AGY_STALL": "2", "FAKE_COUNT": self.count, "FAKE_PIDS": self.pids, **env})
        start = time.monotonic()
        p = subprocess.Popen([PY, "-I", CLIENT, SERVER, t, brief_path, out, "", mode],
                             env=e, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if self.term_after:
            time.sleep(self.term_after)
            p.terminate()  # what timeout(1) sends at LIMIT
        self.err = p.communicate(timeout=60)[1]
        self.elapsed = time.monotonic() - start
        self.out = pathlib.Path(out).read_text() if os.path.exists(out) else None
        return p.returncode

    def servers_started(self):
        return int(pathlib.Path(self.count).read_text())

    def left_running(self):
        time.sleep(0.3)
        left = []
        for pid in pathlib.Path(self.pids).read_text().split():
            try:
                os.kill(int(pid), 0)
                left.append(pid)
            except ProcessLookupError:
                pass
        return left

    def test_short_limit_explains_why_the_default_watchdog_cannot_fire(self):
        self.assertEqual(self.run_client(FAKE_PROMPT="answer", AGY_STALL="", AGY_LIMIT="900"), 0, self.err)
        self.assertIn("LIMIT=900s ends before the 1200s prompt silence watchdog", self.err)
        self.assertIn("not evidence that the agent stalled", self.err)
        self.assertEqual(self.out, "answer from server 1")

    def test_quiet_twice_gives_up_with_its_own_exit(self):
        self.assertEqual(self.run_client(FAKE_PROMPT="quiet"), 5, self.err)
        self.assertIn("Retrying once", self.err)
        self.assertIn("stalled again", self.err)
        self.assertEqual(self.servers_started(), 2)
        self.assertLess(self.elapsed, 15)
        self.assertEqual(self.left_running(), [])

    def test_quiet_once_then_retry_answers(self):
        self.assertEqual(self.run_client(FAKE_FIRST="quiet", FAKE_PROMPT="answer"), 0, self.err)
        self.assertIn("Retrying once", self.err)
        self.assertEqual(self.out, "answer from server 2")
        self.assertEqual(self.left_running(), [])

    def test_children_holding_stdout_are_ended_too(self):
        self.assertEqual(self.run_client(FAKE_PROMPT="child"), 5, self.err)
        self.assertLess(self.elapsed, 15)
        self.assertEqual(self.left_running(), [])

    def test_server_that_stops_reading_a_big_brief_is_caught(self):
        self.assertEqual(self.run_client(FAKE_PROMPT="deaf", brief="x" * 1_000_000), 5, self.err)
        self.assertLess(self.elapsed, 15)
        self.assertEqual(self.left_running(), [])

    def test_slow_but_busy_session_is_left_alone(self):
        self.assertEqual(self.run_client(FAKE_PROMPT="chatty", FAKE_SECONDS="5"), 0, self.err)
        self.assertNotIn("stalled", self.err)
        self.assertEqual(self.out, "answer from server 1")

    def test_write_job_is_not_replayed(self):
        self.assertEqual(self.run_client(mode="write", FAKE_PROMPT="quiet"), 5, self.err)
        self.assertEqual(self.servers_started(), 1)

    def test_no_retry_without_room_in_limit(self):
        self.assertEqual(self.run_client(FAKE_PROMPT="quiet", AGY_LIMIT="10"), 5, self.err)
        self.assertIn("Not enough of LIMIT", self.err)
        self.assertEqual(self.servers_started(), 1)

    def test_handshake_has_its_own_short_window(self):
        self.assertEqual(self.run_client(FAKE_PROMPT="mute", AGY_STALL="30", AGY_INIT_STALL="1"), 5, self.err)
        self.assertIn("during initialize. Retrying once", self.err)
        self.assertIn("stalled again", self.err)
        self.assertEqual(self.servers_started(), 2)
        self.assertLess(self.elapsed, 15)
        self.assertEqual(self.left_running(), [])

    def test_session_new_stall_uses_the_handshake_window(self):
        self.assertEqual(self.run_client(FAKE_PROMPT="nosession", AGY_STALL="30", AGY_INIT_STALL="1"), 5, self.err)
        self.assertIn("during session/new", self.err)
        self.assertLess(self.elapsed, 15)

    def test_handshake_retry_only_needs_room_for_its_window(self):
        # 90 s of LIMIT has no room for another 100 s prompt window (plus 60), but has for a 1 s handshake one.
        self.assertEqual(self.run_client(FAKE_FIRST="mute", FAKE_PROMPT="answer", AGY_STALL="100",
                                         AGY_INIT_STALL="1", AGY_LIMIT="90"), 0, self.err)
        self.assertIn("Retrying once", self.err)
        self.assertEqual(self.out, "answer from server 2")

    def test_other_failure_after_a_stall_is_not_called_a_stall(self):
        self.assertEqual(self.run_client(FAKE_FIRST="quiet", FAKE_PROMPT="error"), 1, self.err)
        self.assertIn("session/prompt failed", self.err)

    def test_limit_keeps_the_answer_so_far(self):
        self.term_after = 2
        self.assertEqual(self.run_client(FAKE_PROMPT="partial", AGY_STALL="30"), 124, self.err)
        self.assertEqual(self.out, "half an answer")
        self.assertEqual(self.left_running(), [])

    def test_usage_mode_prints_the_servers_usage_report(self):
        t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, t, True)
        e = dict(os.environ, AGY_STALL="2", FAKE_COUNT=os.path.join(t, "count"), FAKE_PIDS=os.path.join(t, "pids"),
                 FAKE_PROMPT="answer")
        p = subprocess.run([PY, "-I", CLIENT, SERVER, "usage"], env=e, capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stdout.strip(), "answer from server 1")

    def test_harness_crash_reported_as_end_turn_is_not_a_review(self):
        failure = pathlib.Path(HERE, "fixtures", "agy-harness-exit1006.txt").read_text()
        self.assertEqual(self.run_client(FAKE_PROMPT="answer", FAKE_ANSWER=failure, FAKE_CHUNK_SIZE="17"), 6, self.err)
        self.assertEqual(self.out, failure)
        self.assertEqual(self.servers_started(), 1)
        self.assertIn("agent execution failed", self.err)
        self.assertEqual(self.left_running(), [])

    def test_proxy_request_failure_reported_as_end_turn_is_not_a_review(self):
        failure = 'received model response error: doRequest: error sending request: Post "http://127.0.0.1:60752/v1beta/models/gemini-4-neon-high:streamGenerateContent?alt=sse": context canceled'
        self.assertEqual(self.run_client(FAKE_PROMPT="answer", FAKE_ANSWER=failure), 6, self.err)
        self.assertEqual(self.out, failure)

    def test_harness_crash_after_some_text_is_not_a_review(self):
        failure = pathlib.Path(HERE, "fixtures", "agy-harness-exit1006.txt").read_text()
        answer = "I'll start by reading the diff.\n\n" + failure
        self.assertEqual(self.run_client(FAKE_PROMPT="answer", FAKE_ANSWER=answer), 6, self.err)

    def test_harness_crash_with_no_line_break_is_not_a_review(self):
        failure = pathlib.Path(HERE, "fixtures", "agy-harness-exit1006.txt").read_text()
        self.assertEqual(self.run_client(FAKE_PROMPT="answer", FAKE_ANSWER="Checking the diff." + failure), 6, self.err)

    def test_crash_after_a_quoted_crash_is_not_a_review(self):
        failure = pathlib.Path(HERE, "fixtures", "agy-harness-exit1006.txt").read_text()
        answer = "The log said:\n```text\n" + failure + "\n```\nNow checking the fix.\n" + failure
        self.assertEqual(self.run_client(FAKE_PROMPT="answer", FAKE_ANSWER=answer), 6, self.err)

    def test_lost_connection_is_not_a_review(self):
        answer = "Reading files.\nAgent connection was lost and could not be re-established: closed"
        self.assertEqual(self.run_client(FAKE_PROMPT="answer", FAKE_ANSWER=answer), 6, self.err)

    def test_usage_limit_is_a_quota_error(self):
        answer = "Usage Limit Reached\n\nYou have reached your current quota for this period."
        self.assertEqual(self.run_client(FAKE_PROMPT="answer", FAKE_ANSWER=answer), 4, self.err)

    def test_usage_limit_with_a_refusal_stop_is_a_quota_error(self):
        # 9 Dec 2026: Antigravity ended an out-of-quota turn with stopReason "refusal".
        answer = ("Usage Limit Reached\n\nYou have reached your current quota for this period. "
                  "Your limit will reset in 2 days, 22 hours.")
        self.assertEqual(self.run_client(FAKE_PROMPT="answer", FAKE_ANSWER=answer, FAKE_STOP="refusal"), 4, self.err)
        self.assertIn("agent error: Usage Limit Reached", self.err)

    def test_a_plain_refusal_still_exits_3(self):
        self.assertEqual(self.run_client(FAKE_PROMPT="answer", FAKE_ANSWER="I can't help with that.", FAKE_STOP="refusal"), 3, self.err)

    def test_valid_review_quoting_the_harness_error_still_succeeds(self):
        failure = pathlib.Path(HERE, "fixtures", "agy-harness-exit1006.txt").read_text()
        answer = "P2: the runner counts a harness crash as a completed review. The log was:\n\n```text\n" + failure + "\n```"
        self.assertEqual(self.run_client(FAKE_PROMPT="answer", FAKE_ANSWER=answer), 0, self.err)
        self.assertEqual(self.out, answer)
        self.assertNotIn("agent execution failed", self.err)

    def test_seats_wait_rejects_nonempty_harness_failure_output(self):
        run = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, run, True)
        pathlib.Path(run, "status").write_text("gemini exit 6\n")
        pathlib.Path(run, "out-gemini.md").write_text("Agent execution error: Harness process exited unexpectedly (WS close code 1006).")
        p = subprocess.run(["zsh", "-c", 'source "$1"; RUN=$2; seats_wait', "zsh", SEATS, run],
                           capture_output=True, text=True, timeout=30)
        self.assertIn("FAILED  gemini (exit 6", p.stdout)
        self.assertNotIn("ok      gemini", p.stdout)

    def test_seats_wait_names_a_used_up_quota(self):
        run = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, run, True)
        pathlib.Path(run, "status").write_text("opinion exit 4\n")
        pathlib.Path(run, "err-opinion.log").write_text("stop: refusal\nagent error: Usage Limit Reached\n\nYou have reached your current quota for this period.\n")
        p = subprocess.run(["zsh", "-c", 'source "$1"; RUN=$2; seats_wait', "zsh", SEATS, run],
                           capture_output=True, text=True, timeout=30)
        self.assertIn("FAILED  opinion (Antigravity plan's quota ran out", p.stdout)

    def test_seats_wait_names_a_stall(self):
        run = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, run, True)
        pathlib.Path(run, "status").write_text("gemini exit STALLED\n")
        p = subprocess.run(["zsh", "-c", 'source "$1"; RUN=$2; seats_wait', "zsh", SEATS, run],
                           capture_output=True, text=True, timeout=30)
        self.assertIn("FAILED  gemini (stalled", p.stdout)


if __name__ == "__main__":
    unittest.main()
