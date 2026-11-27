# Sourced by forkflow-borrow and forkflow-take. Defines log(), die().

borrow_sanitize() {
  local s="${1//\//-}"
  s="$(printf '%s' "$s" | tr -c 'A-Za-z0-9._-' '-')"
  while [[ "$s" == *--* ]]; do s="${s//--/-}"; done
  while [[ "$s" == -* ]]; do s="${s#-}"; done
  while [[ "$s" == *. ]]; do s="${s%.}"; done
  s="${s%-}"
  printf '%s' "$s"
}

borrow_default_branch_name() {
  local remote="$1" branch="$2" rp bp
  rp="$(borrow_sanitize "$remote")"
  bp="$(borrow_sanitize "$branch")"
  [[ -n "$rp" && -n "$bp" ]] || return 1
  printf 'borrow-%s-%s' "$rp" "$bp"
}

# Parses positional[] into REMOTE, BRANCH, BORROW_PATHS (global array).
borrow_parse_ref_and_paths() {
  BORROW_PATHS=()
  if [[ ${#positional[@]} -ge 2 && "${positional[0]}" != */* && "${positional[1]}" != */* ]] \
      && git remote get-url "${positional[0]}" >/dev/null 2>&1; then
    REMOTE="${positional[0]}"
    BRANCH="${positional[1]}"
    BORROW_PATHS=("${positional[@]:2}")
    return 0
  fi
  if [[ ${#positional[@]} -ge 1 && "${positional[0]}" == */* ]]; then
    REMOTE="${positional[0]%%/*}"
    BRANCH="${positional[0]#*/}"
    [[ -n "$REMOTE" && -n "$BRANCH" ]] || die "expected <remote>/<branch>, got '${positional[0]}'"
    BORROW_PATHS=("${positional[@]:1}")
    return 0
  fi
  return 1
}

borrow_require_clean() {
  local dirty
  dirty="$(git status --porcelain --untracked-files=no)"
  if [[ -n "$dirty" ]]; then
    die "tracked changes in the worktree; commit or stash them first:
$dirty"
  fi
}

borrow_refuse_primary_branch() {
  local here
  here="$(git symbolic-ref --short -q HEAD 2>/dev/null || true)"
  [[ -n "$here" && "$here" != "$PRIMARY" ]] || die "on $PRIMARY: switch to your borrow branch first (forkflow borrow $REMOTE/$BRANCH)"
}

# Create borrow-<remote>-<branch> from upstream primary if missing, else switch to it.
borrow_ensure_branch() {
  local remote="$1" branch="$2" local_name="${3:-}"
  if [[ -z "$local_name" ]]; then
    local_name="$(borrow_default_branch_name "$remote" "$branch")" || return 1
  fi
  if git show-ref --verify --quiet "refs/heads/$local_name"; then
    log "switching to $local_name"
    git switch "$local_name" || die "could not switch to $local_name"
    return 0
  fi
  log "fetching $PRIMARY_REMOTE/$PRIMARY"
  git fetch --quiet "$PRIMARY_REMOTE" "$PRIMARY" || die "git fetch $PRIMARY_REMOTE $PRIMARY failed (network or auth)"
  git show-ref --verify --quiet "refs/remotes/$PRIMARY_REMOTE/$PRIMARY" || die "no $PRIMARY_REMOTE/$PRIMARY"
  git switch -c "$local_name" "$PRIMARY_REMOTE/$PRIMARY" || die "could not create $local_name"
  log "on $local_name from $PRIMARY_REMOTE/$PRIMARY"
}

borrow_fetch_refs() {
  local remote="$1" branch="$2" dry="${3:-0}"
  if [[ "$dry" == 1 ]]; then
    if ! git show-ref --verify --quiet "refs/remotes/$remote/$branch"; then
      log "fetching $remote"
      git fetch --quiet "$remote" || die "git fetch $remote failed (network or auth)"
    fi
  else
    log "fetching $remote"
    git fetch --quiet "$remote" || die "git fetch $remote failed (network or auth)"
  fi
  git show-ref --verify --quiet "refs/remotes/$remote/$branch" || die "no $remote/$branch after fetch"
}

borrow_expand_paths() {
  local remote="$1" branch="$2"
  shift 2
  local -a patterns=("$@")
  local -a expanded=()
  local line
  while IFS= read -r line; do
    [[ -n "$line" ]] && expanded+=("$line")
  done < <(expand_borrow_paths "$remote" "$branch" "${patterns[@]}")
  ((${#expanded[@]})) || die "no paths after expanding patterns"
  printf '%s\n' "${expanded[@]}"
}

borrow_checkout_paths() {
  local remote="$1" branch="$2"
  shift 2
  git checkout "$remote/$branch" -- "$@" || die "could not take those paths from $remote/$branch"
}