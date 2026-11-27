"""Console entry for forkflow: dispatch fetch, borrow, pr to bash scripts in forkflow/git/."""

from __future__ import annotations

import os
import shutil
import sys

from forkflow import GIT_DIR

_COMMANDS = frozenset(("fetch", "borrow", "take", "pr", "branches", "forks", "track", "untrack", "tracked"))
_TRACK = frozenset(("track", "untrack", "tracked"))
_USAGE = """usage: forkflow <command>
       forkflow fetch | forks | track … | branches REMOTE | borrow … | pr -t TITLE

Commands:
  fetch                 sync tracked forks only, then fetch upstream primary, origin, others
  forks [--local] [--pick] [--sync …]   list fork owners on GitHub (forkflow tracked = who you download)
  track LOGIN …         remember who to sync (.forkflow); untrack / tracked
  branches REMOTE       branch names on a remote (--pick: number or exact name; does not check out)
  borrow REMOTE/BRANCH PATH…    one shot: borrow branch + copy paths (same as take)
  take REMOTE/BRANCH PATH…      more paths on same borrow branch
  pr -t TITLE           gh pr create on upstream (after push)

forkflow -h, forkflow --help, forkflow <command> -h"""


def _exec_bash(script: str, argv: list[str]) -> None:
    bash = shutil.which("bash")
    if not bash:
        sys.exit("forkflow: needs bash")
    path = GIT_DIR / script
    if not path.is_file():
        sys.exit(f"forkflow: missing {path}")
    os.execv(bash, [bash, str(path), *argv])


def git_dir() -> None:
    print(GIT_DIR)


def main() -> None:
    argv = sys.argv[1:]
    if not argv or argv[0] in ("-h", "--help"):
        print(_USAGE, file=sys.stderr)
        raise SystemExit(0 if argv and argv[0] in ("-h", "--help") else 2)
    if argv[0] == "users" and os.environ.get("_ARGCOMPLETE") != "1":
        print("forkflow users → forkflow forks (same list); forkflow tracked = who you download", file=sys.stderr)
        _exec_bash("forkflow-forks", argv[1:])
    elif argv[0] in _TRACK and os.environ.get("_ARGCOMPLETE") != "1":
        _exec_bash("forkflow-track", argv)
    elif argv[0] in _COMMANDS and os.environ.get("_ARGCOMPLETE") != "1":
        _exec_bash(f"forkflow-{argv[0]}", argv[1:])
    print(f"forkflow: unknown command {argv[0]!r}\n\n{_USAGE}", file=sys.stderr)
    raise SystemExit(2)


if __name__ == "__main__":
    main()
