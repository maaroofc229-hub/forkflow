# GitHub fork discovery via gh (repos/{upstream}/forks). Caller defines log() and die().
# Needs: git, gh, upstream remote pointing at github.com.

remote_slug() {
  local url="$1" path
  url="${url%.git}"
  url="${url%/}"
  if [[ "$url" == *"://"* ]]; then
    path="${url#*://}"
    path="${path#*@}"
    path="${path#*/}"
  elif [[ "$url" == *:* ]]; then
    path="${url#*:}"
  else
    return 1
  fi
  path="${path#/}"
  [[ "$path" == */* && -n "${path%%/*}" && -n "${path#*/}" ]] || return 1
  printf '%s' "$path"
}

slug_owner() {
  printf '%s' "${1%%/*}"
}

github_host_ok() {
  local url="$1"
  [[ "$url" == *github.com* || "$url" == *github.com:* ]]
}

require_github_upstream() {
  git remote get-url upstream >/dev/null 2>&1 || die "no upstream remote (forkflow needs upstream on GitHub)"
  local url
  url="$(git remote get-url upstream)"
  github_host_ok "$url" || die "upstream is not github.com: $url"
  UPSTREAM_SLUG="$(remote_slug "$url")" || die "could not parse owner/repo from upstream: $url"
}

require_gh() {
  command -v gh >/dev/null 2>&1 || die "gh is not installed (GitHub CLI — needed to list forks)"
  gh auth status >/dev/null 2>&1 || die "gh is not logged in (gh auth login)"
}

# clone URL for a fork: match origin (ssh vs https) when origin exists.
fork_clone_url() {
  local ssh_url="$1" https_url="$2" origin_url=""
  if git remote get-url origin >/dev/null 2>&1; then
    origin_url="$(git remote get-url origin)"
  fi
  if [[ "$origin_url" == git@* || "$origin_url" == ssh://* ]]; then
    printf '%s' "$ssh_url"
  else
    printf '%s' "$https_url"
  fi
}

my_origin_owner() {
  local url slug
  git remote get-url origin >/dev/null 2>&1 || return 0
  url="$(git remote get-url origin)"
  slug="$(remote_slug "$url")" || return 0
  slug_owner "$slug"
}

# Tab-separated: login, ssh_url, https_url — every fork of UPSTREAM_SLUG.
github_forks_tsv() {
  gh api "repos/$UPSTREAM_SLUG/forks" --paginate \
    --jq '.[] | [.owner.login, .ssh_url, .clone_url] | @tsv'
}

# Owners of GitHub forks (stdout, one per line), excluding your origin fork when it appears in the list.
github_fork_logins() {
  local mine login
  mine="$(my_origin_owner)"
  while IFS=$'\t' read -r login _ _; do
    [[ -z "$login" ]] && continue
    [[ -n "$mine" && "$login" == "$mine" ]] && continue
    printf '%s\n' "$login"
  done < <(github_forks_tsv)
}

forkflow_file() {
  local root
  root="$(git rev-parse --show-toplevel 2>/dev/null || true)"
  [[ -n "$root" ]] || return 1
  printf '%s/.forkflow' "$root"
}

# Tracked fork logins: .forkflow (one per line, # comments) plus FORKFLOW_FORKS (comma-separated).
fork_allowlist_nonempty() {
  local line
  while IFS= read -r line; do
    [[ -n "$line" ]] && return 0
  done < <(fork_allowlist_lines)
  return 1
}

fork_allowlist_lines() {
  local line part file
  file="$(forkflow_file || true)"
  if [[ -n "${FORKFLOW_FORKS:-}" ]]; then
    local oldifs="$IFS"
    IFS=,
    for part in $FORKFLOW_FORKS; do
      part="${part#"${part%%[![:space:]]*}"}"
      part="${part%"${part##*[![:space:]]}"}"
      [[ -z "$part" || "$part" == \#* ]] && continue
      printf '%s\n' "$part"
    done
    IFS="$oldifs"
  fi
  [[ -n "$file" && -f "$file" ]] || return 0
  while IFS= read -r line || [[ -n "$line" ]]; do
    line="${line%%#*}"
    line="${line#"${line%%[![:space:]]*}"}"
    line="${line%"${line##*[![:space:]]}"}"
    [[ -z "$line" ]] && continue
    printf '%s\n' "$line"
  done <"$file"
}

fork_login_allowed() {
  local login="$1" want
  while IFS= read -r want; do
    [[ -z "$want" ]] && continue
    [[ "$login" == "$want" ]] && return 0
    [[ "$login" == "$want"* ]] && return 0
    [[ "$want" == "$login"* ]] && return 0
  done < <(fork_allowlist_lines | sort -u)
  return 1
}

# Resolve a short name to the full GitHub login when it matches exactly or as a unique prefix.
resolve_fork_login() {
  local want="$1" login pref="" pref_count=0
  local -a logins=()
  while IFS= read -r login; do
    [[ -n "$login" ]] && logins+=("$login")
  done < <(github_fork_logins)
  for login in "${logins[@]}"; do
    if [[ "$login" == "$want" ]]; then
      printf '%s' "$login"
      return 0
    fi
    if [[ "$login" == "$want"* ]]; then
      pref="$login"
      pref_count=$((pref_count + 1))
    fi
  done
  [[ "$pref_count" == 1 ]] && { printf '%s' "$pref"; return 0; }
  [[ "$pref_count" -gt 1 ]] && die "LOGIN $want matches more than one fork; use the full GitHub login"
  return 1
}

fork_track_add() {
  local login="$1" file
  file="$(forkflow_file)" || die "not in a worktree"
  if fork_login_allowed "$login"; then
    return 0
  fi
  printf '%s\n' "$login" >>"$file"
}

fork_track_remove() {
  local want="$1" resolved="$2" file raw
  file="$(forkflow_file)" || die "not in a worktree"
  [[ -f "$file" ]] || return 0
  while IFS= read -r raw || [[ -n "$raw" ]]; do
    local line="${raw%%#*}"
    line="${line#"${line%%[![:space:]]*}"}"
    line="${line%"${line##*[![:space:]]}"}"
    if [[ -n "$line" && ( "$line" == "$want" || "$line" == "$resolved" || "$line" == "$want"* ) ]]; then
      continue
    fi
    printf '%s\n' "$raw"
  done <"$file" >"${file}.tmp"
  mv "${file}.tmp" "$file"
}

# sync_all=1: every fork. Else only FORKFLOW_FORKS / .forkflow, or explicit WANT_LOGINS passed as args.
sync_github_forks() {
  local sync_all="${SYNC_ALL:-0}"
  local -a want=()
  (($#)) && want=("$@")
  local mine login ssh_url https_url url existing allow=0
  mine="$(my_origin_owner)"
  while IFS=$'\t' read -r login ssh_url https_url; do
    [[ -z "$login" ]] && continue
    [[ -n "$mine" && "$login" == "$mine" ]] && continue
    allow=0
    if [[ "$sync_all" == 1 ]]; then
      allow=1
    elif ((${#want[@]})); then
      for w in "${want[@]}"; do
        [[ "$login" == "$w" || "$login" == "$w"* || "$w" == "$login"* ]] && allow=1
      done
    elif fork_login_allowed "$login"; then
      allow=1
    fi
    [[ "$allow" == 1 ]] || continue
    url="$(fork_clone_url "$ssh_url" "$https_url")"
    if git remote get-url "$login" >/dev/null 2>&1; then
      existing="$(git remote get-url "$login")"
      if [[ "$existing" != "$url" && "$existing" != "$ssh_url" && "$existing" != "$https_url" ]]; then
        log "remote $login exists with a different URL; left as is ($existing)"
      fi
      log "fetching $login"
      git fetch --quiet "$login" || log "git fetch $login failed (left as is)"
    else
      log "adding remote $login"
      git remote add "$login" "$url"
      log "fetching $login"
      git fetch --quiet "$login" || die "git fetch $login failed"
    fi
  done < <(github_forks_tsv)
}