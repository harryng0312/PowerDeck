#!/bin/bash
# Move a device from the original PowerDeck to the _EX build, or back.
# Run on the device itself. See MIGRATE.md.
#
#   sudo bash migrate.sh PowerDeck_<version>_EX.zip [--reset-tdp]
#   sudo bash migrate.sh --restore <backup folder>
set -euo pipefail

die() { echo "ERROR: $*" >&2; exit 1; }
usage() {
    echo "Usage: sudo bash migrate.sh <PowerDeck_<version>_EX.zip> [--reset-tdp]" >&2
    echo "       sudo bash migrate.sh --restore <backup folder>" >&2
    exit 1
}

ZIP=""
RESTORE=""
RESET_TDP=0
while [ $# -gt 0 ]; do
    case "$1" in
        --reset-tdp) RESET_TDP=1 ;;
        --restore) [ $# -ge 2 ] || usage; RESTORE="$2"; shift ;;
        -*) usage ;;
        *) [ -z "$ZIP" ] || usage; ZIP="$1" ;;
    esac
    shift
done
if [ -n "$RESTORE" ]; then
    [ -z "$ZIP" ] && [ "$RESET_TDP" = 0 ] || usage
else
    [ -n "$ZIP" ] || usage
fi

[ "$(id -u)" = 0 ] || die "run with sudo"
command -v systemctl >/dev/null || die "systemctl not found - run this on the handheld"
command -v unzip >/dev/null || die "unzip not found"
command -v python3 >/dev/null || die "python3 not found"

# Under sudo, $HOME is root's. Decky lives in the invoking user's home.
USER_HOME="$HOME"
if [ -n "${SUDO_USER:-}" ]; then
    USER_HOME="$(eval echo "~$SUDO_USER")"
fi
HOMEBREW="${HOMEBREW:-$USER_HOME/homebrew}"
PLUGIN_DIR="$HOMEBREW/plugins/PowerDeck"
SETTINGS_DIR="$HOMEBREW/settings/PowerDeck"
[ -d "$HOMEBREW/plugins" ] || die "Decky Loader not found at $HOMEBREW"

if [ -n "$RESTORE" ]; then
    [ -d "$RESTORE/plugin" ] || [ -d "$RESTORE/settings" ] \
        || die "$RESTORE is not a backup made by this script"

    systemctl stop plugin_loader
    rm -rf "$PLUGIN_DIR" "$SETTINGS_DIR"
    [ -d "$RESTORE/plugin" ] && cp -a "$RESTORE/plugin" "$PLUGIN_DIR"
    if [ -d "$RESTORE/settings" ]; then
        mkdir -p "$(dirname "$SETTINGS_DIR")"
        cp -a "$RESTORE/settings" "$SETTINGS_DIR"
    fi
    echo "Restored from $RESTORE. Now reboot: sudo reboot"
    exit 0
fi

# Unpack and check the zip before anything on the device is touched.
[ -f "$ZIP" ] || die "no such file: $ZIP"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
unzip -q "$ZIP" -d "$WORK"
NEW="$WORK/PowerDeck"
[ -f "$NEW/plugin.json" ] && [ -f "$NEW/VERSION" ] && [ -f "$NEW/RyzenAdj/build/ryzenadj" ] \
    || die "$ZIP is not a complete PowerDeck_<version>_EX.zip"

# Stop first so the old plugin cannot rewrite its files during the backup.
systemctl stop plugin_loader

BACKUP="$USER_HOME/powerdeck-backup-$(date +%Y%m%d-%H%M%S)"
[ ! -e "$BACKUP" ] || die "$BACKUP already exists, wait a second and retry"
mkdir -p "$BACKUP"
[ -d "$PLUGIN_DIR" ] && cp -a "$PLUGIN_DIR" "$BACKUP/plugin"
[ -d "$SETTINGS_DIR" ] && cp -a "$SETTINGS_DIR" "$BACKUP/settings"
echo "Backup: $BACKUP"

rm -rf "$PLUGIN_DIR"
cp -R "$NEW" "$PLUGIN_DIR"
# Same ownership and mode Decky gives a root plugin it installs itself.
chown -R root:root "$PLUGIN_DIR"
chmod -R 755 "$PLUGIN_DIR"

if [ "$RESET_TDP" = 1 ] && [ -d "$SETTINGS_DIR/profiles" ]; then
    python3 - "$SETTINGS_DIR/profiles" <<'PY'
import glob, json, os, sys

for path in glob.glob(os.path.join(sys.argv[1], "*.json")):
    try:
        with open(path) as f:
            profile = json.load(f)
    except ValueError:
        print(f"skipped unreadable profile: {path}")
        continue
    if profile.get("tdp") is not None:
        print(f"reset TDP {profile['tdp']}W -> auto: {os.path.basename(path)}")
        profile["tdp"] = None
        with open(path, "w") as f:
            json.dump(profile, f, indent=2)
PY
fi

# plugin_loader stays stopped. The old plugin's wattage is still in the chip,
# and the new one would read it as the BIOS default; a reboot clears that.
echo "Installed $(tr -d '\n\r' < "$PLUGIN_DIR/VERSION"). Now reboot: sudo reboot"
