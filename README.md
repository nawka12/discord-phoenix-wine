# Discord Phoenix on Linux (Wine)

Discord Phoenix, the Rust/GPUI rewrite of the Discord desktop client, ships only for Windows and macOS. This repo runs
the Windows build under Wine. It uses the distro's Wine plus a few patched modules, built into a private tree that
only Phoenix uses. Your system Wine and other prefixes are left alone.

## What gets patched

| Module | Problem in stock Wine | Fix |
|---|---|---|
| `directmanipulation.dll` | Activate, Enable, SetContact and similar control methods return `E_NOTIMPL` | They are no-ops that return `S_OK` |
| `dwrite.dll` | `IDWriteFontSet1::GetMatchingFonts` and `IDWriteFontFallbackBuilder::AddMappings` are stubs | Implemented |
| | A fallback with no locale entry dereferences NULL | Treated as "no mapping" |
| | Emoji are invisible: color runs report `glyphImageFormat` NONE, and asking for SVG/PNG with COLR fails | Runs report COLR / TrueType formats, and unsupported formats fall back to COLR |
| | Spaces at line ends are left out of glyph runs, so words run together | Trailing whitespace stays in the runs, as on Windows |
| | System font fallback has no rows for emoji, many symbol blocks, math letters (𝗯𝗼𝗹𝗱 bot text), enclosed letters, IPA and CJK radicals, so those show as boxes | Rows added (Twemoji, Noto). A row may list 16 families instead of 4 |
| `wineserver` | Shared D3D11 fences can't be opened, so DXVK throws and Phoenix exits when a video plays | D3DKMT sync objects hand out their fd |
| `shell32.dll` | `Shell_NotifyIconGetRect` is a stub, so Phoenix thinks its tray icon is missing and ignores right-clicks | Implemented |
| `winegstreamer.dll` | The H.264 encoder's `ICodecAPI` returns `E_NOTIMPL`, so Phoenix finds no video encoder and camera video is never sent | Common settings are accepted (not yet passed on to GStreamer) |
| `propsys.dll` | `VariantToUInt32` and the other scalar `VariantTo*` functions are stubs, so Phoenix's encoder probe crashes | Implemented |
| `gdi32.dll` | `D3DKMTSetProcessSchedulingPriorityClass` isn't exported, so Discord's GPU priority helper crashes | Exported. Setting a priority is refused, which Phoenix handles |
| `winex11.so` | Under XWayland, reading the screen gives a black picture, so a shared screen is black | Screen reads come from a desktop-portal screencast (see below) |
| `user32.dll` | `GetCursorInfo` returns a cursor from another process or none, so Phoenix's capture fails whenever Discord isn't in front | Reports no cursor during the screencast; the portal's frames already show the pointer |
| `d3d11.dll`, `dxgi.dll` (DXVK 3.2.1) | `VideoProcessorBlt` from RGB to NV12 copies R, G, B into Cr, Y, Cb, so Phoenix's own screen-share preview is green | The blit converts with the BT.601 or BT.709 matrix, limited or full range, from the output color space |

The patches are Python scripts in `patches/`. Each finds the code it changes in the fetched Wine (or DXVK) sources and
prints a "skipped" line instead of failing if upstream has changed it.

## Requirements

- Wine 11.x installed at `/usr/bin/wine` and `/usr/lib/wine` (Arch layout; tested with 11.23, WoW64). The build uses
  its `winegcc`, `winebuild` and `widl`.
- clang and lld (they cross-compile the PE modules), gcc, make, flex, bison, python3, curl
- To build DXVK: mingw-w64-gcc, meson, ninja, glslang and git
- winetricks (for DXVK)
- `gst-libav`, so Wine decodes H.264 video with FFmpeg rather than OpenH264
- Fonts: `noto-fonts` and `noto-fonts-cjk`
- Nitro, because Phoenix is in Nitro Early Access

## Setup

1. Create the prefix and install DXVK:
   ```sh
   export WINEPREFIX=~/.local/share/wineprefixes/discord-win
   wineboot -i
   winetricks -q dxvk
   ```
2. Install Discord in the prefix with `wine DiscordSetup.exe` (from discord.com/download). Sign in, then turn on
   Settings › Phoenix. Discord downloads `phoenix-<version>/` next to `app-<version>/`.
3. Add a COLR emoji font. Wine can't draw Noto Color Emoji, which is a bitmap (CBDT) font.
   ```sh
   curl -L -o "$WINEPREFIX/drive_c/windows/Fonts/TwemojiMozilla.ttf" \
     https://github.com/mozilla/twemoji-colr/releases/download/v0.7.0/Twemoji.Mozilla.ttf
   wine reg add 'HKLM\Software\Microsoft\Windows NT\CurrentVersion\Fonts' \
     /v 'Twemoji Mozilla (TrueType)' /d TwemojiMozilla.ttf /f
   ```
4. Build the patched Wine tree. This takes several minutes the first time:
   ```sh
   ./build.sh
   ```
5. Install the launcher and menu entry, then start "Discord Phoenix" from the menu or run `discord-phoenix`:
   ```sh
   ./install.sh
   ```

## How it works

`build.sh` reads `wine --version` and fetches the matching sources:

- **Small modules** (`directmanipulation`, `dwrite`): it fetches just their source files from WineHQ, patches them,
  and builds them with `winegcc`.
- **wineserver, the DLLs in `FULL_DLLS`** (shell32, winegstreamer, propsys, gdi32, user32) **and winex11.so**: it
  downloads the release tarball, configures it and builds only those targets.
  The result is cached in `full/<version>/`.
- **DXVK**: it clones the DXVK release, patches it, and cross-builds `d3d11.dll` and `dxgi.dll` with MinGW. They are
  marked as Wine builtins and cached in `dxvk/`.

Everything else in the private tree links to the system Wine. The private tree's DXVK replaces Wine's own `d3d11` and
`dxgi`. Build output goes to
`~/.local/share/wineprefixes/discord-win-dlls`; set `DISCORD_PHOENIX_WINE` to change that.

What the launcher (`discord-phoenix`) does:

- Rebuilds the tree when the system Wine version changes. If the build fails, it falls back to stock Wine.
- Sets `GPUI_DISABLE_DIRECT_COMPOSITION=1`, because Wine has no DirectComposition.
- Sets `WINEDLLOVERRIDES=d3d11,dxgi=b` when it runs the private tree, so the patched DXVK is used instead of the
  prefix's native one (winetricks' DXVK, which is still used by everything else in the prefix).
- Sets `GST_PLUGIN_FEATURE_RANK=qtdemux:NONE`, so that Wine's Media Foundation can't open MP4s. Phoenix draws Media
  Foundation's video frames solid green, while its own player draws through the CPU and works.
- Clears Phoenix's boot-failure markers. Otherwise one failed start sends every later launch to the Electron client.
- Runs the newest `phoenix-*` build directly.
- Logs to `~/.cache/discord-phoenix.log`.

The patched wineserver is used only if Phoenix starts the prefix's server. If something else in that prefix already
started the system wineserver, the video fix doesn't apply until that server exits.

## Screen sharing

XWayland can't show Wine the Wayland desktop. When Phoenix starts sharing the screen, the patched winex11 starts
`discord-phoenix-screencast`. The helper asks the desktop portal for a screencast: KDE shows its screen picker the first
time, and the choice is remembered. It keeps the newest frame in `$XDG_RUNTIME_DIR/discord-phoenix-screen`, where Wine
reads it. It exits 15 s after Phoenix stops reading, which also turns off the desktop's sharing indicator. It logs to
`~/.cache/discord-phoenix-screencast.log`. It needs `python-gobject` and `gst-plugin-pipewire`.

## Tests

`tests/` has small Win32 programs, each a regression check for one fix:

| Program | Checks |
|---|---|
| `fancytest` | Prints the fallback font for 36 code points; `NOTDEF` means a box |
| `layouttest` | Prints the glyph runs of mixed strings, as GPUI sees them |
| `fencetest` | Shares an `ID3D11Fence` between two devices |
| `vptest` | `VideoProcessorBlt` from BGRA to NV12 gives the BT.709 limited-range Y, U and V (use `-ld3d11 -ldxgi -luuid`; run with `WINEDLLOVERRIDES=d3d11,dxgi=b`) |
| `traytest` | `Shell_NotifyIconGetRect` succeeds while an icon exists and fails after it's deleted |
| `enctest` | The Media Foundation H.264 encoder takes `ICodecAPI` settings and encodes 60 frames |
| `camtest` | Lists cameras through Media Foundation and DirectShow |
| `varianttest` | `VariantToUInt32`, `VariantToBoolean` and `VariantToInt64` conversions |
| `screentest` | The screen reads back with content across the whole screen, and Wine's cursor is hidden (shows the screen picker on first run) |
| `closemenu` | Helper: closes an open popup menu |

```sh
cd tests
winegcc -b x86_64-windows -mconsole -o fancytest.exe fancytest.c -ldwrite   # fencetest: -ld3d11, traytest: -lshell32, enctest: see its header
WINEPREFIX=~/.local/share/wineprefixes/discord-win ~/.local/share/wineprefixes/discord-win-dlls/wine/bin/wine fancytest.exe
```

## Known issues

- MP4s that store many seconds of audio before the first video frame fail with "This video couldn't be played", or
  freeze on one frame while the audio plays. Phoenix's own player reads files in order and starves the video.
- Voice, camera video and sharing the entire screen work.
- The screen share assumes a desktop scale of 100%. To pick a different screen, delete
  `~/.local/state/discord-phoenix/screencast-token`.
- Camera video stays at the bitrate it starts with, and a new viewer may wait up to about 3 s for a picture.
- Wine delivers some window messages re-entrantly, and GPUI then logs "RefCell already borrowed". A few input events
  may be dropped.
- Direct Manipulation is only stubbed, so touchpad scrolling uses plain wheel events.
- The tray menu opens. Closing it by clicking outside it is untested under Wayland; Esc closes it.

## License

LGPL-2.1-or-later, the same as Wine. The patches change Wine code. See `LICENSE`.
