# savepoint

[한국어](README.md) | **English**

A Claude Code skill that saves "what you originally set out to do and where you are now" in a session, and makes you recall it yourself when you come back.

When you work with Claude for a long time, one question leads to another until you drift away from the original goal, and it's easy to skip past terms Claude used that you never really understood.
`savepoint` saves your train of thought to a single file before you step away. When you return, it doesn't show you the summary right away. It first asks you to recall the original goal and where you left off.

## What gets saved

`/savepoint save` reads the session conversation and condenses it into the five sections below, in 60 lines or fewer.

1. **Original goal**: the first question of the session, verbatim. If the goal changed along the way, that question is also kept verbatim.
2. **Branch map**: each question is one step. Each step records who raised that direction (you or Claude) and whether the result was verified by actually running it. Where the same problem was attempted in two ways, the map splits into branches.
3. **Drift check**: one sentence on how what you're doing now connects to the original goal.
4. **Skipped terms**: up to 5 terms that Claude used but you never did, and that influenced a decision. Each comes with a check question.
5. **Next action**: one thing to do right away, plus any decision you need to make.

```markdown
## 2. Branch map
S1 [user] Find out why the order list API is slow → Claude suggests 3 possible causes → (not verified)
S2 [Claude] Add logging for query count and execution time → 101 queries for 100 orders (verified)
S3 [user] Can't we just add a cache? → ran two versions: cache vs. index
  └ Fork: hide the slow query behind a cache, or fix the query itself
     ├ Branch A: add index / in progress / 3s → 1.2s  ◀ you are here
     └ Branch B: add cache / paused / first request still takes 3s
```

## Commands

| Command | When to use | What it does |
|---|---|---|
| `/savepoint` or `/savepoint save` | Before lunch, end of day, the weekend | Saves the condensed file and shows the next action. |
| `/savepoint resume` | Right after you come back | First asks you for the original goal and where you left off, then compares your answer with the saved file. |
| `/savepoint branch [file name]` | To start a new direction from a saved context | Shows only the original goal, the last position, and open decisions, then asks for the new branch. |
| `/savepoint quiz` | To review only the skipped terms | Asks the check questions from the saved file one at a time. |
| `/savepoint summary` | When writing a work log | Turns the work flow into a single line like `A -> B -> C`. Does not save a file. |
| `/savepoint graph [YYYY-MM-DD]` | To look back on a day | Renders all sessions of that day as an HTML page similar to the VS Code Source Control Graph and opens it in your browser. |

`summary` example:

```
Order list API takes 3s -> added logging to time queries -> got an import error while adding logs -> each order triggers a separate query -> considered a cache, decided to try an index first -> down to 1.2s. Still slower than the target.
```

### The graph view

![The graph view showing a day's 7 sessions with their steps and current positions](images/screen.png)

- Draws each session's steps and branches as lines. Click a step to see the original question, what was done, the result, and skipped terms.
- **Resume session**: copies the `claude --resume <id>` command.
- **Fork session**: copies the `claude --resume <id> --fork-session "/savepoint branch --fork <id>"` command. This leaves the original session untouched and starts a different branch in a new session that copies the conversation.
- **Delete session**: copies the command that runs `scripts/delete_session.py`. This script **actually deletes** the Claude Code session log (the jsonl under `~/.claude/projects/`), the prompt history, and that session's saved files. It lists what will be deleted first and only deletes after you type `y`.

## Installation

Requirements:

- [Claude Code](https://claude.com/claude-code)
- Python 3.10 or later (used only by `graph` and session deletion; standard library only, so no `pip install` needed)

Clone directly into your skills folder:

```bash
# macOS / Linux / Git Bash
git clone https://github.com/whattheyeb/savepoint ~/.claude/skills/savepoint
```

```powershell
# Windows PowerShell
git clone https://github.com/whattheyeb/savepoint "$env:USERPROFILE\.claude\skills\savepoint"
```

Restart Claude Code and type `/savepoint`. The skill has `disable-model-invocation: true`, so Claude never calls it on its own; it runs only when you type it.

## File locations

| Path | Contents |
|---|---|
| `~/.claude/savepoint/<YYYY-MM-DD-HHMM>_<project folder name>.md` | Files saved by `save` |
| `~/.claude/savepoint/graph/<date>_extract.json` | Questions that `graph` extracted from session logs |
| `~/.claude/savepoint/graph/<date>.json`, `<date>.html` | Data and page for the `graph` view |

All files stay on your machine and are never sent anywhere.

## Project structure

```
savepoint/
├── SKILL.md                    # Skill instructions that Claude reads
├── scripts/
│   ├── extract_sessions.py     # Extracts a day's session logs, one entry per question
│   ├── build_viewer.py         # Validates the graph JSON and builds the HTML
│   └── delete_session.py       # Deletes the logs of a single session
└── viewer/
    └── template.html           # Template for the graph view
```

## Notes

- The instructions (`SKILL.md`) and the output are in Korean.
- Tested only on Windows 11. The scripts were written with macOS/Linux in mind but have not been run there.
- If `~/.claude/CLAUDE.md` contains writing rules for responses, the saved files follow those rules too.
- `graph` works by reading Claude Code's session log format (`~/.claude/projects/*.jsonl`). If Claude Code changes that format, `graph` may stop working.
