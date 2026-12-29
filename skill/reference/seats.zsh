# Run delegate jobs through the claude, codex, grok and opencode CLIs, and Google's ACP server. Source this from a
# zsh script, set RUN and DIR, start seats, then call seats_wait. See cli.md.
#
# Every flag here was tested on 2 Nov 2026 by asking the model to write a file, run a
# shell command and call a connector. Change one only after testing it the same way:
# the obvious flags fail open (see the notes on each seat).
#
#   RUN       absolute run folder, holds brief-<name>.md, and gets out-<name>.md,
#             err-<name>.log and status (gemini_seat adds cost-<name>.txt and wait-<name>.log)
#   DIR       absolute folder the job works in: a scratch folder or a worktree
#   RESEARCH  set to 1 to add web search and fetch to every seat's lock (Codex has the web anyway)
#   WRITE     set to 1 to drop the locks, in a worktree or scratch folder only
#   LIMIT     seconds before a seat is killed, default 900
#
# Read-only seats use utility QoS: taskpolicy -b can starve their startup and network I/O
# (23 Nov 2026: an unauthenticated HTTPS probe took 7.3 s versus 0.35 s at utility, before
# counting delayed process startup). Write seats keep -b, inherited by anything they
# start, because a Codex reviewer ran xcodebuild at full priority on 5 Nov 2026.
#
# When the script ends or gets TERM, INT or HUP, every seat it started stops too, with
# everything under it (see _seats_stop). Sourcing this sets those traps in a script, so set
# your own after the source line only if you call _seats_stop from them.

# A thread's environment carries its own login and session (CLAUDE_CONFIG_DIR,
# CLAUDE_EFFORT and more), so a child claude would bill the thread's account without this.
# Don't use env -i: wiping everything breaks Codex's ChatGPT login.
_seats_dir=${${(%):-%x}:A:h}
_seat_clean() { env $(env | awk -F= '/^(CLAUDE|ANTHROPIC)/ {printf "-u %s ", $1}') "$@"; }
_seat_priority() {
  if [[ -n $WRITE ]]; then print -l -- -b; else print -l -- -c utility; fi
}

# On 23 Nov 2026 a run script stopped from outside (Claude Code's TaskStop signals the
# script's process group) left its agy seat running for an hour under launchd, server and
# all: timeout(1) puts itself in a process group of its own, so a signal to the script's
# group never reaches it, and the seat's subshell died with the script. So each seat's
# subshell outlives a signal (trap : below), and when the script ends or is signalled this
# sends TERM to every process under it (the seats save what they have and clean up), then
# KILL to whatever is left after 3 seconds. The tree is walked again while it waits, as a
# seat stopped mid-start still goes on to start its timeout. The hooks only go in when
# sourced by a script, so an interactive shell that sources this for agy_login doesn't exit
# on Ctrl-C. Anything else the script started goes too.
zmodload -F zsh/system p:sysparams
zmodload -F zsh/datetime p:EPOCHREALTIME
_seats_pid=$sysparams[pid]  # not $$, which stays the parent's pid inside ( )
_seats_stop() {
  emulate -L zsh  # whatever the script set, ERR_EXIT included, doesn't apply in here
  (( sysparams[pid] == _seats_pid )) || return 0  # not in a seat's subshell
  local all=() kids new end=$(( EPOCHREALTIME + 3 ))
  while true; do
    kids=($(pgrep -P $_seats_pid)) new=()
    while (( $#kids )); do new+=($kids); kids=($(pgrep -P ${(j:,:)kids})); done
    new=(${new:|all})
    all+=($new)
    (( $#all )) || return 0
    (( $#new )) && kill -TERM $new 2>/dev/null
    ps -o stat= -p ${(j:,:)all} 2>/dev/null | grep -qv '^ *Z' || return 0
    # by the clock, not a count: on a loaded Mac each pass can take a second
    (( EPOCHREALTIME < end )) || break
    sleep 0.2
  done
  kill -KILL $all 2>/dev/null
  return 0
}
if [[ ! -o interactive ]]; then
  # zshexit runs at exit even if the script sets its own EXIT trap or sourced this from a
  # function, where an EXIT trap would fire as the function returns. ERR_EXIT skips zshexit,
  # so that exit gets the EXIT trap, or from a function ZERR, which fires where it would.
  zshexit_functions=(${zshexit_functions:#_seats_stop} _seats_stop)
  if [[ $zsh_eval_context == *shfunc* ]]; then
    trap '[[ -o err_exit ]] && _seats_stop' ZERR
  else
    trap _seats_stop EXIT
  fi
  trap '_seats_stop; exit 129' HUP
  trap '_seats_stop; exit 130' INT
  trap '_seats_stop; exit 143' TERM
fi

# claude_seat <name> <account> <model> <effort>
# account: a login folder name (claude-1, claude-2, claude-3, claude-4). "main" (~/.claude,
# the old claude-main) has been signed out since 16 Nov 2026; it still works if signed in
# again, and must leave CLAUDE_CONFIG_DIR unset (setting it, even to ~/.claude, picks a
# different keychain login). The login folders still live
# under "Token Stats/Accounts" though Token Stats itself was retired on 9 Nov 2026.
# --allowedTools doesn't lock anything: Mike's permission mode is auto, so writes and shell
# still ran. --tools removes the tools, and --strict-mcp-config removes Gmail, Notion and
# the rest, which --tools leaves in place.
claude_seat() {
  local name=$1 account=$2 model=$3 effort=$4 cfg=() lock=() priority=($(_seat_priority)) dir="$HOME/.claude"
  if [[ $account != main ]]; then
    dir="$HOME/Library/Application Support/Token Stats/Accounts/$account"
    cfg=("CLAUDE_CONFIG_DIR=$dir")
  fi
  if [[ -z $WRITE ]]; then
    lock=(--tools "Read,Glob,Grep${RESEARCH:+,WebSearch,WebFetch}")
  fi
  (
    trap : TERM INT HUP
    unsetopt err_exit  # a script's ERR_EXIT would skip the status line when the CLI fails
    # The login's year-long token, which Threadbear's own threads run on. Since
    # 16 Dec 2026 the runner keeps it in <home>/secrets/claude-year-<key>.json,
    # key = sha256("<realpath>:<ino>") of the login folder (getYearTokenPath in
    # threadbear's runner/src/year-token.ts), or "<realpath>:<dev>:<ino>" from a
    # runner before 30 Dec 2026; older runners left it in the login folder as
    # threadbear-token.json. Without it the CLI falls back to its
    # Keychain sign-in, which is usually signed out, and the seat fails NOLOGIN.
    # Like the runner's readYearToken: regular files only (a FIFO would block the
    # open), and the newer madeAt wins when an older app renewed the legacy copy.
    # Exit 3: a token file exists but this thread can't read it (the runner's
    # sandbox keeps secrets/ from threads without Full access).
    local tok="" tokrc=0
    tok=$(/usr/bin/python3 -I -c 'import hashlib, json, os, re, stat, sys, unicodedata
d, home = sys.argv[1], sys.argv[2]
files = []
try:
  r = os.path.realpath(d); st = os.stat(r)
  n = unicodedata.normalize("NFC", r)
  for k in ("%s:%d" % (n, st.st_ino), "%s:%d:%d" % (n, st.st_dev, st.st_ino)):
    files.append(os.path.join(home, "secrets", "claude-year-%s.json" % hashlib.sha256(k.encode()).hexdigest()))
except Exception:
  pass
files.append(os.path.join(d, "threadbear-token.json"))
best, denied = None, False
for f in files:
  try:
    if not stat.S_ISREG(os.lstat(f).st_mode):
      continue
    fd = os.open(f, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd) as fh:
      o = json.load(fh)
  except PermissionError:
    denied = True
    continue
  except Exception:
    continue
  t = o.get("token", "") if isinstance(o, dict) else ""
  m = o.get("madeAt", "") if isinstance(o, dict) else ""
  if isinstance(t, str) and re.match(r"^sk-ant-oat01-[A-Za-z0-9_-]{40,}$", t):
    m = m if isinstance(m, str) else ""
    if best is None or m > best[0]:
      best = (m, t)
if best:
  sys.stdout.write(best[1])
elif denied:
  sys.exit(3)' "$dir" "${THREADBEAR_HOME:-$HOME/Library/Application Support/Threadbear}" 2>/dev/null) || tokrc=$?
    [[ -n $tok ]] && cfg+=("CLAUDE_CODE_OAUTH_TOKEN=$tok")
    cd "$DIR" && _seat_clean $cfg taskpolicy $priority timeout ${LIMIT:-900} claude -p --model "$model" --effort "$effort" \
      $lock --strict-mcp-config --no-session-persistence \
      < "$RUN/brief-$name.md" > "$RUN/out-$name.md" 2> "$RUN/err-$name.log"
    local rc=$?
    [[ $tokrc == 3 ]] && print -r -- "delegate: this thread can't read Threadbear's secrets/ folder (no Full access), so $account's year-long token wasn't used. Run Opus as a built-in sub-agent instead." >> "$RUN/err-$name.log"
    echo "$name exit $rc" >> "$RUN/status"
  ) &
}

# codex_seat <name> <model> <effort> [account]
# account: optional login folder name (e.g. codex-1 for Convex's OpenAI Codex login,
# under "Token Stats/Accounts" or "Threadbear/accounts"), or "main"/omitted for ~/.codex.
# -s read-only stops writes but not shell: Codex reads files by running commands, so
# commands still run inside a sandbox that blocks writes and some binaries (ps), and a
# reviewer can still start a build (xcodebuild, 5 Nov 2026). --disable shell_tool
# --disable unified_exec does stop shell, but then it can't read files either (tested
# 5 Nov), so the brief tells reviewers not to build. Utility QoS keeps read-only jobs
# below interactive work without starving their network I/O; write jobs keep -b.
# Read-only doesn't stop connectors either, and -c 'mcp_servers={}' doesn't remove them.
# --ignore-user-config drops config.toml's servers (the login still works), and the two
# --disable flags drop the app and plugin ones.
# A global Codex install can come out with the launcher but no binary: on 20 Nov 2026
# `npm install -g @openai/codex@latest` ran a second before that release's
# codex-darwin-arm64 was published, npm skipped the optional package silently, and every
# seat died at once ("Missing optional dependency"). So check it starts, say how to fix
# it, and use Threadbear's own copy (checked before it's activated) until it's fixed.
_codex_bin() {
  if codex --version >/dev/null 2>&1; then print codex; return; fi
  local tb="$HOME/Library/Application Support/Threadbear/tools/codex/current/node_modules/.bin/codex"
  # Since Codex 0.172.0 (1 Dec 2026) Threadbear installs it without the .bin link.
  [[ -x $tb ]] || tb="${tb%/.bin/codex}/@openai/codex-darwin-arm64/vendor/aarch64-apple-darwin/bin/codex"
  print -u2 "delegate: the codex on PATH ($(command -v codex || echo none)) doesn't start: $(codex --version 2>&1 | grep -m1 -v '^ *at ')"
  print -u2 "  Fix: npm install -g @openai/codex@latest, then check codex --version."
  "$tb" --version >/dev/null 2>&1 || return 1
  print -u2 "  Using Threadbear's copy until then."
  print -r -- "$tb"
}

codex_seat() {
  local name=$1 model=$2 effort=$3 account=${4:-${CODEX_ACCOUNT:-}} sandbox=read-only bin priority=($(_seat_priority)) cfg=(-u CODEX_HOME)
  [[ -n $WRITE ]] && sandbox=workspace-write
  if [[ -n $account && $account != main ]]; then
    local dir="$HOME/Library/Application Support/Token Stats/Accounts/$account"
    [[ -d $dir ]] || dir="$HOME/Library/Application Support/Threadbear/accounts/$account"
    if [[ ! -d $dir ]]; then
      print -r -- "No Codex login folder named $account." > "$RUN/err-$name.log"
      : > "$RUN/out-$name.md"; echo "$name exit NOACCOUNT" >> "$RUN/status"
      return 0  # the status line reports it; 1 would end a set -e script and its other seats
    fi
    cfg=("CODEX_HOME=$dir")  # set, so a thread's own CODEX_HOME never wins
  fi
  bin=$(_codex_bin 2>>"$RUN/err-$name.log") || { echo "$name exit NOCODEX" >> "$RUN/status"; return; }
  (
    trap : TERM INT HUP
    unsetopt err_exit  # a script's ERR_EXIT would skip the status line when the CLI fails
    env $cfg taskpolicy $priority timeout ${LIMIT:-900} "$bin" exec --ignore-user-config --disable apps --disable plugins \
      -m "$model" -c "model_reasoning_effort=\"$effort\"" -s $sandbox --skip-git-repo-check \
      -C "$DIR" -o "$RUN/out-$name.md" - < "$RUN/brief-$name.md" >> "$RUN/err-$name.log" 2>&1
    echo "$name exit $?" >> "$RUN/status"
  ) &
}

# grok_seat <name> <model> <effort>
# Plain grok writes and runs anything, and --permission-mode plan still runs shell. Only
# --tools locks it, and it fails open: one name it doesn't know leaves every tool available,
# with just a warning on stderr. So the warning is checked after the run. search_tool and
# use_tool are how it reaches connectors, so they go too.
grok_seat() {
  local name=$1 model=$2 effort=$3 lock=() priority=($(_seat_priority))
  if [[ -z $WRITE ]]; then
    lock=(--tools "read_file,grep,list_dir${RESEARCH:+,web_search,web_fetch}" --disallowed-tools use_tool,search_tool)
  fi
  (
    trap : TERM INT HUP
    unsetopt err_exit  # a script's ERR_EXIT would skip the status line when the CLI fails
    taskpolicy $priority timeout ${LIMIT:-900} grok --prompt-file "$RUN/brief-$name.md" -m "$model" --effort "$effort" $lock \
      --cwd "$DIR" > "$RUN/out-$name.md" 2> "$RUN/err-$name.log" < /dev/null
    local code=$?
    # grok 1.0.97: "names no tool" for one unknown name, "name no tool" for several. In
    # --tools every other tool stays; in --disallowed-tools the connectors stay. Either way
    # the lock didn't hold.
    [[ -z $WRITE ]] && grep -qE 'names? no tool' "$RUN/err-$name.log" && code=UNLOCKED
    echo "$name exit $code" >> "$RUN/status"
  ) &
}

# opencode_seat <name> <model> <effort>
# OpenCode bills Mike's OpenCode Zen balance (opencode.ai/console), not a subscription, and
# reaches other labs' models through it: opencode/gpt-6.2-sol, opencode/grok-4.7, Gemini.
# The lock is the permission config: "*" deny with read, grep, glob and list allowed. Denied
# tools aren't offered to the model at all, and a control run without it wrote a file and ran
# shell (tested 17 Nov 2026). The two DISABLE flags drop a project opencode.json and Claude
# Code's skills and MCP servers. Reading outside DIR is denied too. effort is the variant
# (low, high, max).
# OpenCode 2 (17 Nov 2026) changed three things the lock rests on. `run` talks to a shared
# background server (`opencode service`) by default and takes that server's config, not
# this one's: with a permissive server up, a deny-all run still wrote a file. --standalone
# gives it a private server, where the lock held. --pure, --variant and --dir are gone: the
# plugins rule turns Mike's plugins off and OpenCode's own (`opencode.*`) back on, the
# variant goes on the model as model#variant, and the job runs from DIR. 1 ignores the rule.
# 2 also imports a plugin (running its top-level code) before that rule applies, and starts
# the user's MCP servers, so it gets an empty OPENCODE_CONFIG_DIR of its own, which replaces
# ~/.config/opencode there (1 adds it as an extra, empty folder). 2 reads
# OPENCODE_CONFIG_PROJECT_DISABLE before the older name, so both are set, and OPENCODE_CONFIG
# (one more file, read even with the project off) is blanked, which reads as unset.
# OpenCode 1 imports a folder's .opencode/plugins/*.js whatever it's told (1.19.5, 17 Nov
# 2026), so a locked seat on 1 refuses a DIR with plugins up the tree.
# The brief goes after --: every brief starts "- Working directory:", and without it 2.4.2
# reads the brief as a cluster of short flags and prints its help (1 Dec 2026).
# OPENCODE_BIN: another OpenCode to try (tests).
opencode_seat() {
  local name=$1 model=$2 effort=$3 oc=${OPENCODE_BIN:-~/.opencode/bin/opencode} run=() priority=($(_seat_priority))
  local cfg='{"permission":{"*":"deny","read":"allow","grep":"allow","glob":"allow","list":"allow"RESEARCH_TOOLS},"mcp":{},"plugins":["-*","opencode.*"]}'
  cfg=${cfg/RESEARCH_TOOLS/${RESEARCH:+,\"webfetch\":\"allow\",\"websearch\":\"allow\"}}
  [[ -n $WRITE ]] && cfg='{"mcp":{},"plugins":["-*","opencode.*"]}'
  [[ -n $_oc_provider ]] && cfg="${cfg%\}},\"provider\":$_oc_provider}"
  if [[ $("$oc" --version 2>/dev/null) =~ '(^|[[:space:]])v?([0-9]+)\.' && $match[2] -ge 2 ]]; then
    run=(run --standalone -m "$model#$effort")
  else
    run=(run -m "$model" --variant "$effort" --dir "$DIR")
    local d=${DIR:A} p
    while [[ -z $WRITE ]]; do
      for p in $d/.opencode/plugin $d/.opencode/plugins; do
        if [[ -d $p && -n $(ls -A "$p" 2>/dev/null) ]]; then
          print -r -- "OpenCode 1 would run the plugins in $p before the read-only lock applies. Update it (opencode upgrade --major) or use another seat." > "$RUN/err-$name.log"
          : > "$RUN/out-$name.md"; echo "$name exit REFUSED" >> "$RUN/status"
          return 1
        fi
      done
      [[ $d == / ]] && break
      d=${d:h}
    done
  fi
  (
    trap : TERM INT HUP
    unsetopt err_exit  # a script's ERR_EXIT would skip the status line when the CLI fails
    local empty; empty=$(mktemp -d "${TMPDIR:-/tmp}/delegate-opencode-config.XXXXXX") || exit 1
    cd "$DIR" && env OPENCODE_PURE=1 OPENCODE_DISABLE_PROJECT_CONFIG=1 OPENCODE_CONFIG_PROJECT_DISABLE=1 OPENCODE_CONFIG_DIR="$empty" OPENCODE_CONFIG= \
      OPENCODE_DISABLE_CLAUDE_CODE=1 OPENCODE_CONFIG_CONTENT="$cfg" \
      taskpolicy $priority timeout ${LIMIT:-900} "$oc" $run -- \
      "$(< "$RUN/brief-$name.md")" < /dev/null > "$RUN/out-$name.md" 2> "$RUN/err-$name.log"
    local code=$?
    rm -rf "$empty"
    echo "$name exit $code" >> "$RUN/status"
  ) &
}

# gemini_seat <name> <model> <effort>
# Google's models on Convex's "internal coding tools" Gemini API key (from Gautam Gupta,
# 27 Nov 2026), through OpenCode with opencode_seat's lock. Used for Convex reviews and as
# Threadbear's fallback; agy_seat (below, Mike's personal Google AI Ultra plan) is the default
# for Threadbear and other personal repos. model is a Gemini API name such as gemini-4-neon. The brief gets the reading budget
# below appended, and the run's cost lands in
# cost-<name>.txt. The key only reaches OpenCode through the environment of this seat's own
# subshell.
# Tier 1 allows 2M input tokens a minute, and a review that reads a lot of files resends a
# big context every turn, so it hits that a few minutes in. OpenCode treats Google's 429 for
# it as a hard quota error and stops (19 Nov 2026), so OpenCode talks to Google through
# gemini-wait.py, which waits out per-minute 429s and passes everything else on. Its log is
# wait-<name>.log.
gemini_seat() {
  local name=$1 model=$2 effort=$3 key=~/.config/gemini/api-key
  # The reading budget below is appended to the brief, so a misnamed brief would otherwise
  # become a paid call on the budget alone that reports ok.
  if [[ ! -s $RUN/brief-$name.md ]]; then
    print -r -- "No brief at $RUN/brief-$name.md." > "$RUN/err-$name.log"
    : > "$RUN/out-$name.md"; echo "$name exit NOBRIEF" >> "$RUN/status"
    return 0  # the status line reports it; 1 would end a set -e script and its other seats
  fi
  if [[ ! -s $key ]]; then
    print -r -- "No Gemini key at $key." > "$RUN/err-$name.log"
    : > "$RUN/out-$name.md"; echo "$name exit NOKEY" >> "$RUN/status"
    return 1
  fi
  (
    trap : TERM INT HUP
    unsetopt err_exit  # a script's ERR_EXIT would skip the status line when the CLI fails
    local portf=$RUN/.wait-port-$name i
    rm -f "$portf"
    /usr/bin/python3 -I $_seats_dir/gemini-wait.py "$portf" "$RUN/wait-$name.log" &
    local proxy=$!
    for i in {1..50}; do [[ -s $portf ]] && break; sleep 0.1; done
    if [[ ! -s $portf ]]; then
      print -r -- "gemini-wait.py didn't start." > "$RUN/err-$name.log"
      : > "$RUN/out-$name.md"; echo "$name exit NOPROXY" >> "$RUN/status"
      kill $proxy 2>/dev/null; exit 1
    fi
    [[ -z $GEMINI_ROAM ]] && ! grep -q '^## Reading budget' "$RUN/brief-$name.md" && print -r -- "$_gemini_lean" >> "$RUN/brief-$name.md"
    export GOOGLE_GENERATIVE_AI_API_KEY=$(tr -d '\n' < $key)
    _oc_provider="{\"google\":{\"options\":{\"baseURL\":\"http://127.0.0.1:$(< $portf)/v1beta\"}}}"
    local since=$(( $(date +%s) * 1000 ))
    # wait returns early when a trap fires, so wait until the seat itself is gone
    if opencode_seat "$name" "google/$model" "$effort"; then
      local seat=$!
      while kill -0 $seat 2>/dev/null; do wait $seat; done
    fi
    kill $proxy 2>/dev/null; rm -f "$portf"
    _gemini_cost "$name" $since "$model"
  ) &
}

# Pay-per-token seats are billed for every token on every step, and an agent re-sends all it
# has read each step. On 19 Nov 2026 Carbon reviews that roamed the repo cost US$1-3 each
# (5-11M tokens) and used half the US$90 monthly cap in two hours. The same Tandem review with
# the diff inline and this budget cost US$1.04 on Neon (US$3.31 roaming) and found the same
# main bugs. GEMINI_ROAM=1 leaves it off for a job that really has to explore.
_gemini_lean='
## Reading budget

Every file you read stays in your context and is billed again on every later step, so work mostly from what this brief gives you (the diff, the code it quotes):
- Read a file outside it only to confirm or rule out a specific suspicion, and only the lines you need (use offsets), never whole large files.
- Aim for about 8 reads or searches in total, then write your answer. Never re-read something you have already seen.'

# Writes OpenCode's own cost estimate for the seat's run to cost-<name>.txt, which seats_wait
# prints. Google's bill can come out higher than this (19 Nov 2026: about US$29 here against
# a cap alert at US$45), so it's a guide, not the bill.
_gemini_cost() {
  local name=$1 since=$2 model=$3 db=~/.local/share/opencode/opencode.db dir=${DIR:A} q="'"
  [[ -r $db ]] || return 0
  # Single quotes doubled for SQL (a "\'" in the replacement would stay a backslash), and only
  # this seat's model, so parallel seats sharing DIR don't count each other's sessions.
  /usr/bin/sqlite3 -readonly "file:$db?mode=ro" \
    "select case when sum(cost) is null then 'no OpenCode session recorded, so no cost estimate' else printf('US\$%.2f, %dk new + %dk cached input, %dk output', sum(cost), coalesce(sum(tokens_input), 0)/1000, coalesce(sum(tokens_cache_read), 0)/1000, sum(coalesce(tokens_output, 0) + coalesce(tokens_reasoning, 0))/1000) end from session_v2 where directory in ('${dir//$q/$q$q}', '${DIR//$q/$q$q}') and time_created >= $since${model:+ and model like '%\"id\":\"${model//$q/$q$q}\"%'}" \
    > "$RUN/cost-$name.txt" 2>/dev/null
}

# agy_seat <name> <model>
# Google's models on Mike's Google AI subscription, the way T3 Code runs them: Google's own
# unmodified antigravity-acp server (the ACP Registry build) driven over ACP by
# agy-acp.py, signed in with Mike's Google account. Google's 30 Nov 2026 terms allow
# calling the harness from other harnesses; never reuse its OAuth token ourselves.
# The lock is ACP's permission flow (see agy-acp.py): only reads and one plain grep, egrep,
# fgrep, ls, cat, head, tail, wc, stat or nl are allowed, search and fetch too with RESEARCH, everything with WRITE. It's signed in from Antigravity's
# own ~/.gemini/antigravity-acp, the login Threadbear's Gemini threads use too (moved there
# from ~/.delegate/agy-home on 20 Nov 2026). Any MCP tool it has is refused by the lock. model is a
# value from the session's model list, e.g. gemini-4-neon (agy_models lists them); empty keeps the default.
# A session that goes quiet (no event from the server for AGY_INIT_STALL seconds during the
# handshake, AGY_STALL once the prompt is sent) is ended and retried once from scratch inside agy-acp.py; a second stall ends the seat as STALLED, and
# so does a first one when LIMIT has no room for a retry or it's a WRITE job.
# Prompt AGY_STALL defaults to 1200s; default LIMIT=900s ends first. Use LIMIT=3600 for
# a large fix review, so silence can end as STALLED instead of the overall limit.
# Pinned to 1.5.2 (2 Dec 2026): it starts sessions, lists models, answers and keeps the
# read-only lock. 1.5.0's session/new never answered on this Mac (19 Nov 2026).
# Not signed in: agy_login, see cli.md.
AGY_VERSION=1.5.2
_agy_env() {
  local bin=~/.delegate/agy-acp/$AGY_VERSION home=~/.gemini
  mkdir -p -m 700 $home/antigravity-acp/tmp
  env -u GEMINI_API_KEY -u GOOGLE_API_KEY -u GOOGLE_GENERATIVE_AI_API_KEY -u GOOGLE_APPLICATION_CREDENTIALS \
    GEMINI_HOME=$home AGY_ACP_FORCE_FILE_STORAGE=1 PYTHONUNBUFFERED=1 TMPDIR=$home/antigravity-acp/tmp \
    ANTIGRAVITY_HARNESS_PATH=$bin/localharness_external "$@"
}

# agy_install: downloads the pinned server from Google into a staging folder, checks both
# binaries are intact and signed by Google (team EQHXZ8M8AV), then moves it into place, so
# a half-finished install is never used. An existing install is checked the same way and
# replaced if it fails.
_agy_signed() { codesign --verify --strict -R='anchor apple generic and certificate leaf[subject.OU] = "EQHXZ8M8AV"' "$1" 2>/dev/null; }
agy_install() {
  local bin=~/.delegate/agy-acp/$AGY_VERSION stage
  _agy_signed $bin/agy_acp_server.par && _agy_signed $bin/localharness_external && return 0
  mkdir -p ~/.delegate/agy-acp && stage=$(mktemp -d ~/.delegate/agy-acp/.stage.XXXXXX) || return 1
  if curl -fsSL -o $stage/agy.zip \
      https://dl.google.com/agy-extensions/releases/macos/agy-acp-server-$AGY_VERSION-darwin-arm64.zip \
    && unzip -oq $stage/agy.zip -d $stage/out \
    && _agy_signed $stage/out/agy_acp_server.par && _agy_signed $stage/out/localharness_external; then
    rm -rf $bin && mv $stage/out $bin && rm -rf $stage
  else
    print -r -- "agy_install: download failed or a binary isn't intact and signed by Google."
    rm -rf $stage; return 1
  fi
}

# agy_models: lists the models Mike's plan offers.
agy_models() {
  _agy_env BROWSER=/usr/bin/false timeout 120 /usr/bin/python3 -I $_seats_dir/agy-acp.py \
    ~/.delegate/agy-acp/$AGY_VERSION/agy_acp_server.par models
}

# agy_usage: how much of Mike's Google plan is left (Gemini models' weekly and 5-hour
# windows, plus the Claude/GPT group). The server answers /usage itself, so it costs nothing.
agy_usage() {
  _agy_env BROWSER=/usr/bin/false timeout 120 /usr/bin/python3 -I $_seats_dir/agy-acp.py \
    ~/.delegate/agy-acp/$AGY_VERSION/agy_acp_server.par usage
}

# agy_login: prints a Google sign-in link and waits 5 minutes for it to be used.
agy_login() {
  agy_install || return 1
  _agy_env BROWSER="/bin/echo %s" timeout 300 /usr/bin/python3 -I $_seats_dir/agy-acp.py \
    ~/.delegate/agy-acp/$AGY_VERSION/agy_acp_server.par login
}
agy_seat() {
  local name=$1 model=$2 bin=~/.delegate/agy-acp/$AGY_VERSION mode=ro home=~/.gemini priority=($(_seat_priority))
  [[ -n $RESEARCH ]] && mode=research
  [[ -n $WRITE ]] && mode=write
  if ! _agy_signed $bin/agy_acp_server.par || ! _agy_signed $bin/localharness_external \
     || [[ ! -s $home/antigravity-acp/acp_token.json ]]; then
    print -r -- "antigravity-acp $AGY_VERSION isn't installed (intact and signed by Google) or signed in (see cli.md)." > "$RUN/err-$name.log"
    : > "$RUN/out-$name.md"; echo "$name exit NOLOGIN" >> "$RUN/status"
    return 1
  fi
  (
    trap : TERM INT HUP
    unsetopt err_exit  # a script's ERR_EXIT would skip the status line when the CLI fails
    _agy_env BROWSER=/usr/bin/false AGY_LIMIT=${LIMIT:-900} ${AGY_STALL:+AGY_STALL=$AGY_STALL} ${AGY_INIT_STALL:+AGY_INIT_STALL=$AGY_INIT_STALL} taskpolicy $priority timeout ${LIMIT:-900} /usr/bin/python3 -I $_seats_dir/agy-acp.py $bin/agy_acp_server.par \
      "$DIR" "$RUN/brief-$name.md" "$RUN/out-$name.md" "$model" $mode 2> "$RUN/err-$name.log"
    local code=$?
    [[ $code == 5 ]] && code=STALLED
    # The plan's weekly quota is out: the same brief goes to Convex's Gemini key instead
    # (Mike, 10 Dec 2026: "you can use the convex neon plan while that one is out"), which
    # writes the status line itself. Not for a write job. AGY_NO_FALLBACK=1 turns it off.
    if [[ $code == 4 && -z $WRITE && -z $AGY_NO_FALLBACK ]] && _agy_quota_out "$name"; then
      cp "$RUN/err-$name.log" "$RUN/err-$name-agy.log"
      print -r -- "Antigravity plan's quota is out, so this ran on Convex's Gemini key (gemini_seat)" > "$RUN/fallback-$name.txt"
      if gemini_seat "$name" "${model:-gemini-4-neon}" high; then
        local seat=$!
        while kill -0 $seat 2>/dev/null; do wait $seat; done
      fi
      exit 0
    fi
    echo "$name exit $code" >> "$RUN/status"
  ) &
}
# Whether an agy_seat's error log says the plan's quota ran out (agy-acp.py's "agent error:" line).
_agy_quota_out() {
  grep -qE '^agent error: (Usage Limit Reached|Quota exceeded|You have exhausted|RESOURCE_EXHAUSTED)' "$RUN/err-$1.log" 2>/dev/null
}

# Waits for every seat, then prints how each went. A CLI can exit 0 with no answer, so a
# seat only counts as ok with a non-empty answer. 124 means it hit LIMIT, STALLED that an
# agy_seat went quiet (twice, or once in a WRITE job or with no room in LIMIT to retry). A Gemini API key
# over its monthly spend cap answers 403 "Spend cap breached" on every call (19 Nov 2026),
# which only Mike can lift, so that one is named rather than left in the log. So is an
# agy_seat that ran out of the plan's quota (exit 4 with agy-acp.py's "agent error:" line). Only for
# gemini_seat (gemini-wait.py always opens wait-<name>.log): Codex copies the brief into its log, so a
# brief that quotes the error made a Codex failure read as a spend cap (2 Dec 2026).
seats_wait() {
  wait
  # The whole of status is read before anything is printed. On 15 Dec 2026 a run script was
  # started with its output going to $RUN/status, so this read what it printed back as more
  # seats, forever (736 MB in five minutes). Warn after the read: stderr may go there too.
  local line name code lines=(${(f)"$(<"$RUN/status")"})
  [[ /dev/fd/1 -ef $RUN/status ]] && print -ru2 -- "seats_wait: this script's output is going to $RUN/status, the seats' own file; send it to another file instead, e.g. $RUN/wait.log"
  for line in "${lines[@]}"; do
    name=${line%% *}; code=${line##* }
    if [[ $code == 0 && -s $RUN/out-$name.md ]]; then echo "ok      $name${$(cat $RUN/fallback-$name.txt 2>/dev/null):+ ($(< $RUN/fallback-$name.txt))}"
    elif [[ $code == STALLED ]]; then echo "FAILED  $name (stalled: the agent went quiet, see the stalled: lines in err-$name.log; carry on without it)"
    elif [[ $code == 4 ]] && _agy_quota_out "$name"; then echo "FAILED  $name (Antigravity plan's quota ran out, not a refusal, and this seat doesn't fall back by itself: agy_usage shows when it resets; gemini_seat $name gemini-4-neon high runs it on Convex's key)"
    elif [[ -e $RUN/wait-$name.log ]] && grep -qi 'spend cap breached' "$RUN/err-$name.log" 2>/dev/null; then echo "FAILED  $name (Gemini API spend cap hit, tell Mike; agy_seat meanwhile for Threadbear, never for Convex work)"
    else echo "FAILED  $name (exit $code, see err-$name.log)"; fi
    [[ -s $RUN/cost-$name.txt ]] && echo "        cost $(< $RUN/cost-$name.txt)"
  done
  return 0
}
