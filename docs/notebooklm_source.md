# GitMentor (`gitr`) — Complete Project Guide (Plain-English Edition)

## 1. What Is GitMentor, and What Problem Does It Solve?
Imagine you are working on a coding project and Git throws a cryptic error like `! [rejected] non-fast-forward`, or you are about to type a scary command like `git reset --hard` or `git clean -fd`.

Most developers do one of two things:
1. They copy-paste the error into a generic AI chatbot (like ChatGPT). The chatbot cannot see their actual repository—it doesn't know what branch they are on, what files are unsaved, or how far behind they are—so it gives generic advice that can make things worse.
2. They run a destructive command anyway and accidentally wipe out hours of uncommitted work.

**GitMentor (`gitr`)** is an open-source, terminal-first Git safety engine and failure translator. It runs right inside your terminal, inspects your real repository, computes **exact facts** using Git's own internal tools, protects your work with automatic backups, and uses AI **only as an optional translator** to explain those verified facts in plain English.

---

## 2. The Big Architectural Shift: Why Deterministic First, AI Second?
Earlier versions of AI developer tools—and GitMentor's original draft—treated the AI model as the brain that should "guess" what a Git command will do.

**Why that is dangerous:**
Git is 100% deterministic. Given a repository's current state and a command, what files or commits get deleted is a mathematical fact, not an opinion. Asking an AI model to *guess* what `git reset --hard` will delete means the AI can confidently hallucinate—and being wrong on a destructive command destroys real code.

**How GitMentor works now:**
1. **Compute the facts first (100% offline, zero AI):** GitMentor runs Git's own low-level plumbing commands (`git diff`, `git clean -n`, `git rev-list`, `git ls-remote`) to calculate the exact blast radius and match errors against deterministic rules.
2. **Protect before acting:** Before running a risky command, GitMentor verifies nothing changed mid-flight and saves an automatic expiring backup.
3. **Narrate optionally with AI:** Only if you pass `--ai` (or use `gitr explain` / `gitr ask`), GitMentor sends a small, focused summary of those verified facts to an LLM (local like Ollama/LM Studio, or cloud like Gemini, OpenAI, Anthropic, or OpenRouter) to explain them in plain English.

---

## 3. All the New Features (Explained Simply)

### A. Honest Repo Health (`gitr doctor`)
- **Old behavior:** Used a 0–100 "Health Score" that subtracted 5 points whenever you had unsaved/modified files—making normal everyday coding look "unhealthy."
- **New behavior:** Replaced the fake score with a clear **Repository State** (`Clean`, `Modified`, `Attention Needed`, or `Blocked`) and severity counts (`critical`, `high`, `warning`, `info`). Normal uncommitted edits are marked `info` (never penalized), while real blockers like merge conflicts or detached HEAD are highlighted clearly.

### B. Automatic Error Capture & Rule-Backed `gitr why` (`gitr init` + `gitr why`)
- **The problem:** Previously, `gitr why` had no idea what Git command just failed.
- **How it works now:**
  - Run `eval "$(gitr init zsh)"` (or `bash`) once to enable a lightweight shell hook.
  - **Zero slowdown:** When `git` succeeds, Python never even runs. Only when `git` fails (non-zero exit code) does it quietly save the failed command and its error message (`stderr`) to a local state file (`~/.local/state/gitmentor/last_error.json`).
  - When you run `gitr why`, it matches the captured error against **18 canonical Git error rules** (such as non-fast-forward push, detached HEAD, merge conflicts, `index.lock`, divergent branches, SSH permission denied) and combines them with your live branch and sync status to give an instant, offline fix.

### C. Exact Blast-Radius Preview (`gitr simulate`)
- **How it works:** Before running a dangerous command, run `gitr simulate "<command>"` completely offline.
- **6 Destructive Command Families Covered:**
  1. `git reset --hard [target]` — lists exact unstaged/staged files discarded (`irreversible`) and detached commits (`recoverable_via_reflog`).
  2. `git clean -fd / -fdx` — runs `git clean -n` and expands directories to list every untracked/ignored file that will be deleted (`irreversible`).
  3. `git push --force` / `--force-with-lease` — checks the remote and lists exact remote commits that would be overwritten.
  4. `git branch -D <branch>` — lists unmerged commits that would become orphaned.
  5. `git stash drop / clear` — lists affected stash entries and their files.
  6. `git checkout -f / git restore / dirty git switch` — lists modified tracked files that would be overwritten.
- **Proven Soundness:** Validated by 14 real-Git golden-repo tests (`tests/test_safety_golden.py`) asserting `predicted_loss >= actual_loss`—GitMentor never under-reports what a command will destroy.

### D. Safe Execution & One-Command Undo (`gitr run` & `gitr undo`)
- **TOCTOU Protection (Time-of-Check to Time-of-Use):** When `gitr simulate` runs, it computes a SHA-256 **state fingerprint** (`HEAD` commit + staging index + `git status`). When `gitr run "<command>"` is about to execute, it recomputes the fingerprint—if an editor or background process changed a file in between, `gitr run` aborts safely so you never act on stale warnings.
- **Expiring Backups:** Before executing, `gitr run` automatically saves:
  - Your `HEAD` commit (`refs/gitr/backup/<timestamp>-<slug>`)
  - Any tracked/staged edits (`refs/gitr/backup-worktree/<id>`)
  - Any untracked files (`refs/gitr/backup-untracked/<id>`, using a temporary index so your real index is untouched)
- **7-Day Auto-Expiry:** Backups expire after 7 days (`gitr undo --prune`) so they never bloat your repo or block Git's garbage collector (`git gc`) forever.
- **Instant Recovery:** `gitr undo --list` shows backups with their age, and `gitr undo --apply <id>` restores your exact commits, edits, and untracked files.

### E. Smart AI Narration (`gitr explain`, `gitr ask`, `--ai`)
- **Field-Projected Context:** Instead of dumping the entire repository (including noisy internal `packfiles_and_storage` and raw `head_objects`), GitMentor selects only the fields relevant to your intent (`why`, `explain`, `simulate`, or `ask`).
- **Offline Fallback:** `gitr explain "<command>"` works even without an AI provider configured by building a clear explanation from deterministic repo facts.

### F. Agent & MCP Integration (`gitmentor.mcp.tools`)
- Every core command exposes a stable, contract-tested `--json` output (`gitr doctor --json`, `gitr why --json`, `gitr simulate "<cmd>" --json`).
- A strictly read-only Python adapter (`src/gitmentor/mcp/tools.py`) lets external AI coding agents (like Claude Code or Copilot CLI) query exact GitMentor safety facts without risking any destructive mutations.

---

## 4. By the Numbers (Current Verified Baseline)
- **111 passing tests** across 8 test suites (including real-Git golden-repo tests and JSON contract tests).
- **18 built-in Git error rules** for instant offline failure diagnosis.
- **6 destructive Git command families** with verified blast-radius previews.
- **6 supported AI providers** (Ollama, LM Studio, Gemini, OpenAI, Anthropic, OpenRouter) behind one `BaseProvider` interface.
- **7-day default TTL** on automatic safety backup refs.
