"""forkflow fetch / borrow / pr (README.md, "Forks, coworker remotes, PRs"). Throwaway repos: an upstream, a fork
(origin), a coworker remote, and a clone with all three."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT_GIT = ROOT / "src" / "forkflow" / "git"

pytestmark = pytest.mark.skipif(shutil.which("bash") is None or shutil.which("git") is None, reason="needs bash and git")


@pytest.fixture
def repos(tmp_path, monkeypatch):
    gc = tmp_path / "gitconfig"
    gc.write_text("[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(gc))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for var in ("GIT_PRIMARY_BRANCH", "GIT_PRIMARY_REMOTE", "GIT_PUSH_HOOK_SKIP"):
        monkeypatch.delenv(var, raising=False)
    git(tmp_path, "init", "-q", "--bare", "up.git")
    git(tmp_path, "init", "-q", "--bare", "fork.git")
    git(tmp_path, "init", "-q", "--bare", "mohit.git")
    git(tmp_path, "clone", "-q", "up.git", "seed")
    commit(tmp_path / "seed", "A")
    git(tmp_path / "seed", "push", "-q", "origin", "main")
    git(tmp_path, "clone", "-q", "fork.git", "me")
    me = tmp_path / "me"
    git(me, "remote", "add", "upstream", "../up.git")
    git(me, "fetch", "-q", "upstream")
    git(me, "checkout", "-q", "-B", "main", "upstream/main")
    git(me, "push", "-q", "origin", "main")
    git(tmp_path, "clone", "-q", "up.git", "mohit-wt")
    mw = tmp_path / "mohit-wt"
    git(mw, "checkout", "-q", "-b", "feat")
    commit(mw, "a.py", "from mohit\n")
    commit(mw, "b.py", "other\n")
    git(mw, "remote", "add", "fork", "../mohit.git")
    git(mw, "push", "-q", "fork", "feat")
    git(me, "remote", "add", "mohit", "../mohit.git")
    return tmp_path


def git(cwd, *args, check=True):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=check)


def commit(cwd, name, content=None):
    path = Path(cwd) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content if content is not None else name)
    git(cwd, "add", name)
    git(cwd, "commit", "-qm", name)


def run_script(script, cwd, *args, env=None):
    return subprocess.run(["bash", str(KIT_GIT / script), *args], cwd=cwd, capture_output=True, text=True,
                          env=env or os.environ.copy())


def fake_gh(tmp_path):
    """A gh that records its arguments, plus git and bash, and nothing else on PATH."""
    bindir = tmp_path / "bin"
    bindir.mkdir(parents=True)
    args = tmp_path / "gh-args"
    gh = bindir / "gh"
    gh.write_text('#!/bin/sh\nprintf \'%s\\n\' "$@" > "$GH_ARGS"\n')
    gh.chmod(0o755)
    os.symlink(shutil.which("git"), bindir / "git")
    os.symlink(shutil.which("bash"), bindir / "bash")
    env = {**os.environ, "PATH": str(bindir), "GH_ARGS": str(args)}
    return env, args


def fake_gh_forks(tmp_path, rows, mine="t"):
    """gh stub: auth status ok; api …/forks prints tab-separated login, ssh_url, https_url rows."""
    bindir = tmp_path / "bin"
    bindir.mkdir(parents=True)
    body = "\\n".join(rows) + "\\n"
    gh = bindir / "gh"
    gh.write_text(
        f"""#!/bin/sh
case "$*" in
  *auth*status*) exit 0 ;;
  *forks*) printf '%b' '{body}'; exit 0 ;;
esac
echo "unexpected gh $*" >&2
exit 1
"""
    )
    gh.chmod(0o755)
    os.symlink(shutil.which("git"), bindir / "git")
    os.symlink(shutil.which("bash"), bindir / "bash")
    env = {**os.environ, "PATH": str(bindir), "FORKFLOW_TEST_ORIGIN_OWNER": mine}
    return env


def test_github_forks_lists_logins(repos, tmp_path):
    me = repos / "me"
    git(me, "remote", "set-url", "upstream", "https://github.com/unbxd/svc.git")
    git(me, "remote", "set-url", "origin", "https://github.com/t/svc.git")
    env = fake_gh_forks(
        tmp_path / "gh-list",
        ["mohit\\tgit@m/svc.git\\thttps://github.com/mohit/svc.git", "t\\tgit@t/svc.git\\thttps://github.com/t/svc.git"],
        mine="t",
    )
    out = run_script("forkflow-forks", me, env=env)
    assert out.returncode == 0, out.stderr
    assert out.stdout.split() == ["mohit"]


def test_forks_sync_only_named_login_not_every_fork(repos, tmp_path):
    me = repos / "me"
    git(me, "remote", "set-url", "upstream", "https://github.com/unbxd/svc.git")
    git(me, "remote", "set-url", "origin", "https://github.com/t/svc.git")
    buddy = repos / "buddy.git"
    other = repos / "other.git"
    git(repos, "init", "-q", "--bare", "buddy.git")
    git(repos, "init", "-q", "--bare", "other.git")
    buddy_url = f"file://{buddy.resolve()}"
    other_url = f"file://{other.resolve()}"
    rows = [
        f"buddy\\t{buddy_url}\\t{buddy_url}",
        f"other\\t{other_url}\\t{other_url}",
    ]
    env = fake_gh_forks(tmp_path / "gh-pick", rows, mine="t")
    out = run_script("forkflow-forks", me, "--sync", "buddy", env=env)
    assert out.returncode == 0, out.stderr
    assert git(me, "remote", "get-url", "buddy", check=False).returncode == 0
    assert git(me, "remote", "get-url", "other", check=False).returncode != 0


def test_forks_sync_adds_remote_named_by_login(repos, tmp_path):
    me = repos / "me"
    git(me, "remote", "set-url", "upstream", "https://github.com/unbxd/svc.git")
    git(me, "remote", "set-url", "origin", "https://github.com/t/svc.git")
    bare = repos / "buddy.git"
    git(repos, "init", "-q", "--bare", "buddy.git")
    url = f"file://{bare.resolve()}"
    env = fake_gh_forks(tmp_path / "gh-sync", [f"buddy\\t{url}\\t{url}"], mine="t")
    out = run_script("forkflow-forks", me, "--sync", "buddy", env=env)
    assert out.returncode == 0, out.stderr
    assert git(me, "remote", "get-url", "buddy").stdout.strip() == url


def test_fetch_updates_upstream_origin_and_coworker_remotes(repos):
    me = repos / "me"
    commit(repos / "seed", "B")
    git(repos / "seed", "push", "-q", "origin", "main")
    git(repos, "init", "-q", "--bare", "nishchay.git")
    git(me, "remote", "add", "nishchay", "../nishchay.git")
    out = run_script("forkflow-fetch", me, env={**os.environ, "FORKFLOW_SKIP_FORK_SYNC": "1"})
    assert out.returncode == 0, out.stderr
    assert "fetching upstream/main" in out.stderr
    assert "fetching origin" in out.stderr
    assert "fetching mohit" in out.stderr
    assert "fetching nishchay" in out.stderr
    assert git(me, "log", "-1", "--format=%s", "upstream/main").stdout.strip() == "B"
    assert git(me, "log", "-1", "--format=%s", "mohit/feat").stdout.strip() == "b.py"


def test_users_local_lists_configured_coworker_remotes(repos):
    me = repos / "me"
    out = run_script("forkflow-forks", me, "--local")
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "mohit"
    assert "upstream" not in out.stdout
    assert "origin" not in out.stdout


def test_branches_lists_remote_branches(repos):
    me = repos / "me"
    out = run_script("forkflow-branches", me, "mohit")
    assert out.returncode == 0, out.stderr
    assert out.stdout.split() == ["feat"]


def test_borrow_expands_glob_under_directory(repos):
    mw = repos / "mohit-wt"
    commit(mw, "components/deploy/sims/a.py", "a")
    commit(mw, "components/deploy/sims/nested/b.py", "b")
    commit(mw, "components/other/c.py", "c")
    git(mw, "push", "-q", "fork", "feat")
    me = repos / "me"
    git(me, "fetch", "-q", "mohit")
    out = run_script("forkflow-borrow", me, "mohit/feat", "components/deploy/sims/*")
    assert out.returncode == 0, out.stderr
    assert (me / "components/deploy/sims/a.py").read_text() == "a"
    assert (me / "components/deploy/sims/nested/b.py").read_text() == "b"
    assert not (me / "components/other/c.py").exists()


def test_borrow_user_branch_two_words(repos):
    me = repos / "me"
    out = run_script("forkflow-borrow", me, "mohit", "feat", "a.py")
    assert out.returncode == 0, out.stderr
    assert git(me, "branch", "--show-current").stdout.strip() == "borrow-mohit-feat"
    assert (me / "a.py").read_text() == "from mohit\n"


def test_borrow_one_file_stops_before_commit_and_does_not_push(repos):
    me = repos / "me"
    out = run_script("forkflow-borrow", me, "mohit/feat", "a.py")
    assert out.returncode == 0, out.stderr
    assert git(me, "branch", "--show-current").stdout.strip() == "borrow-mohit-feat"
    assert (me / "a.py").read_text() == "from mohit\n"
    assert not (me / "b.py").exists()
    status = git(me, "status", "--porcelain").stdout
    assert "a.py" in status and "b.py" not in status
    assert git(me, "log", "-1", "--format=%s").stdout.strip() == "A"
    assert "borrow-mohit-feat" not in git(repos, "--git-dir=fork.git", "branch").stdout


def test_borrow_starts_from_the_fetched_upstream_primary(repos):
    commit(repos / "seed", "C")
    git(repos / "seed", "push", "-q", "origin", "main")
    me = repos / "me"
    out = run_script("forkflow-borrow", me, "--commit", "-m", "borrow a.py", "mohit/feat", "a.py")
    assert out.returncode == 0, out.stderr
    assert git(me, "log", "--format=%s").stdout.splitlines()[:3] == ["borrow a.py", "C", "A"]


def test_borrow_sanitizes_a_slashed_branch_name(repos):
    mw = repos / "mohit-wt"
    git(mw, "checkout", "-q", "-b", "feature/foo")
    commit(mw, "a.py", "slashed\n")
    git(mw, "push", "-q", "fork", "feature/foo")
    me = repos / "me"
    out = run_script("forkflow-borrow", me, "mohit/feature/foo", "a.py")
    assert out.returncode == 0, out.stderr
    assert git(me, "branch", "--show-current").stdout.strip() == "borrow-mohit-feature-foo"
    assert (me / "a.py").read_text() == "slashed\n"


def test_borrow_commit_records_only_the_given_paths(repos):
    me = repos / "me"
    out = run_script("forkflow-borrow", me, "-b", "take-a", "--commit", "-m", "borrow a.py", "mohit/feat", "a.py")
    assert out.returncode == 0, out.stderr
    assert git(me, "branch", "--show-current").stdout.strip() == "take-a"
    assert git(me, "log", "-1", "--format=%s").stdout.strip() == "borrow a.py"
    assert git(me, "diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD").stdout.strip() == "a.py"
    assert git(me, "status", "--porcelain").stdout == ""


def test_borrow_dry_run_does_not_touch_the_tree(repos):
    me = repos / "me"
    fetched = run_script("forkflow-fetch", me)
    assert fetched.returncode == 0, fetched.stderr
    before = git(me, "rev-parse", "mohit/feat").stdout
    commit(repos / "mohit-wt", "a.py", "newer\n")
    git(repos / "mohit-wt", "push", "-q", "fork", "feat")
    assert (
        run_script("forkflow-borrow", me, "--commit", "-m", "seed", "mohit/feat", "a.py").returncode == 0
    )
    borrow_head = git(me, "rev-parse", "HEAD").stdout
    git(me, "checkout", "-q", "main")
    out = run_script("forkflow-take", me, "--dry-run", "mohit/feat", "a.py")
    assert out.returncode == 0, out.stderr
    assert "dry run: git checkout" in out.stderr
    assert git(me, "rev-parse", "HEAD").stdout == borrow_head
    assert git(me, "branch", "--show-current").stdout.strip() == "borrow-mohit-feat"
    assert git(me, "status", "--porcelain").stdout == ""
    assert (me / "a.py").read_text() == "newer\n"
    assert git(me, "rev-parse", "mohit/feat").stdout != before
    assert "borrow-mohit-feat" in git(me, "branch").stdout


def test_borrow_requires_at_least_one_path(repos):
    me = repos / "me"
    missing = run_script("forkflow-borrow", me, "mohit/feat")
    assert missing.returncode != 0 and "at least one path" in missing.stderr
    assert git(me, "branch", "--show-current").stdout.strip() == "main"
    git(me, "checkout", "-q", "-b", "borrow-mohit-feat")
    git(me, "checkout", "-q", "main")
    (me / "A").write_text("dirty\n")
    dirty = run_script("forkflow-take", me, "--dry-run", "mohit/feat", "a.py")
    assert dirty.returncode != 0 and "tracked" in dirty.stderr
    assert git(me, "branch", "--show-current").stdout.strip() == "main"
    assert (me / "A").read_text() == "dirty\n"


def test_borrow_reuses_branch_for_more_paths(repos):
    me = repos / "me"
    assert (
        run_script("forkflow-borrow", me, "--commit", "-m", "take a", "mohit/feat", "a.py").returncode == 0
    )
    git(me, "checkout", "-q", "main")
    out = run_script("forkflow-borrow", me, "mohit/feat", "b.py")
    assert out.returncode == 0, out.stderr
    assert (me / "a.py").read_text() == "from mohit\n"
    assert (me / "b.py").read_text() == "other\n"


def test_borrow_refuses_an_unknown_remote(repos):
    out = run_script("forkflow-borrow", repos / "me", "nobody/feat", "a.py")
    assert out.returncode != 0 and "no remote 'nobody'" in out.stderr


def test_pr_calls_gh_with_the_upstream_repo_and_the_fork_head(repos, tmp_path):
    me = repos / "me"
    git(me, "checkout", "-q", "-b", "feat")
    commit(me, "F", "f\n")
    git(me, "push", "-q", "-u", "origin", "feat")
    git(me, "remote", "set-url", "upstream", "https://github.com/unbxd/service.git")
    git(me, "remote", "set-url", "origin", "git@github.com:maaroofunbxd/service.git")
    env, args = fake_gh(tmp_path)
    out = run_script("forkflow-pr", me, "-t", "Take F", "-b", "Borrowed.", "--draft", env=env)
    assert out.returncode == 0, out.stderr
    assert args.read_text().splitlines() == [
        "pr", "create", "--repo", "unbxd/service", "--base", "main", "--head", "maaroofunbxd:feat",
        "--title", "Take F", "-b", "Borrowed.", "--draft",
    ]


def test_pr_refuses_without_gh_without_upstream_or_without_a_push(repos, tmp_path):
    me = repos / "me"
    bindir = tmp_path / "bin-no-gh"
    bindir.mkdir()
    os.symlink(shutil.which("git"), bindir / "git")
    os.symlink(shutil.which("bash"), bindir / "bash")
    no_gh = {**os.environ, "PATH": str(bindir)}
    out = run_script("forkflow-pr", me, "-t", "T", env=no_gh)
    assert out.returncode != 0 and "gh is not installed" in out.stderr

    git(me, "checkout", "-q", "-b", "feat")
    commit(me, "F", "f\n")
    env, args = fake_gh(tmp_path / "pushed")
    not_pushed = run_script("forkflow-pr", me, "-t", "T", env=env)
    assert not_pushed.returncode != 0 and "origin/feat doesn't exist" in not_pushed.stderr
    assert not args.exists()

    git(me, "push", "-q", "-u", "origin", "feat")
    commit(repos / "seed", "B")
    git(repos / "seed", "push", "-q", "origin", "main")
    git(me, "fetch", "-q", "upstream")
    behind = run_script("forkflow-pr", me, "-t", "T", env=env)
    assert behind.returncode != 0 and "git sync" in behind.stderr
    assert not args.exists()

    git(me, "remote", "remove", "upstream")
    no_up = run_script("forkflow-pr", me, "-t", "T", env=env)
    assert no_up.returncode != 0 and "no upstream remote" in no_up.stderr


def test_forkflow_entry_dispatches_fetch(repos):
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
    out = subprocess.run(
        [sys.executable, "-c", "import sys; sys.argv = ['forkflow', 'fetch']; from forkflow.scripts import main; main()"],
        cwd=repos / "me", capture_output=True, text=True, env=env,
    )
    assert out.returncode == 0, out.stderr
    assert "[forkflow fetch]" in out.stderr
    assert "mohit/feat" in git(repos / "me", "branch", "-r").stdout
