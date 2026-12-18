# Consensus

Two recipes. Use the **evidence panel** for a design or approach decision: three labs explore alone with full tools, one measurement separates their designs, they attack each other's designs once, and a fresh chair picks one. Use the **quick panel** (one round and a chair, a few minutes) for a small question.

Agreement isn't proof, since the models share training data: a test or the code beats a vote. A four-lab panel designed the evidence panel on 18 Dec 2026 and agreed with what Mike's own archive-search run showed: the measurement changes minds, the talking mostly doesn't. Mike is trialling it by hand before it goes into Threadbear.

## Evidence panel

About 20 to 30 minutes. Everything goes in one run folder (`RUN`, [cli.md](cli.md)).

### Seats

- **Three labs, same brief, no assigned stances and no devil's advocate:** Opus (`claude-opus-5-5`, `xhigh`) on a personal Claude login with room, Codex (`gpt-6.3-astra` or `gpt-6.2-sol`, `high`) and Gemini Neon (`agy_seat`). Grok (`grok-4.7`) swaps in when one is out (a `WRITE` Gemini seat doesn't fall back by itself when the plan's quota is gone).
- **Full tools, each seat in a folder of its own:** `WRITE=1`, with `DIR` set before each seat line. For a question about a repo, each seat gets its own copy of it as it is now: `zsh ~/.claude/skills/delegate/reference/panel-snapshot.sh <repo> "$RUN/snap-<seat>"` (about a second for Threadbear; uncommitted and untracked files come too, ignored ones like `node_modules` don't; no remote, its own git folder). Otherwise an empty `$RUN/scratch-<seat>`.
- **Fresh eyes:** a fourth, cheap seat (Grok or Sonnet), read-only in an empty folder, that sees only the goal and a one-paragraph diagnosis. Always run it.
- **Chair:** a fresh Fable seat (`claude-fable-5-1`, `high`), read-only, that never answered and isn't you. It runs twice: to pick the measurement, and for the verdict.
- **Convex folders:** only `claude-2` (SKILL.md, "The Convex rule"), so the seats are Fable, Opus and Sonnet on it, with a fresh Opus chair. Say in the report that it wasn't three labs.

### Steps

1. **Brief.** Goal, fixed constraints, the open question, where to look. Word it neutrally. Your own favourite stays out of it: write that to `$RUN/favourite.md`, and show it to Mike with the result. Each seat's brief is the delegate preamble (SKILL.md; task note: research; no word limit) with the two lines under these steps in place of its working-directory and read-only lines, then the round 1 brief.
2. **Round 1**, one script in the background, `LIMIT=1500`. The fresh-eyes seat starts before `WRITE=1`, so it stays read-only (checked with a fake CLI, 18 Dec 2026):

   ```zsh
   #!/bin/zsh
   RUN=<run folder>; LIMIT=1500
   source ~/.claude/skills/delegate/reference/seats.zsh
   DIR=$RUN/scratch-eyes; grok_seat eyes grok-4.7 high
   WRITE=1
   DIR=$RUN/snap-opus;  claude_seat opus  claude-1 claude-opus-5-5 xhigh
   DIR=$RUN/snap-astra; codex_seat  astra gpt-6.3-astra high
   DIR=$RUN/snap-neon;  agy_seat    neon  gemini-4-neon
   DIR=$RUN/snap-solo;  claude_seat solo  claude-3 claude-opus-5-5 xhigh   # the trial, below; another login than opus's if one has room
   seats_wait
   ```

3. **Check the answers are answers**, in every round. `ok` isn't enough: on 18 Dec 2026 a Grok seat exited 0 with two lines of narration. `grep -L '^### Position' "$RUN"/out-{opus,astra,neon}.md` names any without the headings (`'^### Final position'` in round 2). Retry such a seat once, then carry on without it and say the panel ran short. Two seats is the least.
4. **Letter them** in a shuffled order and keep the key (`sort -R`, as in the quick panel). Strip what gives a seat away: narration before the first heading, its tools, its folder path.
5. **Pick the measurement.** Run the chair on the lettered answers with the "measurement" header below. It names the cheapest check that could change the decision and the pass mark, before anything is run.
6. **Run it** yourself, or run a seat's script. Write each result to `$RUN/evidence.md` as `Evidence 1`, `Evidence 2`: what ran (the command), the numbers, what they can't say. Then have the seat whose design the numbers hurt check the script and output, as one short seat (`<seat>-check`). A claim nobody checked, a seat's own experiment included, is marked `unverified`. If nothing can be measured, say so in `evidence.md` and go on.
7. **Round 2**, the same seats as new ones (`opus-r2`), each back in its own folder, `LIMIT=1200`. Each gets every round 1 answer under its letter, told which is its own, plus `evidence.md` and the fresh-eyes answer. Skip this round only when the chair's measurement pick says the evidence leaves no rival standing and no seat raised a point the others didn't (round 1 always names a measurement, so "nobody named one" never happens). Matching headlines are no reason to skip: they matched in round 1 of every run on record, and the changes came after.
8. **Round 3** only if round 2 names a new check that could change the pick: run that check, then ask only the seats it affects. Never more than three rounds.
9. **Verdict.** A new chair seat with the "verdict" header, both rounds under each letter, `evidence.md` and the fresh-eyes answer.
10. **Plan and review.** You write the plan from the verdict, and say where you depart from it. The seat that dissented most reviews the written plan (task note: review).
11. **Report and tidy.** Tell Mike the decision, the evidence that decided it, what's still disputed, who changed position and what changed it, your `favourite.md`, how long it took and any seat that dropped out. For anything a seat built, [worktrees.md](worktrees.md) step 3 gives the diff, with `WT=<its copy>` and `B=$(cat "$WT/.git/panel-base")`. Keep what Mike wants, then `rm -rf "$RUN"/snap-*`.

Never on the M5, whatever the seat's tools: builds of the repo, test suites, simulators, anything with a GUI. Every brief says so:

```markdown
- Working directory: <RUN>/snap-<seat>, your own throwaway copy of the user's repo with their uncommitted changes (or: an empty scratch folder). cd there before anything else and work only there. You may create and edit files in it, and search and read the web.
- This machine is someone's laptop: don't build the repo, run test suites or simulators, or start anything with a GUI or long-running. Small scripts and quick experiments in your folder are fine.
```

### The trial

Until Mike says the trial is over, every evidence panel also:

- runs the `solo` seat alongside round 1: Opus, full tools, its own folder, the round 1 brief with its first paragraph swapped for "You are working alone. Propose a real rival to your own design, name the measurement that would separate them, and run it yourself if you can." Its answer never goes to the panel or the chair, and you don't read it until the verdict is in.
- appends one line to `~/.delegate/panel-trial.md`: date, the question in a few words, the run folder, minutes taken, which seats answered, whether the measurement or round 2 changed the pick, and where the panel's answer and the solo one differ.

After about 10 runs Mike compares the panel and solo answers blind, to see whether the panel beats one model.

### Round 1 brief

```markdown
You are one member of an independent panel. Other panellists are answering the same question separately, and you won't see their answers in this round. Explore it your own way: read the code, research, and run any small experiment that would settle something. Push back on the question's framing if you think it's wrong.

# Question

<goal, fixed constraints, the open question, where to look>

# Answer format

At most 700 words of markdown, with these headings exactly:

### Position
Your answer in two or three lines.
### Design
What you'd build, as short steps or bullets.
### Real rival
The best design that isn't yours, and why someone would pick it.
### Killable claim
The one claim your design rests on that a check could prove wrong.
### The measurement that would separate them
The cheapest check that would choose between your design and the rival, and the result that would change your mind.
### Evidence
What you read, searched or ran, and what it showed. Say which you verified.
### Confidence
low, medium or high.
```

### Fresh-eyes brief

Preamble (read-only, scratch folder, task note: question), then:

```markdown
You have only what is below, on purpose. Don't read any files or search: answer from this alone.

Goal: <the user's goal, one or two lines>
Diagnosis: <one paragraph: the problem and the kind of design being considered, no detail>

Reply `KEEP` if the foundation is sound, or propose one realistic different foundation and its biggest catch. At most 150 words.
```

### Chair header: the measurement

Preamble (read-only, question), this, the question, then the lettered round 1 answers:

```markdown
You are chairing an independent panel. <N> panellists answered the question below alone. Their identities are hidden, so refer to them only by letter. Don't pick a design yet.

Pick the measurement to run before they see each other's answers. At most 200 words, with these headings exactly:
### Measurement
The cheapest check that could change which design wins. Use one a panellist named if it fits.
### Pass mark
The result that favours each design, stated before it's run.
### Shared assumption
Anything all of them rest on that nobody checked. "None" if nothing.
```

### Round 2 brief

```markdown
This is round 2 of an independent panel. Below are the question, every panellist's round 1 answer under a letter (yours is Panellist <letter>), the evidence gathered since, and one fresh-eyes answer from a model that saw only the goal.

Attack the leading design, and your own weakest assumption. Change your position only if a piece of evidence or an argument warrants it, and cite it: an evidence number, or the panellist and the argument. Don't move towards the others just to agree.

At most 500 words, with these headings exactly:
### Final position
### Strongest objection to the leading design
### Weakest point of my own
### What changed
"Nothing", or what changed and the evidence number or argument that changed it.
### One more check
A new check that could still change the pick, or "None".

# Question
# Round 1 answers
## Panellist <letter>
# Evidence
# Fresh eyes
```

### Chair header: the verdict

```markdown
You are chairing an independent panel. <N> panellists answered the question below alone, then answered again after reading each other's answers and the evidence. Their identities are hidden, so refer to them only by letter.

Pick ONE base design. Don't take a vote and don't blend designs: agreement is evidence, not proof, as they share training data. At most 450 words, with these headings exactly:
### Decision
The base design and whose it is, plus any parts worth grafting on from the others.
### Decided by
The evidence numbers and arguments that decide it.
### Dissent not withdrawn
Each objection its holder kept, by letter, and what would prove them right.
### Open questions
Each with the check that would settle it.
### Changes of position
Who moved and what they cited. Flag any change that cited nothing.
### Chair's note
Anything factually wrong, or a blind spot they share. "None" if nothing.
```

## Quick panel

For a small question: each seat answers alone, you letter the answers in a random order, and a fresh chair writes up the consensus, the disagreements and the best minority point.

- **Seats:** Codex (`gpt-6.2-sol`), Gemini (`gemini-4-neon` on `agy_seat`), Grok (`grok-4.7`) and Opus on a personal Claude login with room; Fable or `gpt-6.3-astra` can be a further seat. Chair: a fresh Fable seat. Convex folders: Fable, Opus and Sonnet on `claude-2`, with a fresh Opus chair. Skip any account under 10% room. You need at least two answers.

1. Write the panel brief below under the delegate preamble (read-only, task note: question, or review for code), worded neutrally. If it needs the repo, paste the code in or point `DIR` at a worktree ([worktrees.md](worktrees.md)).
2. Pick one panellist at random for the devil's-advocate line, and write each seat's brief to `brief-<seat>.md`. Keep the seats in an array (in zsh, `printf '%s\n' $SEATS` doesn't split a string):

   ```zsh
   seats=(codex gemini grok opus)
   devil=${seats[RANDOM % $#seats + 1]}; echo "$devil"
   ```

3. Run every seat from one script in the background (`DIR=$RUN/scratch`, then `codex_seat codex gpt-6.2-sol high`, `agy_seat gemini gemini-4-neon`, `grok_seat grok grok-4.7 high`, `claude_seat opus claude-1 claude-opus-5-5 xhigh`, `seats_wait`).
4. Drop failed or empty answers. Shuffle and letter the rest, and keep the key:

   ```zsh
   answered=(codex gemini grok opus)
   printf '%s\n' $answered | sort -R | awk '{print substr("ABCDEFGHIJ", NR, 1), $1}' | tee "$RUN/key"
   ```

5. Write `brief-chair.md`: the preamble, the chair header below, then each answer under `## Panellist <letter>`, with anything that gives a seat away stripped. Run it as one more seat in a new script: `claude_seat chair claude-1 claude-fable-5-1 high`.
6. Map the letters back when you report to Mike, and remove any worktree. If the chair fails, weigh the lettered answers yourself.

### Panel brief

```markdown
You are one member of an independent panel. Other panellists are answering the same question separately, and you won't see their answers. Give your own honest view, and push back on the question's framing if you think it's wrong.

# Question

<the question, with enough context to answer it>

# Answer format

At most 400 words of markdown, with these headings exactly:

### Position
Your answer in one or two lines.
### Reasons
Up to 4 bullets.
### Strongest counter-argument
The best case against your own position.
### Confidence
low, medium or high, and the one thing that would change your mind.
```

**Devil's advocate:** for the one picked, add this after the first paragraph, and tell the chair which letter it was:

> You've been asked to play devil's advocate: make the strongest honest case against the answer you think most people would give. Don't misstate facts to do it.

### Chair header

Fill in N and the consensus threshold (N - 1, at least 2), and add "(Panellist <letter> was asked to play devil's advocate.)".

```markdown
You are chairing an independent panel. <N> panellists answered the question below without seeing each other's answers. Their identities are hidden, so refer to them only by letter.

Your job is to synthesise, not to add another opinion. Be precise about how many panellists support each point. Treat agreement as evidence, not proof: they share a lot of training data, so if they all rest on the same doubtful assumption, say so. If there's no real consensus, say that plainly.

Output at most 350 words of markdown, with these headings exactly:
### Overall answer
One or two lines, with the split (e.g. "use X, 3 of <N>").
### Consensus
Points at least <N - 1> panellists made, each tagged with their letters.
### Disagreements
Where they split, who is on which side, and which side you find stronger and why. One line each. "None" if they agree.
### Strongest minority point
The best point only one panellist made.
### Recommendation
Up to 5 bullets of what to do, drawn from the panel.
### Chair's note
Anything factually wrong in any answer, or a blind spot they share. "None" if nothing.

---

# Question

<the question>

---

# Answers
```
