#!/usr/bin/env python3
# Patches Wine's gdi32 sources (source tree root given as argv[1]) for Discord Phoenix.
import os, sys

d = os.path.join(sys.argv[1], 'dlls', 'gdi32')
spec_path, c_path = os.path.join(d, 'gdi32.spec'), os.path.join(d, 'objects.c')
spec, src = open(spec_path).read(), open(c_path).read()

# gdi32 didn't export D3DKMT[GS]etProcessSchedulingPriorityClass, so Discord's helper that raises GPU priority
# for camera capture hit Wine's "unimplemented function" abort and a crash dialog. Export them; setting is refused
# (Phoenix already handles a refused priority raise), and reading reports normal priority.
code = '''
/***********************************************************************
 *           D3DKMTSetProcessSchedulingPriorityClass    (GDI32.@)
 */
NTSTATUS WINAPI D3DKMTSetProcessSchedulingPriorityClass( HANDLE process, INT priority )
{
    FIXME( "process %p, priority %d: GPU scheduling priority is not supported\\n", process, priority );
    return STATUS_NOT_SUPPORTED;
}

/***********************************************************************
 *           D3DKMTGetProcessSchedulingPriorityClass    (GDI32.@)
 */
NTSTATUS WINAPI D3DKMTGetProcessSchedulingPriorityClass( HANDLE process, INT *priority )
{
    TRACE( "process %p, priority %p\\n", process, priority );
    if (!priority) return STATUS_INVALID_PARAMETER;
    *priority = 2;  /* D3DKMT_SCHEDULINGPRIORITYCLASS_NORMAL */
    return STATUS_SUCCESS;
}
'''
if 'D3DKMTSetProcessSchedulingPriorityClass' in spec:
    print("gdi32: scheduling priority exports already present")
    sys.exit()
if '#include "ntstatus.h"' not in src:
    print("gdi32: objects.c changed upstream, leaving it (Discord's GPU priority helper may crash)")
    sys.exit()
spec = spec.rstrip('\n') + ('\n@ stdcall D3DKMTGetProcessSchedulingPriorityClass(ptr ptr)'
                            '\n@ stdcall D3DKMTSetProcessSchedulingPriorityClass(ptr long)\n')
open(spec_path, 'w').write(spec)
open(c_path, 'w').write(src.rstrip('\n') + '\n' + code)
print("gdi32: D3DKMT[GS]etProcessSchedulingPriorityClass exported")
