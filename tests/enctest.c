/* Media Foundation H.264 encoder as a WebRTC-style client uses it: types, ICodecAPI settings, then encode
   60 NV12 frames and check that Annex-B H.264 comes out. Prints the result of every call. */
#define COBJMACROS
#define INITGUID
#include <windows.h>
#include <stdio.h>
#include <mfapi.h>
#include <mfidl.h>
#include <mftransform.h>
#include <mferror.h>
#include <codecapi.h>
#include <icodecapi.h>

/* Not in every codecapi.h */
DEFINE_GUID(LOW_LATENCY_MODE, 0x9c27891a, 0xed7a, 0x40e1, 0x88, 0xe8, 0xb2, 0x27, 0x27, 0xa0, 0x24, 0xee);
#define PACK(a, b) (((UINT64)(a) << 32) | (b))

#define W 1280
#define H 720

static int fails;
static HRESULT check(const char *what, HRESULT hr)
{
    printf("%-44s hr=%#lx%s\n", what, hr, FAILED(hr) ? "  <-- FAILED" : "");
    if (FAILED(hr)) fails++;
    return hr;
}

static void set_codec_value(ICodecAPI *api, const char *name, const GUID *guid, VARTYPE vt, ULONGLONG v)
{
    VARIANT var; char what[64];
    VariantInit(&var); var.vt = vt;
    if (vt == VT_BOOL) var.boolVal = v ? VARIANT_TRUE : VARIANT_FALSE; else var.ullVal = v;
    snprintf(what, sizeof(what), "ICodecAPI::SetValue(%s)", name);
    check(what, ICodecAPI_SetValue(api, guid, &var));
}

int main(void)
{
    MFT_REGISTER_TYPE_INFO out_info = { MFMediaType_Video, MFVideoFormat_H264 };
    IMFActivate **acts = NULL; UINT32 count = 0, i, bytes = 0, frames_out = 0;
    IMFTransform *mft; IMFMediaType *type; ICodecAPI *api = NULL; BYTE first[4] = {0};

    MFStartup(MF_VERSION, MFSTARTUP_FULL);
    check("MFTEnumEx(video encoder, H264)", MFTEnumEx(MFT_CATEGORY_VIDEO_ENCODER,
          MFT_ENUM_FLAG_SYNCMFT | MFT_ENUM_FLAG_SORTANDFILTER, NULL, &out_info, &acts, &count));
    printf("encoders found: %u\n", count);
    if (!count || FAILED(check("ActivateObject", IMFActivate_ActivateObject(acts[0], &IID_IMFTransform, (void **)&mft))))
        return 1;

    MFCreateMediaType(&type);
    IMFMediaType_SetGUID(type, &MF_MT_MAJOR_TYPE, &MFMediaType_Video);
    IMFMediaType_SetGUID(type, &MF_MT_SUBTYPE, &MFVideoFormat_H264);
    IMFMediaType_SetUINT64(type, &MF_MT_FRAME_SIZE, PACK(W, H));
    IMFMediaType_SetUINT64(type, &MF_MT_FRAME_RATE, PACK(30, 1));
    IMFMediaType_SetUINT64(type, &MF_MT_PIXEL_ASPECT_RATIO, PACK(1, 1));
    IMFMediaType_SetUINT32(type, &MF_MT_AVG_BITRATE, 600000);
    IMFMediaType_SetUINT32(type, &MF_MT_INTERLACE_MODE, MFVideoInterlace_Progressive);
    IMFMediaType_SetUINT32(type, &MF_MT_MPEG2_PROFILE, eAVEncH264VProfile_Base);
    check("SetOutputType(H264 1280x720@30)", IMFTransform_SetOutputType(mft, 0, type, 0));
    IMFMediaType_Release(type);

    MFCreateMediaType(&type);
    IMFMediaType_SetGUID(type, &MF_MT_MAJOR_TYPE, &MFMediaType_Video);
    IMFMediaType_SetGUID(type, &MF_MT_SUBTYPE, &MFVideoFormat_NV12);
    IMFMediaType_SetUINT64(type, &MF_MT_FRAME_SIZE, PACK(W, H));
    IMFMediaType_SetUINT64(type, &MF_MT_FRAME_RATE, PACK(30, 1));
    IMFMediaType_SetUINT64(type, &MF_MT_PIXEL_ASPECT_RATIO, PACK(1, 1));
    IMFMediaType_SetUINT32(type, &MF_MT_INTERLACE_MODE, MFVideoInterlace_Progressive);
    check("SetInputType(NV12)", IMFTransform_SetInputType(mft, 0, type, 0));
    IMFMediaType_Release(type);

    if (SUCCEEDED(check("QueryInterface(ICodecAPI)", IMFTransform_QueryInterface(mft, &IID_ICodecAPI, (void **)&api))))
    {
        check("ICodecAPI::IsSupported(MeanBitRate)", ICodecAPI_IsSupported(api, &CODECAPI_AVEncCommonMeanBitRate));
        set_codec_value(api, "RateControlMode=CBR", &CODECAPI_AVEncCommonRateControlMode, VT_UI4, eAVEncCommonRateControlMode_CBR);
        set_codec_value(api, "MeanBitRate", &CODECAPI_AVEncCommonMeanBitRate, VT_UI4, 600000);
        set_codec_value(api, "LowLatencyMode", &LOW_LATENCY_MODE, VT_BOOL, 1);
        set_codec_value(api, "MPVGOPSize", &CODECAPI_AVEncMPVGOPSize, VT_UI4, 3000);
        set_codec_value(api, "DefaultBPictureCount", &CODECAPI_AVEncMPVDefaultBPictureCount, VT_UI4, 0);
    }

    check("ProcessMessage(BEGIN_STREAMING)", IMFTransform_ProcessMessage(mft, MFT_MESSAGE_NOTIFY_BEGIN_STREAMING, 0));
    check("ProcessMessage(START_OF_STREAM)", IMFTransform_ProcessMessage(mft, MFT_MESSAGE_NOTIFY_START_OF_STREAM, 0));

    for (i = 0; i < 60; i++)
    {
        IMFMediaBuffer *buf; IMFSample *s; BYTE *p; HRESULT hr;
        MFCreateMemoryBuffer(W * H * 3 / 2, &buf);
        IMFMediaBuffer_Lock(buf, &p, NULL, NULL);
        memset(p, (i * 4) & 0xff, W * H); memset(p + W * H, 128, W * H / 2);   /* a gray ramp */
        IMFMediaBuffer_Unlock(buf); IMFMediaBuffer_SetCurrentLength(buf, W * H * 3 / 2);
        MFCreateSample(&s); IMFSample_AddBuffer(s, buf);
        IMFSample_SetSampleTime(s, i * 333333LL); IMFSample_SetSampleDuration(s, 333333);
        if (i == 0 && api) set_codec_value(api, "ForceKeyFrame", &CODECAPI_AVEncVideoForceKeyFrame, VT_UI4, 1);
        hr = IMFTransform_ProcessInput(mft, 0, s, 0);
        if (FAILED(hr) && hr != MF_E_NOTACCEPTING) { check("ProcessInput", hr); break; }
        for (;;)
        {
            MFT_OUTPUT_STREAM_INFO info; MFT_OUTPUT_DATA_BUFFER out = {0}; DWORD status; IMFMediaBuffer *ob; DWORD len;
            IMFTransform_GetOutputStreamInfo(mft, 0, &info);
            MFCreateSample(&out.pSample); MFCreateMemoryBuffer(info.cbSize ? info.cbSize : 4 << 20, &ob);
            IMFSample_AddBuffer(out.pSample, ob);
            hr = IMFTransform_ProcessOutput(mft, 0, 1, &out, &status);
            if (SUCCEEDED(hr))
            {
                IMFMediaBuffer_GetCurrentLength(ob, &len); bytes += len; frames_out++;
                if (frames_out == 1) { IMFMediaBuffer_Lock(ob, &p, NULL, NULL); memcpy(first, p, 4); IMFMediaBuffer_Unlock(ob); }
            }
            IMFMediaBuffer_Release(ob); IMFSample_Release(out.pSample);
            if (FAILED(hr)) { if (hr != MF_E_TRANSFORM_NEED_MORE_INPUT) check("ProcessOutput", hr); break; }
        }
        IMFSample_Release(s); IMFMediaBuffer_Release(buf);
    }
    printf("encoded frames=%u bytes=%u first=%02x %02x %02x %02x\n", frames_out, bytes, first[0], first[1], first[2], first[3]);
    if (!frames_out || first[2] > 1) fails++;
    printf(fails ? "FAIL (%d)\n" : "PASS\n", fails);
    return !!fails;
}
