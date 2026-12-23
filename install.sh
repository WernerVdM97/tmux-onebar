#!/usr/bin/env bash
# tmux-onebar installer. Usage:
#   curl -fsSL https://raw.githubusercontent.com/WernerVdM97/tmux-onebar/main/install.sh | bash
# or download it, read it, run it. Options: --ref REF, --uninstall, --help.
# No sudo: everything goes under ~/.local. Runs on macOS bash 3.2 and bash 5.
OWNER=WernerVdM97
REPO=tmux-onebar
# Overrides, for testing: ONEBAR_TARBALL=<local .tar.gz>, ONEBAR_URL_BASE, ONEBAR_API_BASE.

main() {
  set -eu

  local url_base="${ONEBAR_URL_BASE:-https://github.com/$OWNER/$REPO/archive}"
  local api_base="${ONEBAR_API_BASE:-https://api.github.com/repos/$OWNER/$REPO}"
  local data="${XDG_DATA_HOME:-$HOME/.local/share}/$REPO"
  local bin="$HOME/.local/bin"
  local ref="" uninstall=0

  while [ $# -gt 0 ]; do
    case "$1" in
      --ref) [ $# -ge 2 ] || die "--ref needs a branch or tag"; ref="$2"; shift 2 ;;
      --ref=*) ref="${1#--ref=}"; shift ;;
      --uninstall) uninstall=1; shift ;;
      -h|--help) usage; return 0 ;;
      *) usage >&2; die "unknown option: $1" ;;
    esac
  done

  if [ "$uninstall" = 1 ]; then
    do_uninstall "$data" "$bin"
    return $?
  fi

  check_prereqs
  local tmp
  tmp="$(mktemp -d "${TMPDIR:-/tmp}/onebar-install.XXXXXX")"
  # shellcheck disable=SC2064
  trap "rm -rf '$tmp'" EXIT

  local tarball
  if [ -n "${ONEBAR_TARBALL:-}" ]; then
    [ -f "$ONEBAR_TARBALL" ] || die "ONEBAR_TARBALL=$ONEBAR_TARBALL is not a file"
    tarball="$ONEBAR_TARBALL"
  else
    command -v curl >/dev/null 2>&1 || die "curl is required to download tmux-onebar"
    [ -n "$ref" ] || ref="$(latest_tag "$api_base")"
    say "downloading $OWNER/$REPO $ref"
    tarball="$tmp/src.tar.gz"
    curl -fsSL -o "$tarball" "$url_base/$ref.tar.gz" || die "could not download $url_base/$ref.tar.gz"
  fi

  mkdir -p "$tmp/x"
  tar -xzf "$tarball" -C "$tmp/x" --strip-components=1 || die "could not unpack $tarball"
  [ -x "$tmp/x/bin/onebar" ] && [ -f "$tmp/x/onebar.tmux" ] || die "$tarball does not look like a tmux-onebar release"

  local version="$ref"
  if [ -z "$version" ]; then
    version="$(head -n 1 "$tmp/x/VERSION" 2>/dev/null || true)"
    [ -n "$version" ] || version=local
  fi
  version="$(printf '%s' "$version" | tr '/ ' '--')"

  local made_bin=0
  if [ ! -d "$bin" ]; then made_bin=1; fi
  mkdir -p "$data" "$bin"
  if [ ! -f "$data/.installer" ]; then
    : >"$data/.installer"
    if [ "$made_bin" = 1 ]; then echo "created-bin-dir" >>"$data/.installer"; fi
  fi

  rm -rf "${data:?}/${version:?}"
  mv "$tmp/x" "$data/$version"
  ln -sfn "$version" "$data/current"
  say "installed $data/$version"
  say "linked    $data/current -> $version"

  # drop older versions; the new one is live
  local d
  for d in "$data"/*; do
    if [ -d "$d" ] && [ ! -L "$d" ] && [ "$(basename "$d")" != "$version" ]; then rm -rf "$d"; fi
  done

  link "$data/current/bin/onebar" "$bin/onebar"

  case ":$PATH:" in
    *":$bin:"*) ;;
    *) warn "$bin is not on your PATH; add it to your shell profile:  export PATH=\"\$HOME/.local/bin:\$PATH\"" ;;
  esac
  say "tmux: with TPM add  set -g @plugin '$OWNER/$REPO'  to tmux.conf, or without it add this line:"
  say "  run-shell $data/current/onebar.tmux"
  say "clicking tiles needs tmux's mouse option, which is off by default; onebar doctor prints the line that turns it on"
  say "done. Check the setup with:  onebar doctor"
  return 0
}

usage() {
  cat <<'USAGE'
usage: install.sh [--ref REF] [--uninstall]

  --ref REF     install a branch or tag (default: the latest release tag)
  --uninstall   remove everything this installer wrote; your tiles and settings stay

Installs under ~/.local/share/tmux-onebar and links onebar into ~/.local/bin.
USAGE
}

say() { printf 'tmux-onebar: %s\n' "$*"; }
warn() { printf 'tmux-onebar: warning: %s\n' "$*" >&2; }
die() { printf 'tmux-onebar: %s\n' "$*" >&2; exit 1; }

check_prereqs() {
  command -v tar >/dev/null 2>&1 || die "tar is required"
  if ! command -v tmux >/dev/null 2>&1; then
    warn "tmux not found: onebar needs tmux 3.2 or newer to do anything"
  else
    local v major minor
    v="$(tmux -V 2>/dev/null | sed -n 's/^[^0-9]*\([0-9][0-9]*\)\.\([0-9][0-9]*\).*/\1 \2/p')"
    if [ -n "$v" ]; then
      major="${v% *}"
      minor="${v#* }"
      if [ "$major" -lt 3 ] || { [ "$major" -eq 3 ] && [ "$minor" -lt 2 ]; }; then
        warn "tmux $major.$minor is older than 3.2: onebar will not load on it"
      fi
    fi
  fi
}

latest_tag() {
  local api="$1" body tag
  body="$(curl -fsSL "$api/releases/latest" 2>/dev/null || true)"
  tag="$(printf '%s' "$body" | sed -n 's/.*"tag_name": *"\([^"]*\)".*/\1/p' | head -n 1)"
  if [ -z "$tag" ]; then
    body="$(curl -fsSL "$api/tags?per_page=1" 2>/dev/null || true)"
    tag="$(printf '%s' "$body" | sed -n 's/.*"name": *"\([^"]*\)".*/\1/p' | head -n 1)"
  fi
  [ -n "$tag" ] || die "no release found; pass --ref main (or another branch or tag)"
  printf '%s\n' "$tag"
}

link() {
  local target="$1" at="$2"
  if [ -e "$at" ] || [ -L "$at" ]; then
    if [ -L "$at" ]; then
      case "$(readlink "$at")" in
        */tmux-onebar/*) ;;
        *) die "$at exists and is not a tmux-onebar link; move it away and re-run" ;;
      esac
    else
      die "$at exists and is not a link; move it away and re-run"
    fi
  fi
  ln -sfn "$target" "$at"
  say "linked    $at -> $target"
}

do_uninstall() {
  local data="$1" bin="$2" found=0 made_bin=0
  if [ -L "$bin/onebar" ]; then
    case "$(readlink "$bin/onebar")" in
      */tmux-onebar/*) rm -f "$bin/onebar"; say "removed   $bin/onebar"; found=1 ;;
    esac
  fi
  if [ -d "$data" ]; then
    if [ -f "$data/.installer" ] && grep -q '^created-bin-dir$' "$data/.installer"; then made_bin=1; fi
    rm -rf "${data:?}"
    say "removed   $data"
    found=1
    if [ "$made_bin" = 1 ] && rmdir "$bin" 2>/dev/null; then say "removed   $bin (it was empty)"; fi
  fi
  [ "$found" = 1 ] || say "nothing to remove"
  say "if you added the run-shell line for onebar.tmux to tmux.conf, remove it yourself"
  say "kept your tiles and palette: ~/.config/onebar, ~/.local/share/onebar/tiles; the registry cache is ~/.cache/onebar"
}

main "$@"
