# shellcheck shell=bash
# Publishes @onebar_os_id for the `os` tile (@onebar_os is its on/off switch). Detection follows the prompt's os_icon segment:
# Darwin, else the ID in /etc/os-release, with Raspberry Pi OS told apart from Debian.

. "$(dirname "${BASH_SOURCE[0]}")/common.sh"

# REPLY = macos, debian, ubuntu, nixos, arch, fedora, raspbian, alpine or other.
ob_os_id() {
  local id=""
  if [ "$(uname)" = Darwin ]; then
    id=macos
  elif [ -r /etc/os-release ]; then
    id="$(sed -n 's/^ID=//p' /etc/os-release | tr -d '"' | head -1)"
    [ "$id" = debian ] && [ -f /etc/apt/sources.list.d/raspi.list ] && id=raspbian
  fi
  case $id in
    macos | debian | ubuntu | nixos | arch | fedora | raspbian | alpine) ;;
    *) id=other ;;
  esac
  REPLY="$id"
}

ob_os_publish() {
  ob_os_id
  ob_tmux set -g @onebar_os_id "$REPLY"
}
