# Turn Wine's E_NOTIMPL "control" stubs in directmanipulation.c into S_OK no-ops.
import re, sys
src_path = out_path = sys.argv[1]
src = open(src_path).read()
noop = """direct_manip_Activate direct_manip_Deactivate viewport_Enable viewport_Disable
viewport_SetContact viewport_ReleaseContact viewport_ReleaseAllContacts viewport_SetViewportTransform
viewport_SyncDisplayTransform viewport_AddConfiguration viewport_RemoveConfiguration viewport_SetManualGesture
viewport_SetChaining viewport_RemoveEventHandler viewport_SetInputMode viewport_SetUpdateMode viewport_Stop
viewport_Abandon viewport_RemoveAllBehaviors viewport_ZoomToRect update_manager_UnregisterWaitHandleCallback
update_manager_Update primary_SetSnapInterval primary_SetSnapPoints primary_SetSnapType primary_SetSnapCoordinate
primary_SetZoomBoundaries primary_SetHorizontalAlignment primary_SetVerticalAlignment""".split()
cookie = ["viewport_AddEventHandler", "update_manager_RegisterWaitHandleCallback"]
done = []
def fix(name, extra=""):
    global src
    m = re.search(r"WINAPI " + name + r"\(.*?\n\}", src, re.S)
    if not m or m.group(0).count("return E_NOTIMPL;") != 1:
        return  # gone or already implemented upstream
    body = m.group(0)
    src = src[:m.start()] + body.replace("return E_NOTIMPL;", extra + "return S_OK;") + src[m.end():]
    done.append(name)
for n in noop: fix(n)
for n in cookie: fix(n, "if (cookie) *cookie = 1;\n    ")
open(out_path, "w").write(src)
print(len(done), "stubs now return S_OK")
