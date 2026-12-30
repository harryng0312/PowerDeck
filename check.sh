#!/bin/bash
# Can this machine run PowerDeck's TDP control? Read-only: changes nothing.
#
#   sudo bash check.sh [PowerDeck_<version>_EX.zip]
#
# Exit code 0 when TDP control can work, 1 when something blocks it.
set -uo pipefail

[ "$(id -u)" = 0 ] || { echo "ERROR: run with sudo" >&2; exit 2; }

FAILED=0
ok()   { echo "OK    $*"; }
warn() { echo "WARN  $*"; }
fail() { echo "FAIL  $*"; FAILED=1; }
hint() { echo "      $*"; }

USER_HOME="$HOME"
if [ -n "${SUDO_USER:-}" ]; then
    USER_HOME="$(eval echo "~$SUDO_USER")"
fi
HOMEBREW="${HOMEBREW:-$USER_HOME/homebrew}"
INSTALLED="$HOMEBREW/plugins/PowerDeck/RyzenAdj/build/ryzenadj"
SECUREBOOT_VAR="${SECUREBOOT_VAR:-/sys/firmware/efi/efivars/SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c}"

# 1. Secure Boot. Read the same way the plugin does: it turns ryzenadj off
#    whenever this is on.
if [ -f "$SECUREBOOT_VAR" ] \
    && [ "$(od -An -tu1 -j4 -N1 "$SECUREBOOT_VAR" 2>/dev/null | tr -d ' ')" = 1 ]; then
    fail "Secure Boot is on"
    hint "Turn it off in the BIOS. The plugin will not use ryzenadj while it is on."
else
    ok "Secure Boot is off"
fi

# 2. ryzenadj can read the chip. Use the zip if one was named, else the
#    installed plugin, else the zip next to this script.
ZIP="${1:-}"
if [ -z "$ZIP" ] && [ ! -x "$INSTALLED" ]; then
    ZIP="$(ls "$(dirname "$0")"/PowerDeck_*_EX.zip 2>/dev/null | sort -V | tail -1)"
fi

RYZENADJ="$INSTALLED"
if [ -n "$ZIP" ] && [ -f "$ZIP" ]; then
    WORK="$(mktemp -d)"
    trap 'rm -rf "$WORK"' EXIT
    RYZENADJ="$WORK/ryzenadj"
    unzip -p "$ZIP" PowerDeck/RyzenAdj/build/ryzenadj > "$RYZENADJ" 2>/dev/null \
        && [ -s "$RYZENADJ" ] && chmod +x "$RYZENADJ"
fi

if [ ! -x "$RYZENADJ" ]; then
    fail "ryzenadj not found"
    hint "Run: sudo bash check.sh /path/to/PowerDeck_<version>_EX.zip"
elif output="$("$RYZENADJ" -i 2>&1)" && grep -q "STAPM LIMIT" <<<"$output"; then
    ok "ryzenadj can read the chip"
    grep -E "STAPM LIMIT|PPT LIMIT (FAST|SLOW)" <<<"$output" | sed 's/^/      /'
else
    fail "ryzenadj cannot read the chip"
    sed 's/^/      | /' <<<"$output"
    if command -v rpm-ostree >/dev/null; then
        hint "If this is a memory access error, run these and check again:"
        hint "  sudo rpm-ostree kargs --append-if-missing=iomem=relaxed"
        hint "  sudo reboot"
    else
        hint "If this is a memory access error, add the kernel argument iomem=relaxed and reboot."
    fi
fi

# 3. Handheld Daemon writes TDP too.
if [ -n "$(systemctl list-units --state=active --no-legend --plain 'hhd*' 2>/dev/null)" ]; then
    warn "Handheld Daemon is running"
    hint "Turn off its TDP control, or the two will overwrite each other."
else
    ok "Handheld Daemon is not running"
fi

echo
if [ "$FAILED" = 0 ]; then
    echo "TDP control can work on this machine."
else
    echo "Fix the FAIL lines above, then run this again."
fi
exit "$FAILED"
