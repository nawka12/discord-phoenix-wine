/* Convert solid BGRA colors to NV12 with the D3D11 video processor (VideoProcessorBlt) and check the Y/U/V values
 * against BT.709 limited-range expectations. Exit code = number of failing cases.
 * Build: winegcc -b x86_64-windows -mconsole -o vptest.exe vptest.c -ld3d11 -ldxgi -luuid */
#define COBJMACROS
#define INITGUID
#include <windows.h>
#include <stdio.h>
#include <string.h>
#include <math.h>
#include <d3d11_1.h>

#define W 64
#define H 64

struct color_case { const char *name; BYTE b, g, r; };

static const struct color_case cases[] = {
    {"black",      0,   0,   0},
    {"dark gray",  51,  51,  51},
    {"white",      255, 255, 255},
    {"red",        0,   0,   255},
    {"green",      0,   255, 0},
    {"blue",       255, 0,   0},
};

int main(void)
{
    D3D_FEATURE_LEVEL fl = D3D_FEATURE_LEVEL_11_1;
    ID3D11Device *dev = NULL; ID3D11DeviceContext *ctx = NULL;
    ID3D11VideoDevice *vdev = NULL; ID3D11VideoContext *vctx = NULL;
    ID3D11Texture2D *input = NULL, *output = NULL, *staging = NULL;
    ID3D11VideoProcessorEnumerator *enumr = NULL;
    ID3D11VideoProcessor *vp = NULL;
    ID3D11VideoProcessorInputView *iv = NULL;
    ID3D11VideoProcessorOutputView *ov = NULL;
    D3D11_TEXTURE2D_DESC desc;
    D3D11_VIDEO_PROCESSOR_CONTENT_DESC cdesc;
    D3D11_VIDEO_PROCESSOR_INPUT_VIEW_DESC ivdesc;
    D3D11_VIDEO_PROCESSOR_OUTPUT_VIEW_DESC ovdesc;
    D3D11_VIDEO_PROCESSOR_COLOR_SPACE in_cs, out_cs;
    D3D11_VIDEO_PROCESSOR_STREAM stream;
    D3D11_MAPPED_SUBRESOURCE map;
    BYTE buf[W * H * 4];
    HRESULT hr;
    int fails = 0;
    UINT i, n;

    if (FAILED(hr = D3D11CreateDevice(NULL, D3D_DRIVER_TYPE_HARDWARE, NULL,
                                      D3D11_CREATE_DEVICE_VIDEO_SUPPORT | D3D11_CREATE_DEVICE_BGRA_SUPPORT,
                                      &fl, 1, D3D11_SDK_VERSION, &dev, NULL, &ctx)))
    { printf("D3D11CreateDevice hr=%#lx\n", hr); return 1; }
    printf("D3D11CreateDevice hr=%#lx\n", hr);
    hr = ID3D11Device_QueryInterface(dev, &IID_ID3D11VideoDevice, (void **)&vdev);
    printf("QueryInterface ID3D11VideoDevice hr=%#lx\n", hr); if (FAILED(hr)) return 1;
    hr = ID3D11DeviceContext_QueryInterface(ctx, &IID_ID3D11VideoContext, (void **)&vctx);
    printf("QueryInterface ID3D11VideoContext hr=%#lx\n", hr); if (FAILED(hr)) return 1;

    /* input: BGRA, output: NV12 */
    memset(&desc, 0, sizeof(desc));
    desc.Width = W; desc.Height = H; desc.MipLevels = 1; desc.ArraySize = 1;
    desc.SampleDesc.Count = 1; desc.Usage = D3D11_USAGE_DEFAULT;
    desc.Format = DXGI_FORMAT_B8G8R8A8_UNORM;
    desc.BindFlags = D3D11_BIND_RENDER_TARGET | D3D11_BIND_SHADER_RESOURCE;
    hr = ID3D11Device_CreateTexture2D(dev, &desc, NULL, &input);
    printf("CreateTexture2D input BGRA hr=%#lx\n", hr); if (FAILED(hr)) return 1;

    desc.Format = DXGI_FORMAT_NV12;
    desc.BindFlags = D3D11_BIND_RENDER_TARGET;
    hr = ID3D11Device_CreateTexture2D(dev, &desc, NULL, &output);
    printf("CreateTexture2D output NV12 hr=%#lx\n", hr); if (FAILED(hr)) return 1;

    /* video processor */
    memset(&cdesc, 0, sizeof(cdesc));
    cdesc.InputFrameFormat = D3D11_VIDEO_FRAME_FORMAT_PROGRESSIVE;
    cdesc.InputFrameRate.Numerator = 30; cdesc.InputFrameRate.Denominator = 1;
    cdesc.InputWidth = W; cdesc.InputHeight = H;
    cdesc.OutputFrameRate.Numerator = 30; cdesc.OutputFrameRate.Denominator = 1;
    cdesc.OutputWidth = W; cdesc.OutputHeight = H;
    cdesc.Usage = D3D11_VIDEO_USAGE_PLAYBACK_NORMAL;
    hr = ID3D11VideoDevice_CreateVideoProcessorEnumerator(vdev, &cdesc, &enumr);
    printf("CreateVideoProcessorEnumerator hr=%#lx\n", hr); if (FAILED(hr)) return 1;
    hr = ID3D11VideoDevice_CreateVideoProcessor(vdev, enumr, 0, &vp);
    printf("CreateVideoProcessor hr=%#lx\n", hr); if (FAILED(hr)) return 1;

    memset(&ivdesc, 0, sizeof(ivdesc));
    ivdesc.FourCC = 0; ivdesc.ViewDimension = D3D11_VPIV_DIMENSION_TEXTURE2D; ivdesc.Texture2D.MipSlice = 0;
    hr = ID3D11VideoDevice_CreateVideoProcessorInputView(vdev, (ID3D11Resource *)input, enumr, &ivdesc, &iv);
    printf("CreateVideoProcessorInputView hr=%#lx\n", hr); if (FAILED(hr)) return 1;

    memset(&ovdesc, 0, sizeof(ovdesc));
    ovdesc.ViewDimension = D3D11_VPOV_DIMENSION_TEXTURE2D; ovdesc.Texture2D.MipSlice = 0;
    hr = ID3D11VideoDevice_CreateVideoProcessorOutputView(vdev, (ID3D11Resource *)output, enumr, &ovdesc, &ov);
    printf("CreateVideoProcessorOutputView hr=%#lx\n", hr); if (FAILED(hr)) return 1;

    /* stream: full-range RGB in; BT.709 limited-range YCbCr out */
    memset(&in_cs, 0, sizeof(in_cs));
    in_cs.Usage = 0; in_cs.RGB_Range = 0;
    ID3D11VideoContext_VideoProcessorSetStreamColorSpace(vctx, vp, 0, &in_cs);
    printf("VideoProcessorSetStreamColorSpace (full RGB) done\n");
    memset(&out_cs, 0, sizeof(out_cs));
    out_cs.YCbCr_Matrix = 1; out_cs.Nominal_Range = D3D11_VIDEO_PROCESSOR_NOMINAL_RANGE_16_235;
    ID3D11VideoContext_VideoProcessorSetOutputColorSpace(vctx, vp, &out_cs);
    printf("VideoProcessorSetOutputColorSpace (BT.709, 16-235) done\n");

    /* staging NV12 for readback */
    desc.Format = DXGI_FORMAT_NV12;
    desc.Usage = D3D11_USAGE_STAGING; desc.BindFlags = 0; desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    hr = ID3D11Device_CreateTexture2D(dev, &desc, NULL, &staging);
    printf("CreateTexture2D staging NV12 hr=%#lx\n", hr); if (FAILED(hr)) return 1;

    n = sizeof(cases) / sizeof(cases[0]);
    for (i = 0; i < n; i++)
    {
        const struct color_case *c = &cases[i];
        double Rn = c->r / 255.0, Gn = c->g / 255.0, Bn = c->b / 255.0;
        double Yp = 0.2126 * Rn + 0.7152 * Gn + 0.0722 * Bn;
        double eY = 16 + 219 * Yp;
        double eU = 128 + 224 * (Bn - Yp) / 1.8556;
        double eV = 128 + 224 * (Rn - Yp) / 1.5748;
        int gY, gU, gV, ok;
        BYTE *p, *uv;
        UINT x, y;

        for (y = 0; y < H; y++)
            for (x = 0; x < W; x++)
            {
                BYTE *px = &buf[(y * W + x) * 4];
                px[0] = c->b; px[1] = c->g; px[2] = c->r; px[3] = 255;
            }
        ID3D11DeviceContext_UpdateSubresource(ctx, (ID3D11Resource *)input, 0, NULL, buf, W * 4, 0);

        memset(&stream, 0, sizeof(stream));
        stream.Enable = TRUE;
        stream.pInputSurface = iv;
        hr = ID3D11VideoContext_VideoProcessorBlt(vctx, vp, ov, 0, 1, &stream);
        printf("%s: VideoProcessorBlt hr=%#lx\n", c->name, hr);
        if (FAILED(hr)) { fails++; continue; }

        ID3D11DeviceContext_CopyResource(ctx, (ID3D11Resource *)staging, (ID3D11Resource *)output);
        hr = ID3D11DeviceContext_Map(ctx, (ID3D11Resource *)staging, 0, D3D11_MAP_READ, 0, &map);
        printf("%s: Map hr=%#lx RowPitch=%u\n", c->name, hr, map.RowPitch);
        if (FAILED(hr)) { fails++; continue; }

        p = (BYTE *)map.pData;
        uv = p + map.RowPitch * H;
        gY = p[32 * map.RowPitch + 32];
        gU = uv[16 * map.RowPitch + 32];
        gV = uv[16 * map.RowPitch + 33];
        ID3D11DeviceContext_Unmap(ctx, (ID3D11Resource *)staging, 0);

        ok = fabs(gY - eY) <= 4 && fabs(gU - eU) <= 4 && fabs(gV - eV) <= 4;
        if (!ok) fails++;
        printf("%-10s got Y=%3d U=%3d V=%3d  expected Y=%6.1f U=%6.1f V=%6.1f  %s\n",
               c->name, gY, gU, gV, eY, eU, eV, ok ? "PASS" : "FAIL");
    }

    printf("%d of %u cases failed\n", fails, n);
    fflush(stdout);
    return fails;
}
