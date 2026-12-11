#!/usr/bin/env python3
# Patches Wine's user32 sources (source tree root given as argv[1]) for Discord Phoenix.
import os, sys

d = os.path.join(sys.argv[1], 'dlls', 'user32')
spec_path, c_path = os.path.join(d, 'user32.spec'), os.path.join(d, 'input.c')
spec, src = open(spec_path).read(), open(c_path).read()

# Screen sharing paused whenever Discord wasn't in front: GetCursorInfo returns the foreground window's cursor,
# which then belongs to another process (Wine cursors are per process) or is NULL, so Phoenix's capture failed
# drawing it ("Invalid cursor handle") and gave up. With the screencast (DISCORD_PHOENIX_SCREENCAST), frames
# already show the real pointer, so report none: that also avoids a second, stale pointer in the share.
code = '''
/***********************************************************************
 *		GetCursorInfo (USER32.@)
 */
BOOL WINAPI GetCursorInfo( CURSORINFO *info )
{
    static int screencast = -1;

    if (!NtUserGetCursorInfo( info )) return FALSE;
    if (screencast == -1) screencast = GetEnvironmentVariableW( L"DISCORD_PHOENIX_SCREENCAST", NULL, 0 ) != 0;
    if (screencast)
    {
        info->flags = 0;
        info->hCursor = 0;
    }
    return TRUE;
}
'''
OLD = '@ stdcall GetCursorInfo(ptr) NtUserGetCursorInfo'
if 'BOOL WINAPI GetCursorInfo(' in src:
    print("user32: GetCursorInfo already patched")
    sys.exit()
if spec.count(OLD) != 1:
    print("user32: GetCursorInfo changed upstream, leaving it (screen sharing may pause)")
    sys.exit()
open(spec_path, 'w').write(spec.replace(OLD, '@ stdcall GetCursorInfo(ptr)'))
open(c_path, 'w').write(src.rstrip('\n') + '\n' + code)
print("user32: GetCursorInfo hides Wine's cursor while the screencast is in use")
