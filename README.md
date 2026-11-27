# forkflow

Small git helpers for **forked service repos**: `upstream` (the org), `origin` (your fork), and named coworker
remotes (`mohit`, `nishchay`, …). They cover the steps **before** you run [`git sync`](https://github.com/maaroofunbxd/gland#pre-push-and-git-sync) and push
([gland](https://github.com/maaroofunbxd/gland) provides `git sync` and the pre-push hook that keeps your branch on
the upstream primary).

- **`forkflow forks`** — list every fork on GitHub (discovery only). Download **only who you choose**:
  `forkflow track mohit nishchay` (writes `.forkflow`), then `forkflow forks --sync` or `forkflow fetch`.
  One-off: `forkflow forks --sync mohit`. Everything: `forkflow forks --sync --all`.
- **`forkflow forks`** — fork owners on GitHub (`--local` = remotes in this clone; `--pick`).
- **`forkflow branches REMOTE`** — branch names on that remote only (`--pick` = number or exact name; does **not** check out).
- **`forkflow borrow`** — one command: create or reuse `borrow-<remote>-<branch>` from `upstream/<primary>` and copy their paths.
- **`forkflow take`** — same thing when you want more paths later (`borrow` and `take` are equivalent).
- **`forkflow pr`** — thin `gh pr create` on the upstream repo after you have pushed to `origin`.

Nothing here pushes by itself except what `gh` does when opening a PR.

## Install

```bash
uv tool install "forkflow @ git+https://github.com/maaroofunbxd/forkflow"   # tag v0.1.0 when released
# or: pip install git+https://github.com/maaroofunbxd/forkflow@v0.1.0
```

Puts `forkflow` and `forkflow-git-dir` on PATH. Python 3.9+, git, bash; `forkflow pr` needs [GitHub CLI](https://cli.github.com/) (`gh`).

## Recipe

```bash
forkflow forks                    # everyone on GitHub (no download)
forkflow track mohit nishchay     # who you care about (.forkflow in the repo)
forkflow forks --sync             # download tracked forks only
forkflow forks --sync mohit       # one fork now (prefix ok if unique)
forkflow fetch                    # sync tracked, then upstream / origin / other remotes
forkflow forks
forkflow branches mohit-kollipara-unbxd         # remote name = GitHub login after sync
forkflow borrow mohit-kollipara-unbxd/sims_failure 'app/algos/*'
forkflow borrow mohit/sims_failure src/other.py      # more files (or: forkflow take …)
# review, test, commit (or: forkflow take … --commit -m "…")
git sync                                         # from gland — when upstream moved, not on every take
git push -u origin HEAD                        # or --force-with-lease if git sync says so
forkflow pr -t "Take foo from mohit" -b "Borrowed src/foo.py from mohit/feat."
```

## forkflow fetch

Same primary detection as gland's `git sync`: `upstream` / `dev.local` | `main` | `master`, unless
`GIT_PRIMARY_BRANCH` or `GIT_PRIMARY_REMOTE` are set.

## forkflow borrow / take

```bash
forkflow borrow [--dry-run] [--commit -m MSG] [-b NAME] <remote>/<branch> <path> [<path>…]
```

One command: creates or reuses `borrow-<remote>-<branch>` from `upstream/<primary>`, copies paths from their branch.
Run again for more paths (`borrow` and `take` are the same). Does **not** rebase — run **`git sync`** before push when
upstream moved. Shell globs: quote `*`; `dir/*` = whole subtree.

## forkflow pr

```bash
forkflow pr -t TITLE [-b BODY | -F FILE] [--draft]
```

`--repo` from the `upstream` URL, `--base` the primary branch, `--head` `<origin owner>:<current branch>`.
Refuses if `gh` is missing, there is no `upstream`, or `origin/<branch>` does not match HEAD. Run `forkflow fetch`
and `git sync` first.

Tests: `tests/test_fork.py`.