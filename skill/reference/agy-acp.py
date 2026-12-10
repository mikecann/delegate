"""Minimal ACP client that runs one prompt through Google's antigravity-acp agent.

agy_seat in seats.zsh runs this. It does what T3 Code does: launch Google's own,
unmodified agy_acp_server over the Agent Client Protocol, signed in with Mike's Google
account, and send it one prompt. The read-only lock is ACP's permission flow: the
session stays in the agent's "default" mode, where every tool call asks the client
first, and this client allows only reads (plus searches and fetches with RESEARCH=1)
and rejects everything else. It also declares no file or terminal access of its own.

python3 -I agy-acp.py <server> <dir> <brief> <out> <model> <mode: ro|research|write>
python3 -I agy-acp.py <server> login
python3 -I agy-acp.py <server> models
python3 -I agy-acp.py <server> usage   (the plan's quota left; the server answers /usage itself, no model turn)
Tool calls, permission answers and errors go to stderr.

Stall watchdog: if the server sends nothing at all while a request is open, for INIT_STALL
seconds during the handshake (initialize, session/new, set_config_option; AGY_INIT_STALL,
default 120) or STALL seconds once the prompt is sent (AGY_STALL, default 1200), the session
is ended and the whole job retried once from a fresh server. A second stall exits 5, which
seats.zsh records as STALLED. login prints Google's sign-in link (run the server with
BROWSER="/bin/echo %s") and waits for it with no stall watch.
"""

import json
import re
import shlex
import os
import subprocess
import sys
import shutil
import signal
import tempfile
import threading
import time

# The agent has no listing or code-search tool of its own: it runs grep and ls in a shell.
# So read-only seats allow one plain command from this list. Anything that could run
# another program or write (pipes, redirects, ;, &, $, backticks, subshells, env
# assignments) is refused. The shell still expands braces and globs after this check, so
# only programs with no option that writes or runs anything are listed: no find
# (`{-exec,touch}` expands to -exec, Codex review 19 Nov 2026), no rg (--pre), no sort (-o).
# nl went in on 1 Dec 2026: Gemini fix reviews kept asking for `nl -ba` line numbers, and
# after a few refusals two of three seats decided they couldn't read the repo at all.
READ_COMMANDS = {"grep", "egrep", "fgrep", "ls", "cat", "head", "tail", "wc", "stat", "nl"}

READ_GUIDANCE = """Read-only tool guidance from the client:
- File reads are allowed. To discover real filenames, use one plain ls or grep command;
  cat, head, tail, wc, stat and nl are also allowed. Do not guess a series of filenames.
- No command chains, pipes, redirects, shell substitutions or other commands are allowed.
- A refused command only means that command: use another allowed one (cat -n or nl -ba for
  line numbers). It doesn't mean you can't read the repo.
- A symlink may resolve outside the workspace and be refused by the server. If a source
  is unavailable, use the supplied code or report the limitation instead of retrying it.
"""


def tool_paths(update):
    """Only explicit file locations, never prompts, commands or returned file bodies."""
    locations = update.get("locations") or []
    paths = [p.get("path") for p in locations if isinstance(p, dict)] if isinstance(locations, list) else []
    raw = update.get("rawInput") or {}
    if isinstance(raw, dict):
        paths += [raw.get(k) for k in ("AbsolutePath", "TargetFile", "path", "filePath", "file_path")]
    return list(dict.fromkeys(p[:600] for p in paths if isinstance(p, str) and p.startswith(("/", "file:///"))))[:3]


def tool_failure_reason(update):
    """Classify error text without copying arbitrary tool output into the log."""
    texts = []
    raw = update.get("rawOutput") or {}
    if isinstance(raw, dict):
        for key in ("error", "message", "errorMessage"):
            value = raw.get(key)
            if isinstance(value, str):
                texts.append(value)
            elif isinstance(value, dict) and isinstance(value.get("message"), str):
                texts.append(value["message"])
    elif isinstance(raw, str):
        texts.append(raw)
    for block in update.get("content") or []:
        if isinstance(block, dict):
            content = block.get("content", block)
            if isinstance(content, dict) and content.get("type") == "text":
                texts.append(content.get("text", ""))
    text = "\n".join(t[:8000] for t in texts if isinstance(t, str)).lower()
    if "outside the allowed workspace" in text or "outside the workspace" in text:
        return "path resolves outside the workspace (check symlinks)"
    if any(s in text for s in ("does not exist", "no such file", "file not found")):
        return "path does not exist (discover filenames with ls/grep)"
    if any(s in text for s in ("denied by user", "denied by pre-tool hook", "permission denied", "access to path")):
        return "denied by the permission policy"
    if "is a directory" in text:
        return "requested path is a directory"
    if any(s in text for s in ("out of range", "invalid line", "endline", "startline")):
        return "requested line range is invalid"
    return "unrecognized error (tool output omitted)"


def read_only_command(cmd):
    if not isinstance(cmd, str) or re.search(r"[$`\\\n\r!]", cmd):
        return False
    lex = shlex.shlex(cmd, posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    lex.commenters = ""  # the shell only starts a comment at a word boundary
    try:
        words = list(lex)
    except ValueError:
        return False
    if not words or words[0] not in READ_COMMANDS:
        return False
    if any(w and set(w) <= set("();<>|&") for w in words):
        return False
    return True


server = sys.argv[1]
login = sys.argv[2:] == ["login"]
models = sys.argv[2:] == ["models"]
usage = sys.argv[2:] == ["usage"]
cwd, brief_path, out_path, model, mode = (sys.argv[2:7] if not (login or models or usage) else [None] * 5)
# File reads run without asking. "search" also covers web search, so it's
# only allowed with web access.
ALLOW = {"read"} | ({"search", "fetch"} if mode == "research" else set())
# On 20 Nov 2026 one review got its last event straight after a refused command and then
# nothing for 39 minutes, with the server idle, until it was killed by hand; ten other
# reviews that day finished in 5 to 9 minutes. The server doesn't stream its thinking, so a
# healthy turn can be silent for a long time too. Measured the same day: a 23 KB review that
# made no tool calls sent nothing for 271 s, then streamed its answer, and a replay of the
# hung review (64 KB brief, under taskpolicy -b alongside other seats) went 591 s without an
# event before its next tool call and then finished normally after 22 minutes. 1200 s is
# twice that. With the default LIMIT=900 the overall timeout ends it first.
STALL = float(os.environ.get("AGY_STALL") or 1200)
# The handshake before the prompt should answer in seconds. On 23 Nov 2026 reviews sat
# 1229 s in initialize before the prompt-sized window fired, then waited it out again on the
# retry: 40 minutes before the caller could fall back to gemini_seat.
INIT_STALL = float(os.environ.get("AGY_INIT_STALL") or min(120, STALL))
STALLED = 5
AGENT_FAILED = 6
# agy_seat passes its LIMIT, so a retry that couldn't get a full stall window (of the phase
# that stalled) before timeout(1) ends it isn't started: the seat stops as STALLED, not 124.
LIMIT = float(os.environ.get("AGY_LIMIT") or 0)
START = time.monotonic()
sessions = []  # every server started, so cleanup finds them even mid-construction
STOP_SIGNALS = {signal.SIGTERM, signal.SIGINT, signal.SIGHUP}
stop_state = {"starting": False, "code": None}


def log(msg):
    print(msg, file=sys.stderr, flush=True)


if not (login or models or usage) and LIMIT and LIMIT <= STALL:
    log(f"watchdog: LIMIT={LIMIT:g}s ends before the {STALL:g}s prompt silence watchdog. "
        "Exit 124 is the overall limit, not evidence that the agent stalled. "
        "Give a long review more LIMIT, or set AGY_STALL deliberately.")


class Stalled(Exception):
    def __init__(self, msg, window):
        super().__init__(msg)
        self.window = window  # the stall window of the phase that stalled


class Session:
    """One server process and its ACP state. A retry gets a new one."""

    def __init__(self):
        self.proc = self.home = self.reader_thread = None
        self.answer = []
        self.tool_calls = {}
        sessions.append(self)
        # The server writes a skills/ folder into its session cwd, so the session runs from
        # an empty folder of its own and the job's folder goes in as an additional directory.
        self.home = tempfile.mkdtemp(prefix="agy-cwd-")
        # Its own process group, so close() also ends localharness_external and any tool it runs.
        # A stop signal waits until the handle is stored, so cleanup can always find the server.
        # Not by blocking signals: the server inherited the block, and a plain kill of it
        # (or of timeout, which passes it on) did nothing until 23 Nov 2026.
        stop_state["starting"] = True
        try:
            self.proc = subprocess.Popen([server], cwd=self.home, stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                         bufsize=1, encoding="utf-8", errors="replace",
                                         start_new_session=True)
        finally:
            stop_state["starting"] = False
        if stop_state["code"] is not None:
            sys.exit(stop_state["code"])
        self.lock = threading.Lock()
        self.next_id = 0
        self.waiting = {}
        self.reader_done = threading.Event()
        self.last_event = time.monotonic()
        self.reader_thread = threading.Thread(target=self.reader, daemon=True)
        self.reader_thread.start()

    def close(self):
        if self.proc and self.proc.returncode is None:  # a reaped pid can be reused
            try:
                os.killpg(self.proc.pid, signal.SIGKILL)
            except OSError:
                pass
            self.proc.kill()
            self.proc.wait()
            if self.reader_thread:  # let it take what's left in the pipe into the answer
                self.reader_thread.join(5)
        if self.home:
            shutil.rmtree(self.home, ignore_errors=True)

    def write(self, msg):
        with self.lock:
            self.proc.stdin.write(json.dumps(msg) + "\n")
            self.proc.stdin.flush()

    def send(self, msg):
        try:
            self.write(msg)
        except (OSError, ValueError):  # the server is gone; the reader ends the wait
            pass

    def request(self, method, params, watch=INIT_STALL):
        """watch is the stall window in seconds, or None for no watch."""
        self.next_id += 1
        rid = self.next_id
        done = threading.Event()
        with self.lock:
            if self.reader_done.is_set():
                raise SystemExit(f"agent stopped answering before {method}")
            self.waiting[rid] = [done, None]
        self.last_event = time.monotonic()
        # Sent from a thread, so a server that stops reading its input (a big brief fills the
        # pipe) is caught by the watch below rather than blocking here.
        threading.Thread(target=self.send, daemon=True,
                         args=({"jsonrpc": "2.0", "id": rid, "method": method, "params": params},)).start()
        while not done.wait(1):
            quiet = time.monotonic() - self.last_event
            if watch and quiet > watch:
                raise Stalled(f"no event from the agent for {quiet:.0f}s during {method}", watch)
        msg = self.waiting.pop(rid)[1]
        if msg is None:
            raise SystemExit(f"agent exited during {method}")
        if "error" in msg:
            raise SystemExit(f"{method} failed: {json.dumps(msg['error'])[:2000]}")
        return msg["result"]

    def reader(self):
        try:
            for line in self.proc.stdout:
                try:
                    self.handle(line)
                except Exception as e:  # a malformed message shouldn't leave requests waiting
                    log(f"bad message from agent ({e!r}): {line[:300]!r}")
        except Exception as e:
            log(f"reader stopped: {e!r}")
        finally:
            with self.lock:
                self.reader_done.set()
                for entry in list(self.waiting.values()):
                    entry[0].set()

    def handle(self, line):
        try:
            msg = json.loads(line)
        except ValueError:  # BROWSER=/bin/echo prints the sign-in link here
            if "accounts.google.com" in line:
                log("Sign in here: " + line.strip())
            return
        if not isinstance(msg, dict):
            raise ValueError("not an object")
        self.last_event = time.monotonic()  # only real messages count as signs of life
        method = msg.get("method")
        if method is None:
            entry = self.waiting.get(msg.get("id"))
            if entry:
                entry[1] = msg
                entry[0].set()
        elif method == "session/request_permission":
            try:
                self.on_permission(msg)
            except Exception:
                self.write({"jsonrpc": "2.0", "id": msg.get("id"),
                            "result": {"outcome": {"outcome": "cancelled"}}})
                raise
        elif "id" in msg:  # fs, terminal or anything else we didn't offer
            log(f"refused agent request {method}")
            self.write({"jsonrpc": "2.0", "id": msg["id"],
                        "error": {"code": -32601, "message": "not supported"}})
        elif method == "session/update":
            u = msg["params"]["update"]
            kind = u.get("sessionUpdate")
            if kind == "agent_message_chunk" and u.get("content", {}).get("type") == "text":
                self.answer.append(u["content"]["text"])
            elif kind in ("tool_call", "tool_call_update"):
                call_id = u.get("toolCallId")
                call = self.tool_calls.setdefault(call_id, {})
                paths = tool_paths(u) or call.get("paths", [])
                call["paths"] = paths
                # A permission request may leave out _meta that an earlier frame had, so remember it.
                call["mcp"] = call.get("mcp", False) or is_mcp_call(u)
                if kind == "tool_call":
                    log(f"tool: {u.get('kind')} {u.get('title')!r} {u.get('status') or ''}")
                if u.get("status") == "failed":
                    log(f"tool failed: {call_id} paths={json.dumps(paths)}: {tool_failure_reason(u)}")
                if u.get("status") in ("completed", "failed"):
                    self.tool_calls.pop(call_id, None)

    def on_permission(self, msg):
        p = msg["params"]
        if os.environ.get("AGY_ACP_DEBUG"):
            log("permission request: " + json.dumps(p)[:3000])
        call = p.get("toolCall") or {}
        kind = call.get("kind") or "other"
        title = call.get("title") or ""
        opts = p.get("options") or []
        # An MCP server's tool is never a plain read, whatever kind it's labelled, and isn't
        # allowed in WRITE seats either, as the other seats keep MCP off (Threadbear's Antigravity
        # adapter refuses these too). None are configured today; this keeps it so.
        from_mcp = is_mcp_call(call) or is_mcp_call(p) or self.tool_calls.get(call.get("toolCallId"), {}).get("mcp", False)
        allowed = not from_mcp and (mode == "write" or kind in ALLOW or (
            kind == "execute" and read_only_command((call.get("rawInput") or {}).get("CommandLine"))))
        want = "allow" if allowed else "reject"
        # Only a one-shot allow: an "always" grant could let later calls skip this check.
        # Any reject will do, since an "always" reject only refuses more.
        pick = next((o for o in opts if o.get("kind") == want + "_once"), None)
        if pick is None and want == "reject":
            pick = next((o for o in opts if (o.get("kind") or "").startswith("reject")), None)
        if pick is None:
            log(f"permission: no {want} option for {kind} {title!r}, cancelling")
            self.write({"jsonrpc": "2.0", "id": msg["id"], "result": {"outcome": {"outcome": "cancelled"}}})
            return
        log(f"permission: {want} {kind} {title!r}")
        self.write({"jsonrpc": "2.0", "id": msg["id"],
                    "result": {"outcome": {"outcome": "selected", "optionId": pick["optionId"]}}})


def is_mcp_call(frame):
    meta = frame.get("_meta") if isinstance(frame, dict) else None
    return isinstance(meta, dict) and (bool(meta.get("is_mcp_tool_call")) or "mcp" in meta)


def run(s):
    s.request("initialize", {"protocolVersion": 1, "clientInfo": {"name": "delegate", "version": "1"},
                             "clientCapabilities": {"fs": {"readTextFile": False, "writeTextFile": False},
                                                    "terminal": False}})
    if login:  # waits on a person, so no stall watch
        r = s.request("authenticate", {"methodId": "oauth-personal"}, watch=None)
        log("signed in, plan: " + json.dumps(r.get("_meta", {}).get("antigravity", {}).get("tier", {}).get("name")))
        return 0
    session = s.request("session/new", {"cwd": s.home, "mcpServers": [],
                                        "additionalDirectories": [cwd or s.home]})
    if models:
        for opt in session.get("configOptions", []):
            if opt.get("id") == "model":
                print("\n".join(o["value"] for o in opt["options"]))
        return 0
    sid = session["sessionId"]
    if usage:  # antigravity-acp handles /usage in its own layer: no model call, no quota spent
        s.request("session/prompt", {"sessionId": sid, "prompt": [{"type": "text", "text": "/usage"}]})
        print("".join(s.answer).strip())
        return 0
    if model:
        s.request("session/set_config_option", {"sessionId": sid, "configId": "model", "value": model})
    with open(brief_path) as f:
        brief = f.read()
    if mode != "write":
        brief = READ_GUIDANCE + "\n" + brief
    result = s.request("session/prompt", {"sessionId": sid, "prompt": [{"type": "text", "text": brief}]},
                       watch=STALL)
    log(f"stop: {result.get('stopReason')}")
    code = 0 if result.get("stopReason") == "end_turn" else 3
    # Some server failures arrive as turn text with end_turn rather than a JSON-RPC
    # error. Match the server's terminal diagnostic at the start, not a quoted error
    # inside an otherwise valid review. Keep the diagnostic in out_path for inspection.
    # A quota or capacity diagnostic counts whatever the stop reason: on 9 Dec 2026 the
    # server ended an out-of-quota turn with "refusal", which read as Gemini refusing the brief.
    answer = "".join(s.answer).strip()
    if re.match(r"(No capacity available|Quota exceeded|You have exhausted|RESOURCE_EXHAUSTED|Usage Limit Reached)", answer):
        log("agent error: " + answer[:500])
        code = 4
    # It can come after some streamed text too, with or without a line break before it
    # ("Checking the diff.Agent execution error: ..."), and 1.5.2 also ends a turn this way
    # when its connection can't be rebuilt or the plan's usage runs out. Judge by the last
    # one: a real failure ends the turn, so no code block (a review quoting it) comes after.
    found = list(re.finditer(r"Agent execution error: Harness process exited unexpectedly|received model response error: doRequest: error sending request:|Agent connection was lost and could not be re-established|Usage Limit Reached\s+You have reached your current quota", answer))
    crash = found[-1] if found else None
    if code != 4 and crash and crash.group().startswith("Usage Limit") and "```" not in answer[crash.start():]:
        log("agent error: " + answer[crash.start():][:500])
        code = 4
    elif code == 0 and crash and "```" not in answer[crash.start():]:
        log("agent execution failed: " + answer[:500])
        code = AGENT_FAILED
    return code


def stop(sig, _frame):
    """timeout(1) ends a seat at LIMIT with SIGTERM, and seats.zsh sends one when the run
    script is stopped. The servers run in sessions of their own, out of reach of timeout's
    signal to its group, so kill them here first, then exit through finally so the answer so
    far is saved and the temp folders go. Later signals are ignored, so they can't cut that
    cleanup short."""
    for s in STOP_SIGNALS:
        signal.signal(s, signal.SIG_IGN)
    for sess in sessions:
        if sess.proc and sess.proc.returncode is None:
            try:
                os.killpg(sess.proc.pid, signal.SIGKILL)
            except OSError:
                pass
    stop_state["code"] = 124 if sig == signal.SIGTERM else 128 + sig
    if not stop_state["starting"]:  # else Session() exits once the new server's handle is stored
        sys.exit(stop_state["code"])


for sig in STOP_SIGNALS:
    signal.signal(sig, stop)
code = 1
try:
    for attempt in (1, 2):
        try:
            code = run(Session())
            break
        except Stalled as e:
            code = STALLED
            # A write job isn't replayed: its first try may already have changed files.
            if attempt == 2 or mode == "write":
                log(f"stalled{' again' if attempt == 2 else ''}: {e}. Giving up (exit {STALLED}, STALLED).")
                break
            if LIMIT and LIMIT - (time.monotonic() - START) < e.window + 60:
                log(f"stalled: {e}. Not enough of LIMIT left for a retry. Giving up (exit {STALLED}, STALLED).")
                break
            log(f"stalled: {e}. Retrying once from a fresh server.")
            sessions[-1].close()
except SystemExit as e:
    if isinstance(e.code, int):
        code = e.code
    else:
        log(str(e))
        code = 1
finally:
    for sig in STOP_SIGNALS:  # don't let a late signal skip cleanup
        signal.signal(sig, signal.SIG_IGN)
    try:
        for sess in sessions:  # first, so no reader is still adding to the answer
            sess.close()
    finally:
        if out_path and sessions:
            with open(out_path, "w") as f:
                f.write("".join(sessions[-1].answer))
sys.exit(code)
