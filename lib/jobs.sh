# shellcheck shell=bash
# Tile jobs (spec 4.4). A `job` runs from a #() in status-right, and any refresh re-runs every
# #(), so an unguarded job re-triggers itself whenever it publishes (the old swd tick ran about
# 90 times a second). The guard keeps one stamp option per job and runs it at most once per
# `every` seconds; it writes nothing else and never refreshes a client.

. "$(dirname "${BASH_SOURCE[0]}")/common.sh"

# REPLY = the guarded #() for tile $1 running $2 at most every $3 seconds.
# Single quotes: the $ belong to the job's shell. %% survives tmux's strftime pass as a
# literal %, which keeps the command string identical between draws (a bare %s would become
# the epoch and every draw a new job). A negative delta (the clock stepped back) runs too.
# A run already in flight when a rebuild drops the tile would write the stamp back after the
# rebuild cleared it, so after stamping the job checks that its tile is still registered
# (@onebar__j_<name>) and otherwise takes the stamp back and skips the job. The rebuild unsets
# the tile's option before its stamp, so whichever way the two interleave nothing is left.
# `${m:+x}` tests for empty without quotes or `#`, which tmux would read as format syntax.
# shellcheck disable=SC2016
jb_guard() {
  local name="$1" job="$2" every="$3" stamp mark
  stamp="@onebar_job_${name}_at"
  mark="@onebar__j_${name}"
  REPLY='#(n=$(date +%%s) && l=$(tmux show -gqv '"$stamp"') && d=$((n - ${l:-0})) && { [ $d -ge '"$every"' ] || [ $d -lt 0 ]; } && tmux set -g '"$stamp"' $n && m=$(tmux show -gqv '"$mark"') && { [ ${m:+x} ] || { tmux set -gu '"$stamp"'; false; }; } && { '"$job"'; } >/dev/null 2>&1; true)'
}

# Every top-level #(...) in $1, one per line, duplicates dropped. Parentheses are counted the
# way tmux does, so $(...) and $((...)) inside a job stay whole.
jb_foreign() {
  local s="$1" rest out="" i ch depth job
  while :; do
    case $s in *'#('*) ;; *) break ;; esac
    rest="${s#*'#('}"
    i=0
    depth=1
    while [ $i -lt ${#rest} ]; do
      ch="${rest:$i:1}"
      case $ch in
        '(') depth=$((depth + 1)) ;;
        ')') depth=$((depth - 1)) ;;
      esac
      [ $depth -gt 0 ] || break
      i=$((i + 1))
    done
    [ $depth -eq 0 ] || break
    job="#(${rest:0:$i})"
    case $'\n'"$out" in *$'\n'"$job"$'\n'*) ;; *) out="$out$job"$'\n' ;; esac
    s="${rest:$((i + 1))}"
  done
  REPLY="$out"
}
