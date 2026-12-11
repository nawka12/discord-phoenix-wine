#!/bin/sh
# Puts the launcher on PATH (a symlink into this repo) and adds a "Discord Phoenix" menu entry.
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
BIN=$HOME/.local/bin/discord-phoenix
ICON=$HOME/.local/share/wineprefixes/discord-win/drive_c/users/$USER/AppData/Local/Discord/app.ico
mkdir -p "$HOME/.local/bin" "$HOME/.local/share/applications"
ln -sfn "$HERE/discord-phoenix" "$BIN"
# Desktop menus don't search ~/.local/bin, so the entry gets the full path.
sed -e "s|^Exec=.*|Exec=$BIN|" -e "s|^Icon=.*|Icon=$ICON|" "$HERE/discord-phoenix.desktop" \
    > "$HOME/.local/share/applications/discord-phoenix.desktop"
echo "installed $BIN and the Discord Phoenix menu entry"
