/* Share an ID3D11Fence between two D3D11 devices, as Phoenix does for video frames. */
#define COBJMACROS
#define INITGUID
#include <windows.h>
#include <stdio.h>
#include <d3d11_4.h>

int main(void)
{
    ID3D11Device *a, *b; ID3D11Device5 *a5, *b5; ID3D11Fence *fa, *fb = NULL; HANDLE h = NULL; HRESULT hr;
    D3D_FEATURE_LEVEL fl = D3D_FEATURE_LEVEL_11_0;
    if (FAILED(D3D11CreateDevice(NULL, D3D_DRIVER_TYPE_HARDWARE, NULL, 0, &fl, 1, D3D11_SDK_VERSION, &a, NULL, NULL)) ||
        FAILED(D3D11CreateDevice(NULL, D3D_DRIVER_TYPE_HARDWARE, NULL, 0, &fl, 1, D3D11_SDK_VERSION, &b, NULL, NULL)))
    { printf("device creation failed\n"); return 1; }
    ID3D11Device_QueryInterface(a, &IID_ID3D11Device5, (void **)&a5);
    ID3D11Device_QueryInterface(b, &IID_ID3D11Device5, (void **)&b5);
    hr = ID3D11Device5_CreateFence(a5, 0, D3D11_FENCE_FLAG_SHARED, &IID_ID3D11Fence, (void **)&fa);
    printf("CreateFence hr=%#lx\n", hr); if (FAILED(hr)) return 1;
    hr = ID3D11Fence_CreateSharedHandle(fa, NULL, GENERIC_ALL, NULL, &h);
    printf("CreateSharedHandle hr=%#lx handle=%p\n", hr, h); fflush(stdout); if (FAILED(hr)) return 1;
    hr = ID3D11Device5_OpenSharedFence(b5, h, &IID_ID3D11Fence, (void **)&fb);
    printf("OpenSharedFence hr=%#lx fence=%p\n", hr, fb);
    return SUCCEEDED(hr) ? 0 : 1;
}
