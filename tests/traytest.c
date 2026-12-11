/* Shell_NotifyIconGetRect: S_OK with a rect while the icon exists, failure once it is deleted (Phoenix's tray check). */
#include <windows.h>
#include <shellapi.h>
#include <stdio.h>

int main(void)
{
    NOTIFYICONDATAW nid = { sizeof(nid) };
    NOTIFYICONIDENTIFIER ident = { sizeof(ident) };
    RECT rc = {0};
    HRESULT before, during, after;
    HWND hwnd = CreateWindowW(L"STATIC", L"traytest", 0, 0, 0, 0, 0, HWND_MESSAGE, NULL, NULL, NULL);

    ident.hWnd = nid.hWnd = hwnd;
    ident.uID = nid.uID = 7;
    nid.uFlags = NIF_ICON | NIF_TIP | NIF_MESSAGE;
    nid.uCallbackMessage = WM_APP;
    nid.hIcon = LoadIconW(NULL, (LPCWSTR)IDI_APPLICATION);
    lstrcpyW(nid.szTip, L"traytest");

    before = Shell_NotifyIconGetRect(&ident, &rc);
    if (!Shell_NotifyIconW(NIM_ADD, &nid)) { printf("NIM_ADD failed\n"); return 1; }
    during = Shell_NotifyIconGetRect(&ident, &rc);
    printf("while added: hr=%#lx rect=%ld,%ld-%ld,%ld\n", during, rc.left, rc.top, rc.right, rc.bottom);
    Shell_NotifyIconW(NIM_DELETE, &nid);
    after = Shell_NotifyIconGetRect(&ident, &rc);
    printf("before add: hr=%#lx, after delete: hr=%#lx\n", before, after);
    if (during == S_OK && rc.right > rc.left && FAILED(before) && FAILED(after) && after != E_NOTIMPL)
    { printf("PASS\n"); return 0; }
    printf("FAIL\n"); return 1;
}
