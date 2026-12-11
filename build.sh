#!/bin/bash
# Builds a private Wine tree for Discord Phoenix: the system Wine, plus patched DLLs and a patched wineserver
#   directmanipulation.dll  Activate/Enable/... are no-ops instead of E_NOTIMPL
#   dwrite.dll              font matching/fallback, emoji (COLR), layout fixes: see patches/patch_dwrite.py
#   wineserver              shared D3D fences (D3DKMT sync objects) can be imported: patches/patch_server.py
#   shell32.dll             Shell_NotifyIconGetRect implemented (tray menus): patches/patch_shell32.py
# Run again after a Wine update (the launcher does this by itself).
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)                       # patches/ live here
OUT=${DISCORD_PHOENIX_WINE:-$HOME/.local/share/wineprefixes/discord-win-dlls}   # sources, caches, the Wine tree
SYS=/usr/lib/wine
VER=$(/usr/bin/wine --version)          # e.g. wine-11.23
TAG=${VER%% *}
RAW=https://gitlab.winehq.org/wine/wine/-/raw/$TAG
SRC=$OUT/src/$TAG
TREE=$OUT/wine

echo "== $TAG: fetching sources"
rm -rf "$SRC"; mkdir -p "$SRC/dm" "$SRC/dwrite/shapers" "$SRC/inc/wine"
fetch() { curl -fsSL --retry 3 -o "$2" "$RAW/$1"; }
for f in directmanipulation.c directmanipulation.spec directmanip.idl; do fetch "dlls/directmanipulation/$f" "$SRC/dm/$f"; done
fetch dlls/dwrite/Makefile.in "$SRC/dwrite/Makefile.in"
DW_SRCS=$(awk '/^SOURCES/{p=1;next} p{gsub(/\\/,""); if ($1=="") exit; print $1}' "$SRC/dwrite/Makefile.in" | grep -v '^freetype\.c$')
for f in $DW_SRCS dwrite.spec dwrite_private.h scripts.h unixlib.h; do fetch "dlls/dwrite/$f" "$SRC/dwrite/$f"; done
for h in /usr/include/wine/*.h; do ln -sf "$h" "$SRC/inc/wine/"; done
for h in list.h rbtree.h; do fetch "include/wine/$h" "$SRC/inc/wine/$h"; done

echo "== patching"
python3 -I "$HERE/patches/patch_dm.py" "$SRC/dm/directmanipulation.c"
python3 -I "$HERE/patches/patch_dwrite.py" "$SRC/dwrite"

echo "== building"
CFLAGS=(-b x86_64-windows -shared -O2 -D__WINESRC__ -I"$SRC/inc")
(cd "$SRC/dm" && widl -m64 -r -o directmanip_r.res directmanip.idl &&
  winegcc "${CFLAGS[@]}" -o directmanipulation.dll directmanipulation.spec directmanipulation.c directmanip_r.res -luuid 2>build.log)
(cd "$SRC/dwrite" && winegcc "${CFLAGS[@]}" -I. -o dwrite.dll dwrite.spec $DW_SRCS -luser32 -lgdi32 -ladvapi32 2>build.log)
winebuild --builtin "$SRC/dm/directmanipulation.dll" "$SRC/dwrite/dwrite.dll"

# wineserver and shell32: built from the full source tree, cached per Wine version and patch
FULL=$OUT/full/$TAG
FULL_CONF="--enable-win64 --without-x --disable-tests"   # plain configure on x86_64 builds a 32-bit server
SHELL32=dlls/shell32/x86_64-windows/shell32.dll
STAMP=$( (cat "$HERE/patches/patch_server.py" "$HERE/patches/patch_shell32.py"; echo "$FULL_CONF") | sha1sum | cut -c1-12)
if [ "$(cat "$FULL/stamp" 2>/dev/null)" != "$STAMP" ] || [ ! -x "$FULL/wineserver" ] || [ ! -f "$FULL/shell32.dll" ]; then
  echo "== building wineserver and shell32 (full $TAG source, several minutes)"
  NUM=${TAG#wine-}
  rm -rf "$FULL"; mkdir -p "$FULL"
  curl -fsSL --retry 3 -o "$FULL/src.tar.xz" "https://dl.winehq.org/wine/source/${NUM%%.*}.x/$TAG.tar.xz"
  tar -xJf "$FULL/src.tar.xz" -C "$FULL" && rm "$FULL/src.tar.xz"
  python3 -I "$HERE/patches/patch_server.py" "$FULL/$TAG"
  python3 -I "$HERE/patches/patch_shell32.py" "$FULL/$TAG"
  (cd "$FULL/$TAG" && ./configure $FULL_CONF >"$FULL/configure.log" 2>&1 &&
     make -j"$(nproc)" server/wineserver "$SHELL32" >"$FULL/make.log" 2>&1)
  cp "$FULL/$TAG/server/wineserver" "$FULL/$TAG/$SHELL32" "$FULL/"
  file "$FULL/wineserver" | grep -q 'x86-64' || { echo "wineserver is not a 64-bit build"; exit 1; }
  rm -rf "$FULL/$TAG"
  echo "$STAMP" > "$FULL/stamp"
fi

echo "== assembling $TREE"
rm -rf "$TREE"; mkdir -p "$TREE/bin" "$TREE/lib/wine/x86_64-windows" "$TREE/lib/wine/x86_64-unix" "$TREE/share"
# Wine finds its DLL folder from the real paths of bin/wine and ntdll.so, so those two are copies.
cp /usr/bin/wine "$TREE/bin/wine"
for f in /usr/bin/wine-preloader /usr/bin/wine64-preloader; do [ -e "$f" ] && ln -s "$f" "$TREE/bin/"; done
cp "$FULL/wineserver" "$TREE/bin/wineserver"   # patched; the loader starts the wineserver next to bin/wine
ln -s "$SYS/i386-windows" "$TREE/lib/wine/i386-windows"
ln -s /usr/share/wine "$TREE/share/wine"
for f in "$SYS"/x86_64-windows/*; do ln -s "$f" "$TREE/lib/wine/x86_64-windows/"; done
for f in "$SYS"/x86_64-unix/*; do ln -s "$f" "$TREE/lib/wine/x86_64-unix/"; done
for f in ntdll.so wine wine-preloader; do   # resolved via /proc/self/exe or dladdr: must be real files here
  [ -e "$SYS/x86_64-unix/$f" ] && { rm -f "$TREE/lib/wine/x86_64-unix/$f"; cp "$SYS/x86_64-unix/$f" "$TREE/lib/wine/x86_64-unix/"; }
done
for d in "$SRC/dm/directmanipulation.dll" "$SRC/dwrite/dwrite.dll" "$FULL/shell32.dll"; do
  rm "$TREE/lib/wine/x86_64-windows/${d##*/}"; cp "$d" "$TREE/lib/wine/x86_64-windows/"
done

echo "$VER" > "$OUT/wine-version"
echo "== done: $TREE/bin/wine ($VER + patched directmanipulation, dwrite, shell32, wineserver)"
