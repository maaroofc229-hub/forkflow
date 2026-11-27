# Sourced by forkflow-forks, forkflow-branches, forkflow-borrow. Caller defines log() and die().
# Coworker remotes = every git remote except origin, upstream, and the primary remote (GIT_PRIMARY_REMOTE).

coworker_remotes() {
  local pr="${PRIMARY_REMOTE:-}"
  local name
  while IFS= read -r name; do
    [[ -z "$name" ]] && continue
    [[ "$name" == origin || "$name" == upstream ]] && continue
    [[ -n "$pr" && "$name" == "$pr" ]] && continue
    printf '%s\n' "$name"
  done < <(git remote)
}

# Branch names on REMOTE (no "REMOTE/" prefix), newest first. Fetches REMOTE when FETCH=1 (default 0).
remote_branch_names() {
  local remote="$1" fetch="${2:-0}" ref branch
  git remote get-url "$remote" >/dev/null 2>&1 || return 1
  if [[ "$fetch" == 1 ]]; then
    git fetch --quiet "$remote" 2>/dev/null || true
  fi
  while IFS= read -r ref; do
    branch="${ref#"$remote"/}"
    [[ -z "$branch" || "$branch" == HEAD ]] && continue
    printf '%s\n' "$branch"
  done < <(git for-each-ref --sort=-committerdate --format='%(refname:short)' "refs/remotes/$remote" 2>/dev/null || true)
}

# Prompt on stderr; chosen value on stdout (with newline). Type 1–N or an exact list item name.
pick_menu() {
  local title="$1" reply n i item
  shift
  local -a items=("$@")
  n=${#items[@]}
  (( n )) || return 1
  [[ -t 0 ]] || die "need a terminal to pick (pass names on the command line, or forkflow forks / forkflow branches REMOTE)"
  echo "$title" >&2
  i=1
  for item in "${items[@]}"; do
    printf ' %d) %s\n' "$i" "$item" >&2
    i=$((i + 1))
  done
  while :; do
    printf '#? ' >&2
    read -r reply || die "pick cancelled"
    if [[ "$reply" =~ ^[0-9]+$ ]] && (( reply >= 1 && reply <= n )); then
      printf '%s\n' "${items[$((reply - 1))]}"
      return 0
    fi
    for item in "${items[@]}"; do
      if [[ "$reply" == "$item" ]]; then
        printf '%s\n' "$item"
        return 0
      fi
    done
    echo "Enter 1–$n or the exact name" >&2
  done
}

pick_remote_branch() {
  local remote="$1"
  local -a branches=()
  while IFS= read -r b; do
    [[ -n "$b" ]] && branches+=("$b")
  done < <(remote_branch_names "$remote" 1)
  ((${#branches[@]})) || die "no branches on $remote after fetch (empty fork?)"
  pick_menu "Branch on $remote (listed only; does not check out):" "${branches[@]}"
}

path_pattern_is_glob() {
  [[ "$1" == *\** || "$1" == *\?* || "$1" == *\[* ]]
}

# Glob match against paths on REMOTE/BRANCH. Trailing dir/* means every file under that directory (any depth).
borrow_path_matches_pattern() {
  local file="$1" pat="$2" dir
  # Pattern ends with /* → every file under that directory (any depth).
  if [[ "${#pat}" -ge 2 && "${pat: -2}" == '/*' && "$pat" != *'**'* ]]; then
    dir="${pat%/*}"
    [[ "$file" == "$dir"/* ]] && return 0
  fi
  [[ "$file" == $pat ]]
}

# Expand path args; patterns with * ? [ are matched against git ls-tree on REMOTE/BRANCH. Prints one path per line.
expand_borrow_paths() {
  local remote="$1" branch="$2" pat f matched
  shift 2
  local -a patterns=("$@")
  local -a out=()
  for pat in "${patterns[@]}"; do
    if path_pattern_is_glob "$pat"; then
      matched=0
      while IFS= read -r f; do
        [[ -z "$f" ]] && continue
        if borrow_path_matches_pattern "$f" "$pat"; then
          out+=("$f")
          matched=1
        fi
      done < <(git ls-tree -r --name-only "$remote/$branch" 2>/dev/null || true)
      [[ "$matched" == 1 ]] || die "pattern $pat matched no files on $remote/$branch"
    else
      out+=("$pat")
    fi
  done
  printf '%s\n' "${out[@]}"
}