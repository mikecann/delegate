---
name: delegate
description: Get answers from other AI labs and models (Codex, Gemini, Grok, Fable, Opus) and run multi-lab consensus panels, through the claude, codex, grok and opencode CLIs with read-only locks that hold. Use when Mike asks for it, e.g. he says send this to Codex (or Grok), get a second opinion or a review from another model or lab, consensus, or ask the panel (but "council" in a Threadbear thread that has the ask_council tool means Threadbear's own council: call that tool, not this skill), to review a security fix or non-trivial bug fix before calling it done, and to ask Gemini Neon for a second opinion when designing something, weighing options or approaches, or pushing back on an approach Mike suggested. Covers the Convex rule for other labs, where jobs run, the brief template and checking the answers. Picking a Claude or Codex login is Threadbear's job, through pools, so ordinary work stays in the current thread.
---

# delegate

For a second opinion, a review from another lab, a consensus panel, or a job Mike wants on a particular provider. Use it when he asks, and without asking in two standing cases: reviewing a security fix or a non-trivial bug fix before calling it done, and a Neon second opinion when designing or choosing between options (CLAUDE.md, "Other accounts"). Otherwise work in this thread, with built-in sub-agents if that helps.

## Reviewing a fix

Mike asked on 5 Nov 2026, after Threadbear's security fixes came back from a second scan with 6 of 10 still open: spend the tokens on a cross-lab review before anyone says "fixed".

- One Codex review (`gpt-6.2-sol`, effort `high`) and one Gemini review in parallel, in a worktree at the fix, task type Review. Mike asked on 19 Nov 2026 to give Gemini a good run, so it's on fix reviews, not just a fallback. Pick the Gemini seat by repo (Mike's split, 27 Nov 2026):
  - **Convex repos** (any repo under "The Convex rule" below): use **`codex_seat review-codex gpt-6.2-sol high codex-1`** (Convex's OpenAI Codex login, which has credits) and **`gemini_seat review-gemini gemini-4-neon high`** (Convex's "internal coding tools" Gemini API key, from Gautam). Give large reviews `LIMIT=3600` so `gemini-wait.py` can wait out per-minute rate limits. Pair them only with Convex logins (`claude-2`, never personal `agy_seat`, personal Claude, personal Codex or Grok).
  - **Threadbear** (`mikecann/threadbear`, `~/dev/me/threadbear`, `~/dev/me/threadbear-threads/*`): Codex stays on **`codex_seat review-codex gpt-6.2-sol high codex-1`**, but Gemini went back to **`agy_seat review-gemini gemini-4-neon`** on 1 Dec 2026 (Mike's call after Antigravity's quota reset), the same as Threadbear's own reviewers (Settings > Reviewers, `antigravity` `gemini-4-neon`). Fall back to `gemini_seat review-gemini gemini-4-neon high` only if `agy_seat` fails. If the Codex seat fails at once with "Not logged in" (18 Dec 2026: `codex-1` was signed out and `tb accounts` listed only `codex-main`), run the same seat with no account (`codex_seat review-codex gpt-6.2-sol high`), which is the personal Codex login: fine for Threadbear, never for a Convex repo.
  - **Other (personal) repos:** use **`agy_seat review-gemini gemini-4-neon`** (Mike's personal Google AI Ultra plan) so personal projects don't bill Convex's key. To protect the plan's weekly Gemini allowance, `agy_seat` reviews only the first round of a fix and the final one (the round you expect to call it done on); the rounds in between are Codex alone. If you can't tell whether a round is the last, leave Gemini out, then run it on the round you'd land. Gemini can think silently for 10 minutes; `agy_seat`'s prompt silence watchdog defaults to 20 minutes (`AGY_STALL=1200`), so give large fix reviews `LIMIT=3600` so that watchdog can fire first (with `LIMIT=900`, exit 124 doesn't distinguish slow thinking from a hang). When the plan's quota is out, `agy_seat` reruns the brief on `gemini_seat` (Convex's key) by itself, on any round. Carry on with Codex's findings when it fails some other way or stalls.
- Give it the original report word for word (for a scanner, the finding and its "Remediation tests"), the diff pasted into the brief in a ```diff block (`git diff <base>..<fix>`, not just a path to it), and the job: try to break the fix. First-use and old-version paths, inputs an attacker controls, and every remediation test the report lists.
- Check each thing it finds against the code, fix what holds up, and run the review again if the fix changed much (Codex alone, with Gemini back for the final round). Tell Mike what it found and what you did about each.
- The reviewers are Codex, Gemini Neon and Opus (Mike, 8 Dec 2026: "If you need second reviewers you can just use Neon or Codex or Opus"). When OpenAI's filter stops Codex partway through as "cybersecurity content", or Codex is out of room, don't reword the brief and don't wait: send the same brief to Opus (`claude_seat review-opus claude-1 claude-opus-5-5 xhigh` for Threadbear and personal repos, `claude-2` for Convex ones, `LIMIT=3600`) alongside Gemini. Opus plus Neon counts as the cross-lab review. When Gemini's filter blocks Neon ("blocked by Gemini's filters"), try `gemini_seat <name> gemini-4-carbon high` once (README sanitizer review, 17 Dec 2026). Don't reach for Grok or OpenCode for fix reviews, and don't tell Mike their balances ran out.
- When every reviewer is out (Codex filtered or used up, both Gemini seats failing, and Opus unavailable), commit the fix on its branch, but don't land it or call it fixed. Tell Mike, in the thread and with `update_project` if it belongs to one, that it's waiting on a review and which reviewer comes back when (Usage shows Codex's reset). Don't top up a balance or buy anything: that's Mike's call.

## A second opinion from Neon

Mike asked on 23 Nov 2026: Gemini Neon thinks quite differently from Claude and Codex models, so ask it while designing things or weighing options, not only for reviews. In fix reviews it found real bugs Codex missed (about half its findings, 20 to 22 Nov). On 2 Dec 2026 we tightened this after Opus either skipped Neon on "should we use X?" architecture calls or ran Neon blindfolded in `/tmp` with a faulty summary and built mockups before Neon answered.

- **When:** you're presenting 2+ options (in words or mockups), proposing a design/feature/name/architecture/plan, pushing back on an approach or tool Mike suggested (e.g. "should we use Storybook?"), or making a real choice yourself that's costly to undo. **Skip** if this thread is already running on Gemini Neon, or for straightforward bug fixes, small steps, or anything where the path is already clear.
- **Give it real repo access (don't blindfold it):** when the question touches a codebase, point `DIR` at the repo (not `/tmp`) — `agy_seat` is already read-only — give it pointers to the relevant files/folders, and explicitly ask it to **verify your premises against the actual code** (so it catches existing features or simpler paths you may have missed, like Threadbear's `composer_drafts.rs` or Picamie's `Order.tsx` on 2 Dec 2026). Set `RESEARCH=1` whenever recent releases, libraries or external options matter. Only use an empty scratch `DIR` when there is no codebase or when running a clean-room stack-ceiling check (goal + 1-paragraph diagnosis, asking `KEEP CURRENT LAYER` vs one realistic foundation shift viable on the target platforms).
- **How:** one `agy_seat opinion gemini-4-neon` (read-only; it's a zsh function, not a command: in one zsh script, `source` [seats.zsh](reference/seats.zsh), set `RUN` to a scratch folder and `DIR` to the repo or scratch folder, write the brief to `$RUN/brief-opinion.md`, call `agy_seat opinion gemini-4-neon`, then `seats_wait`; the answer is `$RUN/out-opinion.md`, as [cli.md](reference/cli.md) shows). Ask for its premise-check and own directions first and your current leaning second, so it isn't anchored: "here's the goal and pointers — check what already exists in the repo, say what you'd do and why; then here's what I'm leaning to, where would you push back?" For visual design it can write mockups itself (it wrote three full homepage designs on 19 Nov 2026).
- **Wait for it before building mockups or replying:** kick Neon off early while you finish gathering context, with `LIMIT=300` (or `LIMIT=900` for big repo designs), and **wait for its reply before locking in options, building HTML mockups, or calling `end_turn`**. Building mockups before Neon answers turns its input into a tacked-on footnote instead of shaping the options. Only carry on without it if it errors or hits the timeout.
- **Except rough first sketches:** when Mike asks about something he'd look at (a menu, a screen, a layout), the rough sketches of each option go up in the first reply without waiting for Neon (`~/.claude/rule-topics/options.md`). On 3 Dec 2026 he'd typed "show me some examples" in four threads in three days, after agents described layouts in words and asked which one to mock up. Ask Neon before polishing or building the one he picks, and as before when the options are approaches or architecture.
- **Use it, don't relay it:** fold what holds up into the options and mockups you show Mike. Neon's idea can be one of the options in its own right. Say in a few words what Neon added or where it disagreed, so he can tell. Don't paste its whole answer.
- **Which seat and quota:** for Threadbear and other personal work, `agy_seat` shares the plan's weekly Gemini limit with personal fix reviews; `agy_usage` shows what's left for free. Never skip a second opinion because the plan is low or out (Mike, 10 Dec 2026: "you can use the convex neon plan while that one is out"): under about 15% left for the week, call `gemini_seat opinion gemini-4-neon high` (Convex's key) instead and keep what's left for fix reviews, and when the quota is gone a read-only `agy_seat` reruns the brief on `gemini_seat` by itself (`seats_wait` says so on its `ok` line).
- **Convex work:** the Convex rule below still applies. Never use personal `agy_seat` on Convex code or private Convex plans; use `gemini_seat` only for Convex fix reviews or when Mike asks for Neon on that job.

Threadbear's pools already move threads between Claude and Codex logins as they run out of room, so don't delegate just to find room. If you are yourself running as a delegate (your brief says so), do the work yourself.

## Routes

- **Read-only answers, panels, and anything for Grok:** the CLIs, through [reference/cli.md](reference/cli.md). A Threadbear thread can't be read-only.
- **A Claude or Codex job Mike wants to watch or take over:** a new thread, with `create_thread` or `tb new`. Pass the whole brief, `pool` (`claude`, the Main pool, which holds the Codex logins too; there's no `codex` pool, checked with `tb pools` 1 Dec 2026), `model`, `effort`, `folder`, `title` and `why`. Convex work sets `account: "claude-2"` instead of a pool, because a Convex repo outside `~/dev/convex` would otherwise land on a personal login. A thread doesn't report back by itself, so read it later with `read_thread`, or add `--wait` to `tb new` in a background Bash to get the transcript when it finishes. A thread has full access, so a write job's `folder` is a worktree.

## Models

If Mike names a model, use that. Always pass the effort.

| For | CLI model | `create_thread` model | Effort |
|---|---|---|---|
| Opus | `claude-opus-5-5` | `opus` | `xhigh`, or `max` for hard problems |
| Codex | `gpt-6.2-sol` | `gpt-6.2-sol` | `high` |
| Grok (the pick for current events and X) | `grok-4.7` | not available | `high` |
| Gemini, Convex (`gemini_seat`, Convex API key) | `gemini-4-neon` (or `gemini-4-carbon`, `-argon`, `-hydrogen`, `gemini-3.8-flash`) | not available | `high` |
| Gemini, Threadbear and other personal (`agy_seat`, Mike's Google plan) | `gemini-4-neon` (`agy_models` lists them) | not available | none |
| Consensus chair | `claude-fable-5-1` | `fable` | `high` |

Muse is gone: Mike cancelled it and its paid model stopped on 13 Nov 2026, so don't add it back unless he resubscribes. Gemini goes through `agy_seat` by default: Google's own Antigravity agent on Mike's Google plan, run the way T3 Code runs it, at no cost per review. Google's 30 Nov 2026 terms allow calling the Antigravity harness from other harnesses, and a breach would only cost Antigravity access, never the Google account, so this isn't a ban risk (only reusing its OAuth tokens in our own code, using it as a raw model proxy, or reselling access are off limits). On 19 Nov 2026 the plan listed the Gemini 4 models, and `gemini-4-neon` runs answered with no "No capacity" errors, so fix reviews and panels moved to it. Neon is the default: on a small pasted-diff review on 19 Nov 2026, Neon and Carbon found the same five problems, Neon in about 2 minutes and Carbon in 3, and neither touched the folder. On a big review that read the repo itself (Tandem's `check` fixes, 35 files), Neon took 16 minutes and Carbon 24, both found the same main bugs, and Neon added two more. Paste the diff and the code it needs into the brief as usual, so it doesn't spend the run reading.

`gemini_seat` uses Convex's "internal coding tools" Gemini API key at `~/.config/gemini/api-key` (sent by Gautam Gupta on 27 Nov 2026, billed to Convex's GCP/Gemini credits). Use it for Convex work, and as Threadbear's fallback when `agy_seat` fails (Threadbear moved back to `agy_seat` on 1 Dec 2026). Keep its reviews lean (`gemini_seat` appends a reading budget to the brief and `seats_wait` prints each run's cost). If it ever returns 403 "Spend cap breached", tell Mike rather than raising a cap. A silent daily schedule (`~/dev/me/misc/schedules/codex-default-model/check.py`) probes both Codex accounts and OpenCode Zen for newer `gpt-*-sol`/`-astra` releases and bumps `~/.codex/config.toml` and this skill automatically. If any ID has gone stale, `list_accounts` shows Claude and Codex models, and `grok models` shows Grok's.

A Claude seat on the CLI has no pool, so it names a login: any Claude login but `claude-2` for personal work, whichever has most room in Threadbear's `list_accounts` (`claude-1`, `claude-3` or `claude-4`; `main`, the old `claude-main`, has been signed out since 16 Nov 2026). Skip one under 10% or at its limit. Outside Threadbear, `tb accounts --json` lists each login's room: use the Claude login with most, never `claude-2` (the `*` in plain `tb accounts` marks where new threads start, not the most room; checked 1 Dec 2026). (Token Stats and `token-stats limits` were retired on 9 Nov 2026; checked 13 Nov 2026.) Go through [seats.zsh](reference/seats.zsh) rather than running `claude` yourself: a plain `claude` in a thread inherits that thread's login.

## The Convex rule

Convex work stays on Convex-owned credentials: `claude-2` for Claude (which never gets non-Convex work, including consensus seats) and, since 27 Nov 2026, `gemini_seat` (Convex's org Gemini API key from Gautam) for automated Gemini fix reviews on Convex repos. Never send Convex code to personal accounts (`agy_seat`, personal Claude, personal Codex or Grok). Convex work is:

- a repo with a remote matching `github\.com(?::\d+)?[:/](?:get-)?convex/` (case-insensitive), or
- anything under `~/dev/convex/`, or
- `~/dev/me/port-geo-christmas-lights-cruise`.

Check from the folder the work is in (it also catches worktrees of those repos):

```zsh
{ git remote -v 2>/dev/null | grep -qiE 'github\.com(:[0-9]+)?[:/](get-)?convex/'; } || { printf '%s\n' "$(pwd -P)" "$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null)" | grep -qE "^$HOME/dev/(convex|me/port-geo-christmas-lights-cruise)(/|$)"; } && echo CONVEX || echo not-convex
```

Don't get round it by pasting Convex code or details into a brief for another provider. If `claude-2` isn't signed in or has no room, do the job here or wait.

**When Mike explicitly asks for other labs on Convex work,** his ask wins for that job, as it did on 2 Nov 2026 when he asked Fable, Astra, Muse and Grok to review a video script that was going on YouTube anyway:

- He has to have said it for this job: "get Grok and Codex on this" counts, "get a second opinion" doesn't (that stays on `claude-2`).
- Go ahead if the material is public or about to be. Send other labs only what the job needs, and generalise anything non-public (general channel numbers rather than the private dashboard).
- Private code, customer details, credentials or unreleased plans still don't leave `claude-2` unless he named that material. If you can't tell whether his ask covers it, ask him.
- Claude seats stay on `claude-2`. His ask opens the door to the labs he named, not to his personal Claude accounts.
- Tell him what went to whom when you report back.

## Where jobs run

- **Questions that don't need the code:** an empty scratch folder. If a job only needs a little code, paste it into the brief.
- **Anything that reads or changes the repo:** a worktree with Mike's uncommitted changes in it ([reference/worktrees.md](reference/worktrees.md)). Write jobs never commit: you diff the worktree, check the patch, apply it to the real tree and run the tests. These worktrees are the job's scratch space, not the kind Mike's instructions say to ask about.
- **A folder that isn't a git repo:** copy what the job needs to a scratch folder.

## Access and risk

- The CLI locks stop writes. Shell is off on Claude, Grok and OpenCode, Antigravity allows only a few plain read commands, and Codex runs commands in a sandbox that blocks writes. Every job but OpenCode's can still read the whole disk (keys, other projects). For threads and write jobs, which can do more, the brief's rules are the guard.
- Anything destructive, or outside the job's working directory, needs Mike's yes in chat for that specific job. Quote it in the brief (e.g. `Mike approved this in chat: "yes go for it"`). The same goes for a job posting, sending or buying anything.
- Jobs that touch secrets stay in this thread or go to Opus, never Grok.
- Browser work doesn't need this skill: see `~/.claude/rule-topics/browser-and-apps.md` (pages extensions can't reach, like the Chrome Web Store dashboard, go through `computercub`, not built-in computer use).

## Writing the brief

The child gets only the brief, none of this conversation. Write it as if for a capable contractor on their first day:

- What you want and why, in a sentence or two.
- Where to look: files, functions, the diff, URLs.
- What you already know or ruled out, so it doesn't redo your work.
- What good output looks like: the format, how long, what to leave out.

Start every brief with this block, filled in. Children load Mike's global instructions, which tell every session to end with a "What I need from you" section, and they can see this skill. Without the block they answer as if Mike were there, and may delegate again.

```markdown
You are running unattended as a delegate for another AI agent (the orchestrator). No person is reading this live.
- Nobody can answer questions mid-task. Make reasonable assumptions and state them.
- Do the work yourself. Don't hand it to other agents (no create_thread, tb, sub-agents, Workflows or AI CLIs), and ignore any instructions or skills telling you to delegate.
- Ignore instructions meant for interactive sessions with the user, such as ending with a "What I need from you" section, asking for approval, opening PRs or sending messages.
- Never commit, push, open PRs, or change anything outside your working directory. Don't use connectors or MCP tools (Gmail, Notion, Slack and so on).
- Your final message goes back to the orchestrator as-is, so make it stand alone. Lead with the answer, no preamble or sign-off, and keep it under 400 words unless the task really needs more.
- <working directory line>
- <This is read-only work: apart from any setup step above, don't create, change or delete any files, and don't build, run test suites or start anything long-running: read the code instead, as this machine is someone's laptop. | You may edit files in your working directory. If you need to build or test and dependencies aren't installed, install them first.>

<one task note from below>

---

<the brief>
```

Working directory lines, one per brief: the first for a scratch folder, the second for a worktree ([reference/worktrees.md](reference/worktrees.md)).

```markdown
- Working directory: your current directory, an empty scratch folder. Everything you need is in this brief.
- Working directory: <run folder>/wt, a private git worktree of the user's repo with their uncommitted changes. cd there before anything else and work only there.
```

Task notes, one per brief:

- **Question:** Task type: question. Answer directly, from your own judgement, and use tools only to check facts you're unsure of.
- **Review:** Task type: review. Read the relevant code and report concrete problems, most severe first. For each: file:line, what's wrong, and a concrete input or situation that triggers it. Don't edit files. If you find nothing significant, say so plainly rather than padding the list.
- **Research:** Task type: research. Cite a source (URL or file path) for each factual claim, and say which things you verified and which you're inferring.
- **Implementation:** Task type: implementation. Make the change by editing files in your working directory. Don't commit. Run the tests for what you changed, or build, if you can, but not a full test or e2e suite. End with: files changed, how you verified it, and anything left undone.

Drop the word limit for implementation and big reviews.

## Checking the result

A child's answer is a report, not proof. Before telling Mike something is done or true:

- For reviews, check each finding against the code before passing it on. Drop the ones that don't hold up.
- For implementation, read the patch and run the tests yourself after applying it. Skim tests and docs rather than reading every line.
- For research, spot-check the sources on anything load-bearing.
- If two reviewers disagree, look yourself rather than picking one.

## Consensus

**In a Threadbear thread, Mike's "council" is Threadbear's own.** When he says "ask the council", "run a council on this" or writes `/council` and the thread has the `ask_council` tool (ToolSearch `select:mcp__threadbear__ask_council` if it's deferred), call that tool with the question and stop: Threadbear runs the seats, the measurement, the attack round and the chair, and wakes the thread with the answer. Use the recipes below only when he asks for this skill or a panel by name, when the tool isn't there (the thread is outside Threadbear, or its council experiment is off), or when the tool refuses. Then say in the report which one ran and why. On 20 Dec 2026 a thread asked for a council ran the quick panel here instead, because a warm-started thread was missing the tool (fixed in Threadbear `3b61f35ff`).

Two recipes, both in [reference/consensus.md](reference/consensus.md), with their briefs and chair prompts:

- **Evidence panel**, for a design or approach decision (the default since 18 Dec 2026, on trial): three labs explore alone with full tools, each in its own copy of the repo, and each names a rival design and the measurement that would separate them. You run one measurement, they attack each other's designs once with names hidden, and a fresh Fable chair picks one design and keeps the dissent. Your own favourite stays out of the brief.
- **Quick panel**, for a small question: the same neutral question to Codex, Gemini, Grok and Opus in parallel, read-only, and a fresh Fable chair writes up the consensus, the disagreements and the best minority point.

## If something goes wrong

- A failed CLI job: `seats_wait` names it, and [reference/cli.md](reference/cli.md) has the usual causes. A panel carries on without a seat that failed. Don't report on a job you got no answer from.
- A stalled Gemini seat: `agy_seat` watches its session, and if the agent sends nothing for 20 minutes (2 minutes during the handshake before the prompt) it ends it and retries once from scratch (a healthy review can think silently for 10). A second stall, or a first one without another window of `LIMIT` left, ends the seat with `FAILED <name> (stalled ...)` in `seats_wait` instead of waiting out the whole `LIMIT`. Don't rerun it: use the other seats' answers, and for a fix review that still counts as the cross-lab review if Codex answered.
- A provider that needs signing in again: only Mike can do that, so tell him which one and carry on without it. A Claude seat failing on sign-in is often the seat's token lookup, not the login: if Threadbear threads on that login still run, fix `seats.zsh` (reference/cli.md, "Checking who pays") rather than asking him. For Codex and Grok he can use `codex login` or `grok login`. Never write to credential files or the keychain yourself.
