#!/usr/bin/env python3
# Patches Wine's winegstreamer sources (source tree root given as argv[1]) for Discord Phoenix.
import os, re, sys

path = os.path.join(sys.argv[1], 'dlls', 'winegstreamer', 'video_encoder.c')
src = open(path).read()

# The H.264 encoder's ICodecAPI was all E_NOTIMPL stubs. Clients set rate control, bitrate, low latency and GOP
# through it while setting up the encoder (Phoenix gave up with "Not implemented.", so camera video never left
# the machine). Accept and keep the common settings. They aren't passed to GStreamer yet: the bitrate comes from
# the output type's MF_MT_AVG_BITRATE and keyframes from the encoder's own GOP.
MARK = 'codec_api_settings[]'
settings = '''
DEFINE_GUID(codecapi_low_latency_mode, 0x9c27891a, 0xed7a, 0x40e1, 0x88, 0xe8, 0xb2, 0x27, 0x27, 0xa0, 0x24, 0xee);
DEFINE_GUID(codecapi_num_worker_threads, 0xb0c8bf60, 0x16f7, 0x4951, 0xa3, 0x0b, 0x1d, 0xb1, 0x60, 0x92, 0x93, 0xd6);
DEFINE_GUID(codecapi_adaptive_mode, 0x4419b185, 0xda1f, 0x4f53, 0xbc, 0x76, 0x09, 0x7d, 0x0c, 0x1e, 0xfb, 0x1e);

/* ponytail: settings are kept and acknowledged only; pass bitrate and forced keyframes to GStreamer when needed */
static const GUID *const codec_api_settings[] =
{
    &CODECAPI_AVEncCommonRateControlMode, &CODECAPI_AVEncCommonMeanBitRate, &CODECAPI_AVEncCommonMaxBitRate,
    &CODECAPI_AVEncCommonBufferSize, &CODECAPI_AVEncCommonQuality, &CODECAPI_AVEncCommonQualityVsSpeed,
    &codecapi_low_latency_mode, &CODECAPI_AVEncMPVGOPSize, &CODECAPI_AVEncMPVDefaultBPictureCount,
    &CODECAPI_AVEncVideoForceKeyFrame, &CODECAPI_AVEncH264CABACEnable, &CODECAPI_AVEncVideoEncodeQP,
    &CODECAPI_AVEncVideoMinQP, &CODECAPI_AVEncVideoMaxQP, &codecapi_num_worker_threads, &codecapi_adaptive_mode,
    &CODECAPI_AVEncVideoContentType,
};
#define CODEC_API_SETTINGS_COUNT 17
C_ASSERT(ARRAY_SIZE(codec_api_settings) == CODEC_API_SETTINGS_COUNT);

static int codec_api_find(const GUID *api)
{
    unsigned int i;
    for (i = 0; i < ARRAY_SIZE(codec_api_settings); ++i)
        if (IsEqualGUID(api, codec_api_settings[i])) return i;
    return -1;
}
'''
funcs = {
    'IsSupported': '''static HRESULT WINAPI codec_api_IsSupported(ICodecAPI *iface, const GUID *api)
{
    TRACE("iface %p, api %s.\\n", iface, debugstr_guid(api));
    if (codec_api_find(api) >= 0) return S_OK;
    FIXME("Unsupported api %s.\\n", debugstr_guid(api));
    return E_NOTIMPL;
}''',
    'IsModifiable': '''static HRESULT WINAPI codec_api_IsModifiable(ICodecAPI *iface, const GUID *api)
{
    TRACE("iface %p, api %s.\\n", iface, debugstr_guid(api));
    if (codec_api_find(api) >= 0) return S_OK;
    FIXME("Unsupported api %s.\\n", debugstr_guid(api));
    return E_NOTIMPL;
}''',
    'GetValue': '''static HRESULT WINAPI codec_api_GetValue(ICodecAPI *iface, const GUID *api, VARIANT *value)
{
    struct video_encoder *encoder = impl_from_ICodecAPI(iface);
    int i = codec_api_find(api);

    TRACE("iface %p, api %s, value %p.\\n", iface, debugstr_guid(api), value);

    if (i < 0)
    {
        FIXME("Unsupported api %s.\\n", debugstr_guid(api));
        return E_NOTIMPL;
    }
    if (!value) return E_POINTER;
    if (encoder->codec_values[i].vt == VT_EMPTY) return E_FAIL;
    *value = encoder->codec_values[i];
    return S_OK;
}''',
    'SetValue': '''static HRESULT WINAPI codec_api_SetValue(ICodecAPI *iface, const GUID *api, VARIANT *value)
{
    struct video_encoder *encoder = impl_from_ICodecAPI(iface);
    int i = codec_api_find(api);

    TRACE("iface %p, api %s, value %p.\\n", iface, debugstr_guid(api), value);

    if (i < 0)
    {
        FIXME("Unsupported api %s.\\n", debugstr_guid(api));
        return E_NOTIMPL;
    }
    if (!value) return E_POINTER;
    switch (value->vt)
    {
    case VT_BOOL: case VT_I4: case VT_UI4: case VT_I8: case VT_UI8: case VT_R8:
        encoder->codec_values[i] = *value;   /* scalars only, so a plain copy owns nothing */
        return S_OK;
    default:
        return E_INVALIDARG;
    }
}''',
    'SetAllDefaults': '''static HRESULT WINAPI codec_api_SetAllDefaults(ICodecAPI *iface)
{
    struct video_encoder *encoder = impl_from_ICodecAPI(iface);

    TRACE("iface %p.\\n", iface);
    memset(encoder->codec_values, 0, sizeof(encoder->codec_values));
    return S_OK;
}''',
}

if MARK in src:
    print("winegstreamer: ICodecAPI already implemented")
    sys.exit()

struct_old = '    ICodecAPI ICodecAPI_iface;\n    LONG refcount;\n'
anchor = 'static inline struct video_encoder *impl_from_IMFTransform'
ok = src.count(struct_old) == 1 and src.count(anchor) == 1 and src.count('#include "initguid.h"\n') == 1
bodies = {}
for name in funcs:
    m = re.search(r'static HRESULT WINAPI codec_api_%s\(.*?\n\{\n.*?\n\}' % name, src, re.S)
    ok = ok and m is not None and 'E_NOTIMPL' in m.group(0)
    bodies[name] = m
if not ok:
    print("winegstreamer: video_encoder.c changed upstream, leaving it (camera video may not send)")
    sys.exit()

for name, m in sorted(bodies.items(), key=lambda kv: -kv[1].start()):   # back to front keeps offsets valid
    src = src[:m.start()] + funcs[name] + src[m.end():]
src = src.replace(struct_old, '    ICodecAPI ICodecAPI_iface;\n    LONG refcount;\n    VARIANT codec_values[CODEC_API_SETTINGS_COUNT];\n', 1)
src = src.replace('struct video_encoder\n{', settings.lstrip('\n') + '\nstruct video_encoder\n{', 1)
# CODECAPI_* come from codecapi.h. video_decoder.c already defines them, so include it before initguid.h here.
src = src.replace('#include "initguid.h"\n', '#include "codecapi.h"\n\n#include "initguid.h"\n', 1)
open(path, "w").write(src)
print("winegstreamer: H.264 encoder ICodecAPI settings accepted")
