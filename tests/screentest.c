/* Screen capture the way Phoenix's GDI path does it: BitBlt the screen DC into a DIB, then report how much of it
 * isn't black, overall and per 4x4 grid cell. Prints statistics only, never the picture. Under XWayland without
 * the screencast patch it's 0%. The first run shows the desktop's screen-share picker. */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>

int main(int argc, char **argv)
{
    int w = GetSystemMetrics(SM_CXSCREEN), h = GetSystemMetrics(SM_CYSCREEN), i, round, rounds = argc > 1 ? atoi(argv[1]) : 10;
    BITMAPINFO bi = {{ sizeof(bi.bmiHeader), w, -h, 1, 32, BI_RGB }};
    HDC screen = GetDC(NULL), mem = CreateCompatibleDC(screen);
    DWORD *px; double lit = 0;
    CURSORINFO ci = { sizeof(ci) };
    BOOL hidden;
    HBITMAP bmp = CreateDIBSection(mem, &bi, DIB_RGB_COLORS, (void **)&px, NULL, 0);

    SelectObject(mem, bmp);
    for (round = 0; round < rounds; round++)  /* the first reads start the helper; give it time to get frames */
    {
        DWORD start = GetTickCount(), n = 0;
        BitBlt(mem, 0, 0, w, h, screen, 0, 0, SRCCOPY);
        for (i = 0; i < w * h; i++) n += (px[i] & 0xffffff) != 0;
        lit = 100.0 * n / (w * h);
        printf("round %d: %dx%d, %.1f%% not black, %lu ms\n", round, w, h, lit, GetTickCount() - start);
        if (lit > 1) break;
        Sleep(1000);
    }
    for (i = 0; i < 16; i++)  /* a part that stays black would mean the frame is mapped onto the wrong area */
    {
        int x, y, n = 0, cw = w / 4, ch = h / 4;
        for (y = i / 4 * ch; y < (i / 4 + 1) * ch; y++)
            for (x = i % 4 * cw; x < (i % 4 + 1) * cw; x++) n += (px[y * w + x] & 0xffffff) != 0;
        printf("%5.1f%%%s", 100.0 * n / (cw * ch), i % 4 == 3 ? "\n" : " ");
    }
    /* the screencast frames carry the real pointer: Phoenix must not draw Wine's (often foreign) cursor on top */
    GetCursorInfo(&ci);
    hidden = !(ci.flags & CURSOR_SHOWING) && !ci.hCursor;
    printf("GetCursorInfo: flags=%#lx cursor=%p (%s)\n", ci.flags, ci.hCursor, hidden ? "hidden" : "shown");
    printf(lit > 1 && hidden ? "PASS\n" : "FAIL\n");
    return !(lit > 1 && hidden);
}
