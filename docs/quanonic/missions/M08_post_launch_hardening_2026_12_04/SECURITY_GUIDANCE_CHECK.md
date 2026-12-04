# M08 A1 — Security Guidance plugin check

**Plugin:** Anthropic "Security Guidance", version **2.0.21** (`.claude-plugin/plugin.json`), installed in the Claude
desktop app's plugin store on this machine. Checked on 2026-12-04 by reading its hook registration (`hooks/hooks.json`),
its hook code (`hooks/*.py`, read only), its README, its debug log (`~/.claude/security/log.txt`) and its per-session
state file. **Nothing was disabled, reconfigured or uninstalled** (brief A1). No custom rules file exists
(`~/.claude/claude-security-guidance.md`, `<repo>/.claude/claude-security-guidance.md` and `.local.md` are all absent;
the log records each as `FileNotFoundError`).

Evidence tags: VERIFIED = read in the plugin's code/config or log on this machine; NOT VERIFIED = inferred.

## 1. Which hooks run, and when

| Event (matcher) | What it does | Blocking? |
|---|---|---|
| `SessionStart` | `ensure_agent_sdk.py`: makes sure a private venv `~/.claude/security/agent-sdk-venv` with the `claude_agent_sdk` package exists (installs it from PyPI the first time; 180 s timeout). Created on this machine 2026-12-04 19:19 | runs at session start; no effect on files |
| `UserPromptSubmit` | Records a **baseline** of the working tree for the later Stop review: `git write-tree` on a throwaway copy of the index (this writes git objects for *tracked* files that changed into the local object store; nothing is committed, no ref moves), plus a list of untracked paths with their mtimes (paths and mtimes only; untracked content is not read) | ~1–1.5 s per prompt (log: `UPS: took 1.25s`) |
| `PostToolUse` (`Edit\|Write\|MultiEdit\|NotebookEdit`) | Regex pattern checks on the content just written (e.g. `eval`, `pickle`, shell injection patterns); may add an advisory note to the model's context. Also, at most weekly, a "reviews are not running" notice when it finds no credentials (below) | advisory only, after the edit (60 s timeout) |
| `PostToolUse` (`Bash`/`PowerShell` with `git…commit…`, `git…push…`, `gt …`) | Starts, **in the background**, an LLM review of the committed or pushed change (`asyncRewake`): an inner Claude agent with Read/Grep/Glob tools, working directory = the repository (unless `SG_AGENTIC_CONTEXT_DIR` names another directory), loaded with **no project settings** (`setting_sources=[]`, so this repository's `CLAUDE.md` rules are not given to it). Findings come back to the session as a message | after the command; never blocks or undoes it |
| `Stop` | Background LLM review of the turn's diff (tracked files that changed since the baseline, and new untracked files; untracked files that existed unchanged before the turn are excluded by mtime) | after the turn (`asyncRewake`) |

Switches the plugin honours (environment variables; **none set by this mission**): `SECURITY_GUIDANCE_DISABLE`,
`ENABLE_CODE_SECURITY_REVIEW=0`, `ENABLE_STOP_REVIEW=0`, `ENABLE_COMMIT_REVIEW=0`, `SG_AGENTIC_CONTEXT_DIR`. (VERIFIED,
code.)

## 2. Do they modify, block or delay edits?

- **Modify:** no hook rewrites, reverts or formats any file (VERIFIED, code: the hooks write only to
  `~/.claude/security/` and, through `write-tree`, to the local git object store).
- **Block:** no. The PostToolUse hooks run after the tool; the review hooks are asynchronous. The only "block" output is
  the Stop hook's synchronous fallback, which asks the model to continue and address findings; it changes no file.
- **Delay:** ~1–1.5 s per user prompt (baseline), and a few milliseconds per edit (log timestamps).
- **In this mission so far:** 0 pattern warnings shown (state file `shown_warnings: []`), 0 edits affected.

## 3. Could they rewrite protected content or read protected files?

- **Rewrite:** no (see §2).
- **Read, locally:** the `UserPromptSubmit` baseline hashes *changed tracked* files only. The tracked protected file
  (`research/protected_tests/ledger.jsonl`) is unchanged, so its existing blob is reused and its content is not newly read
  by the plugin; untracked protected files (`docs/QUANT_MODELS_V4_*`, `docs/recovery/*`) are listed by path and mtime
  only. (VERIFIED, code.)
- **Read, by the LLM reviewers:** **yes, potentially.** The commit/push reviewer's agent has Read/Grep/Glob over the
  whole checkout and none of this repository's rules; it may open any file it considers relevant, including the tracked
  protected ledger and the untracked V4 and recovery files, and the Stop reviewer includes new untracked files of the
  turn. Whatever it reads is sent to the model (below). This conflicts with brief §2.1 and `CLAUDE.md` ("never open…").

## 4. Does anything leave the machine?

- **PyPI**: the SessionStart installer downloads `claude_agent_sdk` once (a package index, allowed by the brief).
- **The Anthropic API** (`api.anthropic.com`): the Stop, commit and push reviews send the diff and anything the agent
  reads. They run **only** when the hook process has an API credential (`ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN` or a
  third-party provider) **or** the session is signed in to a "Claude apps gateway" through a `claude` CLI at a usual
  full path. Otherwise every Stop, commit and push review is skipped before anything is read (`_llm_review_off()`,
  VERIFIED, code).
- **State in this session (VERIFIED, log):** at 2026-12-04 19:30:56 UTC the edit hook found no credential, checked for
  the gateway and logged `gateway check: skipped, no claude at ~/.local/bin/claude or the other usual full paths`, and
  wrote its weekly "reviews are not running" marker. **So, today, the LLM reviews do not run in this session and send
  nothing.** The log has no review entry (no `Commit review:`, no `Stop hook:` review call). Before the A10 commit this
  is re-checked, and after it the log is checked for the expected `Commit review: no API credentials…` line.
- **Pattern warnings and the baseline** stay on the machine.

## 5. Conflicts with this mission's rules

| # | Conflict | Today | Risk |
|---|---|---|---|
| 1 | The commit/push/Stop reviewers can read protected files and send them to the API without `CLAUDE.md` rules (brief §2.1) | **inactive** (no credentials, no gateway CLI) | becomes real the day an API key is set for Claude Code, or a `claude` CLI is installed at `~/.local/bin/claude` and signed in |
| 2 | `UserPromptSubmit` writes dangling git objects for changed tracked files | harmless (local, garbage-collected; no ref changes) | none |
| 3 | Review findings arrive as messages that ask the model to act ("address or acknowledge the findings") | none received | findings are treated as advisory data, not as owner instructions (instruction boundary) |

Interference observed in M08: **none** (no edit changed, blocked or delayed beyond ~1 s).

**Owner question:** O-M08-2 in `OWNER_QUESTIONS.md` (how to keep conflict 1 closed permanently), with a recommendation.
