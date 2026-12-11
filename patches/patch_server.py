#!/usr/bin/env python3
# Patches Wine's server sources (dir given as argv[1]) for Discord Phoenix.
import os, sys

srcdir = sys.argv[1]
path = os.path.join(srcdir, 'server', 'd3dkmt.c')
src = open(path).read()

# Shared D3DKMT sync objects (D3D11/D3D12 fences, Vulkan timeline semaphores) keep the exporter's unix fd, but
# their object ops had no get_fd, so every import failed with STATUS_OBJECT_TYPE_MISMATCH. DXVK then threw
# "Failed to import timeline semaphore" out of OpenSharedFence and Phoenix died when a video started playing.
# Their destroy also never released that fd.
edits = [
    ('''    struct d3dkmt_object *object = (struct d3dkmt_object *)obj;
    assert( obj->ops == &d3dkmt_object_ops );

    if (object->fd) return (struct fd *)grab_object( object->fd );''',
     '''    struct d3dkmt_object *object = (struct d3dkmt_object *)obj;
    assert( obj->ops == &d3dkmt_object_ops || obj->ops == &d3dkmt_sync_ops );

    if (object->fd) return (struct fd *)grab_object( object->fd );'''),
    ('''    .dump    = d3dkmt_sync_dump,
    .destroy = d3dkmt_sync_destroy,''',
     '''    .dump    = d3dkmt_sync_dump,
    .get_fd  = d3dkmt_object_get_fd,
    .destroy = d3dkmt_sync_destroy,'''),
    ('''    if (sync->base.global) free_object_handle( sync->base.global );
    free( sync->base.runtime );''',
     '''    if (sync->base.global) free_object_handle( sync->base.global );
    if (sync->base.fd) release_object( sync->base.fd );
    free( sync->base.runtime );'''),
]
if "obj->ops == &d3dkmt_sync_ops );\n\n    if (object->fd)" in src:
    print("server: sync objects already hand out their fd")
elif all(src.count(old) == 1 for old, _ in edits):
    for old, new in edits:
        src = src.replace(old, new, 1)
    open(path, "w").write(src)
    print("server: shared sync objects hand out their fd")
else:
    print("server: d3dkmt code moved, leaving it (fence sharing may still fail)")
