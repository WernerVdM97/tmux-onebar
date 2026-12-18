# Shared helpers, sourced by the other lib files.

# One tmux entry point. ONEBAR_SOCKET selects a private server (tests); otherwise tmux uses
# $TMUX, which every run-shell and #() job inherits.
ob_tmux() {
  command tmux ${ONEBAR_SOCKET:+-L "$ONEBAR_SOCKET"} "$@"
}

# Global option value, empty when unset. tmux 3.4 alone prints $name as \$name; written back,
# that would break the shell jobs in status-right.
ob_opt() {
  local v
  v="$(ob_tmux show -gqv "$1" 2>/dev/null)"
  case $v in
    *'\$'*)
      # shellcheck disable=SC2016
      [ "$(ob_tmux display -p '#{version}' 2>/dev/null)" != 3.4 ] \
        || v="$(printf '%s\n' "$v" | sed 's/\\\(\$[A-Za-z_{]\)/\1/g')"
      ;;
  esac
  printf '%s\n' "$v"
}

# Oldest tmux onebar supports: the suite passes unchanged on tmux 3.2a (Ubuntu 22.04) and 3.3a
# (Debian 12); older releases were not tried.
# shellcheck disable=SC2034
OB_MIN_TMUX="3.2"

# "tmux 3.7b", "tmux next-3.5" and "tmux 3.2a" all read as major.minor.
ob_tmux_version() {
  local v
  v="$(tmux -V 2>/dev/null)"
  if [[ $v =~ ([0-9]+)\.([0-9]+) ]]; then
    REPLY="${BASH_REMATCH[1]}.${BASH_REMATCH[2]}"
  else
    REPLY=""
  fi
}

# true when major.minor $1 is at least $2
ob_version_ge() {
  local a="$1" b="$2"
  [ "${a%%.*}" -gt "${b%%.*}" ] && return 0
  [ "${a%%.*}" -lt "${b%%.*}" ] && return 1
  [ "${a#*.}" -ge "${b#*.}" ]
}
