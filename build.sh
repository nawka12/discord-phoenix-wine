#!/bin/bash
# Builds a private Wine tree for Discord Phoenix: the system Wine, plus patched DLLs and a patched wineserver
#   directmanipulation.dll  Activate/Enable/... are no-ops instead of E_NOTIMPL
#   dwrite.dll              font matching/fallback, emoji (COLR), layout fixes: see patches/patch_dwrite.py
#   wineserver              shared D3D fences (D3DKMT sync objects) can be imported: patches/patch_server.py
#   shell32.dll             Shell_NotifyIconGetRect implemented (tray menus): patches/patch_shell32.py
#   winegstreamer.dll       H.264 encoder accepts ICodecAPI settings (camera video): patches/patch_winegstreamer.py
#   propsys.dll             scalar VariantTo* (VariantToUInt32, ...) implemented: patches/patch_propsys.py
#   gdi32.dll               D3DKMT[GS]etProcessSchedulingPriorityClass exported (GPU priority helper): patches/patch_gdi32.py
#   winex11.so              screen capture reads a portal screencast (screen sharing): patches/patch_winex11.py
#   user32.dll              GetCursorInfo reports no cursor during the screencast (no capture pauses): patches/patch_user32.py
#   d3d11.dll, dxgi.dll     DXVK (built here, not Wine's): RGB -> NV12 video blits convert colors (screen-share preview): patches/patch_dxvk.py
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

# Modules that need the full source tree (wineserver, and DLLs whose builds need generated headers or
# resources). Built once per Wine version and patch set, then cached.
FULL=$OUT/full/$TAG
FULL_CONF="--enable-win64 --disable-tests"              # plain configure on x86_64 builds a 32-bit server
FULL_PATCHES="server shell32 winegstreamer propsys gdi32 winex11 user32"   # patches/patch_<name>.py
FULL_DLLS="shell32 winegstreamer propsys gdi32 user32"              # dlls/<name>/x86_64-windows/<name>.dll
FULL_SOS="winex11.drv/winex11.so"                              # dlls/<path>: Linux-side libraries
STAMP=$( (for p in $FULL_PATCHES; do cat "$HERE/patches/patch_$p.py"; done; echo "$FULL_CONF $FULL_DLLS $FULL_SOS") | sha1sum | cut -c1-12)
cached=yes; [ "$(cat "$FULL/stamp" 2>/dev/null)" = "$STAMP" ] && [ -x "$FULL/wineserver" ] || cached=no
for d in $FULL_DLLS; do [ -f "$FULL/$d.dll" ] || cached=no; done
for so in $FULL_SOS; do [ -f "$FULL/${so##*/}" ] || cached=no; done
if [ $cached = no ]; then
  echo "== building wineserver and $FULL_DLLS (full $TAG source, several minutes)"
  NUM=${TAG#wine-}
  rm -rf "$FULL"; mkdir -p "$FULL"
  curl -fsSL --retry 3 -o "$FULL/src.tar.xz" "https://dl.winehq.org/wine/source/${NUM%%.*}.x/$TAG.tar.xz"
  tar -xJf "$FULL/src.tar.xz" -C "$FULL" && rm "$FULL/src.tar.xz"
  for p in $FULL_PATCHES; do python3 -I "$HERE/patches/patch_$p.py" "$FULL/$TAG"; done
  targets="server/wineserver"; for d in $FULL_DLLS; do targets="$targets dlls/$d/x86_64-windows/$d.dll"; done
  for so in $FULL_SOS; do targets="$targets dlls/$so"; done
  (cd "$FULL/$TAG" && ./configure $FULL_CONF >"$FULL/configure.log" 2>&1 &&
     make -j"$(nproc)" $targets >"$FULL/make.log" 2>&1)
  for t in $targets; do cp "$FULL/$TAG/$t" "$FULL/"; done
  file "$FULL/wineserver" | grep -q 'x86-64' || { echo "wineserver is not a 64-bit build"; exit 1; }
  rm -rf "$FULL/$TAG"
  echo "$STAMP" > "$FULL/stamp"
fi

# DXVK (MinGW build), cached per version and patch. The launcher selects it with WINEDLLOVERRIDES=d3d11,dxgi=b.
DXVK_VER=3.2.1
DX=$OUT/dxvk
DX_STAMP=$( (echo "$DXVK_VER"; cat "$HERE/patches/patch_dxvk.py") | sha1sum | cut -c1-12)
if [ "$(cat "$DX/stamp" 2>/dev/null)" != "$DX_STAMP" ] || [ ! -f "$DX/d3d11.dll" ] || [ ! -f "$DX/dxgi.dll" ]; then
  echo "== building DXVK $DXVK_VER (several minutes)"
  rm -rf "$DX"; mkdir -p "$DX"
  git clone -q --depth 1 --branch "v$DXVK_VER" --recurse-submodules --shallow-submodules https://github.com/doitsujin/dxvk "$DX/src"
  python3 -I "$HERE/patches/patch_dxvk.py" "$DX/src"
  (cd "$DX/src" && meson setup --cross-file build-win64.txt --buildtype release --strip -Denable_d3d8=false -Denable_d3d9=false -Denable_d3d10=false build >"$DX/build.log" 2>&1 &&
     ninja -C build src/d3d11/d3d11.dll src/dxgi/dxgi.dll >>"$DX/build.log" 2>&1)
  cp "$DX/src/build/src/d3d11/d3d11.dll" "$DX/src/build/src/dxgi/dxgi.dll" "$DX/"
  rm -rf "$DX/src"
  winebuild --builtin "$DX/d3d11.dll" "$DX/dxgi.dll"
  echo "$DX_STAMP" > "$DX/stamp"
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
for d in "$SRC/dm/directmanipulation.dll" "$SRC/dwrite/dwrite.dll" "$DX/d3d11.dll" "$DX/dxgi.dll" $(for d in $FULL_DLLS; do echo "$FULL/$d.dll"; done); do
  rm "$TREE/lib/wine/x86_64-windows/${d##*/}"; cp "$d" "$TREE/lib/wine/x86_64-windows/"
done
for so in $FULL_SOS; do
  rm -f "$TREE/lib/wine/x86_64-unix/${so##*/}"; cp "$FULL/${so##*/}" "$TREE/lib/wine/x86_64-unix/"
done

echo "$VER" > "$OUT/wine-version"
echo "== done: $TREE/bin/wine ($VER + patched directmanipulation, dwrite, $FULL_DLLS, winex11, wineserver, DXVK $DXVK_VER)"
