#!/usr/bin/env python3
# Patches Wine's propsys sources (source tree root given as argv[1]) for Discord Phoenix.
import os, re, sys

d = os.path.join(sys.argv[1], 'dlls', 'propsys')
spec_path, c_path = os.path.join(d, 'propsys.spec'), os.path.join(d, 'propvar.c')
spec, src = open(spec_path).read(), open(c_path).read()

# VariantToUInt32 and the other scalar VariantTo* functions were unimplemented stubs, so a caller aborted
# (Phoenix's video-codec-probe.exe, reading H.264 encoder settings, crashed into a Wine error dialog).
# Convert to a PROPVARIANT and reuse the PropVariantTo* function, which handles the same coercions.
TYPES = [('Boolean', 'BOOL'), ('Double', 'DOUBLE'), ('Int16', 'SHORT'), ('Int32', 'LONG'), ('Int64', 'LONGLONG'),
         ('UInt16', 'USHORT'), ('UInt32', 'ULONG'), ('UInt64', 'ULONGLONG')]
code = '''
#define DEFINE_VARIANT_TO(name, type) \\
HRESULT WINAPI VariantTo##name(REFVARIANT var, type *ret) \\
{ \\
    PROPVARIANT propvar; \\
    HRESULT hr; \\
    TRACE("%p, %p.\\n", var, ret); \\
    if (FAILED(hr = VariantToPropVariant(var, &propvar))) return hr; \\
    hr = PropVariantTo##name(&propvar, ret); \\
    PropVariantClear(&propvar); \\
    return hr; \\
}
''' + ''.join(f'DEFINE_VARIANT_TO({n}, {t})\n' for n, t in TYPES)

if 'DEFINE_VARIANT_TO' in src:
    print("propsys: VariantTo* already implemented")
    sys.exit()
todo = [n for n, _ in TYPES if re.search(rf'^@ stub VariantTo{n}$', spec, re.M)]
if len(todo) != len(TYPES) or 'HRESULT WINAPI VariantToPropVariant(' not in src:
    print("propsys: VariantTo* changed upstream, leaving them (video-codec-probe may crash)")
    sys.exit()
for n in todo:
    spec = re.sub(rf'^@ stub VariantTo{n}$', f'@ stdcall VariantTo{n}(ptr ptr)', spec, flags=re.M)
open(spec_path, 'w').write(spec)
open(c_path, 'w').write(src.rstrip('\n') + '\n' + code)
print("propsys: scalar VariantTo* implemented")
