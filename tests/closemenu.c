/* Close an open popup menu (class #32768) by posting Escape to it. */
#include <windows.h>
#include <stdio.h>
int main(void)
{
    HWND m = FindWindowW(L"#32768", NULL);
    printf("menu window %p visible=%d\n", m, m ? IsWindowVisible(m) : 0);
    if (m) PostMessageW(m, WM_KEYDOWN, VK_ESCAPE, 0);
    return 0;
}
