#!/usr/bin/env python3
# Patches Wine's winex11 sources (source tree root given as argv[1]) for Discord Phoenix.
import os, sys

path = os.path.join(sys.argv[1], 'dlls', 'winex11.drv', 'bitblt.c')
src = open(path).read()

# Screen sharing showed a black screen: Phoenix copies the screen through GDI, which reads the X root window,
# and under XWayland that window has no picture of the (Wayland) desktop. When DISCORD_PHOENIX_SCREENCAST names
# the helper (the launcher sets it), reads of the root window come from the frames the helper leaves in
# $XDG_RUNTIME_DIR/discord-phoenix-screen (an xdg-desktop-portal screencast). A share starting starts the helper.
code = r'''
/* Discord Phoenix screen sharing: see discord-phoenix-screencast for the writer of this layout. */
struct screencast_header
{
    UINT   magic, seq;              /* seq is odd while a frame is being written */
    UINT   width, height, stride;   /* BGRx frame */
    INT    x, y;                    /* the screen area the frame shows, in X root coordinates */
    UINT   area_width, area_height, pad;
    UINT64 alive_ms;                /* CLOCK_MONOTONIC, refreshed by the helper while it runs */
    UINT64 read_ms;                 /* CLOCK_MONOTONIC, refreshed here; the helper stops when it gets old */
};
#define SCREENCAST_MAGIC 0x43535044

static UINT64 monotonic_ms(void)
{
    struct timespec ts;
    clock_gettime( CLOCK_MONOTONIC, &ts );
    return (UINT64)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

static void start_screencast_helper( const char *helper )
{
    char *argv[] = { (char *)"/bin/sh", (char *)"-c", (char *)"setsid \"$0\" </dev/null >/dev/null 2>&1 &",
                     (char *)helper, NULL };
    pid_t pid;
    if (!posix_spawn( &pid, "/bin/sh", NULL, NULL, argv, environ )) waitpid( pid, NULL, 0 );
}

static XImage *get_screencast_image( int x, int y, unsigned int width, unsigned int height, int depth )
{
    static UINT64 last_call;
    const char *helper = getenv( "DISCORD_PHOENIX_SCREENCAST" ), *dir = getenv( "XDG_RUNTIME_DIR" );
    UINT64 now = monotonic_ms(), prev = last_call;
    struct screencast_header *hdr = MAP_FAILED;
    struct stat st;
    char path[4096];
    UINT *data = NULL, *cols, seq, row, col, tries;
    int fd;

    if (!helper || !dir) return NULL;
    last_call = now;
    snprintf( path, sizeof(path), "%s/discord-phoenix-screen", dir );
    if ((fd = open( path, O_RDWR | O_CLOEXEC )) != -1)
    {
        if (!fstat( fd, &st ) && st.st_size >= sizeof(*hdr))
            hdr = mmap( NULL, st.st_size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0 );
        close( fd );
    }
    if (hdr == MAP_FAILED || hdr->magic != SCREENCAST_MAGIC || now - hdr->alive_ms >= 2000)
    {
        if (now - prev > 5000) start_screencast_helper( helper );  /* a share is starting */
        if (hdr != MAP_FAILED) munmap( hdr, st.st_size );
        return NULL;
    }

    /* The helper rewrites the header while we read: work from one copy of it per attempt. */
    if ((data = malloc( width * height * 4 + width * sizeof(*cols) )))
    {
        const BYTE *pixels = (const BYTE *)(hdr + 1);
        const volatile struct screencast_header *live = hdr;
        cols = data + width * height;
        hdr->read_ms = now;
        /* Wait out a frame being written (a few ms). Never fall back to the black root window here: that
         * showed as blinking. After ~50 ms take the frame as it is; a torn frame isn't noticeable. */
        for (tries = 0; ; tries++)
        {
            UINT fw, fh, stride, aw, ah;
            INT ax, ay;

            seq = __atomic_load_n( &hdr->seq, __ATOMIC_ACQUIRE );
            if ((seq & 1) && tries < 50) { usleep( 1000 ); continue; }
            fw = live->width; fh = live->height; stride = live->stride;
            ax = live->x; ay = live->y; aw = live->area_width; ah = live->area_height;
            if (!fw || !fh || !aw || !ah || stride / 4 < fw || sizeof(*hdr) + (UINT64)stride * fh > st.st_size)
            {
                free( data );
                data = NULL;
                break;
            }
            for (col = 0; col < width; col++)  /* source column per output column; out of range: black */
                cols[col] = ((INT64)x + col - ax) * fw / aw;
            for (row = 0; row < height; row++)
            {
                INT64 sy = ((INT64)y + row - ay) * fh / ah;
                UINT *out = data + row * width;
                const UINT *line;
                if (sy < 0 || sy >= fh) { memset( out, 0, width * 4 ); continue; }
                line = (const UINT *)(pixels + sy * stride);
                for (col = 0; col < width; col++)  /* padding byte 0, as XGetImage gives it */
                    out[col] = cols[col] < fw ? line[cols[col]] & 0xffffff : 0;
            }
            if (__atomic_load_n( &hdr->seq, __ATOMIC_ACQUIRE ) == seq || tries >= 50) break;
        }
    }
    munmap( hdr, st.st_size );
    if (!data) return NULL;
    return XCreateImage( gdi_display, default_visual.visual, depth, ZPixmap, 0, (char *)data,
                         width, height, 32, width * 4 );
}

'''

if 'get_screencast_image' in src:
    print("winex11: screencast capture already present")
    sys.exit()
start = src.find('DWORD X11DRV_GetImage( PHYSDEV dev, BITMAPINFO *info,')
old_head = '''    X11DRV_expect_error( gdi_display, XGetImage_handler, NULL );
    image = XGetImage( gdi_display, physdev->drawable,
                       physdev->dc_rect.left + x, physdev->dc_rect.top + y,
                       width, height, AllPlanes, ZPixmap );
    if (X11DRV_check_error())
    {'''
old_tail = '''        XFreePixmap( gdi_display, pixmap );
        XFreeGC( gdi_display, gc );
    }
'''
a = src.find(old_head, start)
b = src.find(old_tail, a) + len(old_tail) if a != -1 else -1
if start == -1 or a == -1 or b < a or '#include <X11/Xlib.h>' not in src:
    print("winex11: X11DRV_GetImage changed upstream, leaving it (screen sharing stays black)")
    sys.exit()
block = ''.join('    ' + l if l.strip() else l for l in src[a:b].splitlines(True))
new = ('''    image = NULL;
    if (physdev->drawable == root_window && format->bits_per_pixel == 32 && vis.blue_mask == 0xff)
        image = get_screencast_image( physdev->dc_rect.left + x, physdev->dc_rect.top + y, width, height, vis.depth );
    if (!image)
    {
''' + block + '    }\n')
src = src[:a] + new + src[b:]
src = src.replace('#include <X11/Xlib.h>', '''#include <fcntl.h>
#include <sched.h>
#include <spawn.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/wait.h>

#include <X11/Xlib.h>''', 1)
src = src.replace('DWORD X11DRV_GetImage( PHYSDEV dev, BITMAPINFO *info,', code.lstrip('\n') + 'DWORD X11DRV_GetImage( PHYSDEV dev, BITMAPINFO *info,', 1)
if 'extern char **environ;' not in src:
    src = src.replace('struct screencast_header\n{', 'extern char **environ;\n\nstruct screencast_header\n{', 1)
open(path, 'w').write(src)
print("winex11: screen capture reads the portal screencast")
