#!/usr/bin/env python3
# Patches Wine's shell32 sources (source tree root given as argv[1]) for Discord Phoenix.
import os, sys

path = os.path.join(sys.argv[1], 'dlls', 'shell32', 'systray.c')
src = open(path).read()

# Shell_NotifyIconGetRect was a stub returning E_NOTIMPL. Phoenix uses it to check that its tray icon exists,
# so it decided it had no icon and ignored right-clicks (no tray menu). Explorer already answers "does this
# icon exist" for a no-op NIM_MODIFY. Wine doesn't know where the host tray draws the icon, so report a
# small-icon rect at the cursor, which is over the icon when apps ask during a click.
old = '''HRESULT WINAPI Shell_NotifyIconGetRect(const NOTIFYICONIDENTIFIER* identifier, RECT* icon_location)
{
    FIXME("stub (%p) (%p)\\n", identifier, icon_location);
    return E_NOTIMPL;
}'''
new = '''HRESULT WINAPI Shell_NotifyIconGetRect(const NOTIFYICONIDENTIFIER* identifier, RECT* icon_location)
{
    NOTIFYICONDATAW nid = { sizeof(nid) };
    int cx = GetSystemMetrics(SM_CXSMICON), cy = GetSystemMetrics(SM_CYSMICON);
    POINT pt;

    TRACE("(%p) (%p)\\n", identifier, icon_location);

    if (!identifier || !icon_location || identifier->cbSize < sizeof(*identifier)) return E_INVALIDARG;

    nid.hWnd = identifier->hWnd;
    nid.uID = identifier->uID;
    if (!IsEqualGUID(&identifier->guidItem, &GUID_NULL))
    {
        nid.uFlags = NIF_GUID;
        nid.guidItem = identifier->guidItem;
    }
    if (!Shell_NotifyIconW(NIM_MODIFY, &nid)) return E_FAIL;  /* no such icon */

    /* ponytail: the host tray's real icon position is unknown here; the cursor is on it during a click */
    GetCursorPos(&pt);
    SetRect(icon_location, pt.x - cx / 2, pt.y - cy / 2, pt.x + (cx + 1) / 2, pt.y + (cy + 1) / 2);
    return S_OK;
}'''
if "the host tray's real icon position is unknown" in src:
    print("shell32: Shell_NotifyIconGetRect already implemented")
elif src.count(old) == 1:
    open(path, "w").write(src.replace(old, new, 1))
    print("shell32: Shell_NotifyIconGetRect implemented")
else:
    print("shell32: Shell_NotifyIconGetRect changed upstream, leaving it (tray menus may not open)")
