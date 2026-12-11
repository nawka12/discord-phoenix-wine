/* List cameras the two ways a Windows app can: Media Foundation (MFEnumDeviceSources) and DirectShow
   (VideoInputDeviceCategory), with the names and paths an app would use as the camera's ID. */
#define COBJMACROS
#include <windows.h>
#include <stdio.h>
#include <mfapi.h>
#include <mfidl.h>
#include <dshow.h>

int main(void)
{
    IMFAttributes *attrs; IMFActivate **devs = NULL; UINT32 n = 0, i; HRESULT hr;
    ICreateDevEnum *de; IEnumMoniker *em; IMoniker *m;

    CoInitializeEx(NULL, COINIT_MULTITHREADED);
    MFStartup(MF_VERSION, MFSTARTUP_FULL);
    MFCreateAttributes(&attrs, 1);
    IMFAttributes_SetGUID(attrs, &MF_DEVSOURCE_ATTRIBUTE_SOURCE_TYPE, &MF_DEVSOURCE_ATTRIBUTE_SOURCE_TYPE_VIDCAP_GUID);
    hr = MFEnumDeviceSources(attrs, &devs, &n);
    printf("Media Foundation: hr=%#lx cameras=%u\n", hr, n);
    for (i = 0; i < n; i++)
    {
        WCHAR *name = NULL, *link = NULL; UINT32 len;
        IMFActivate_GetAllocatedString(devs[i], &MF_DEVSOURCE_ATTRIBUTE_FRIENDLY_NAME, &name, &len);
        IMFActivate_GetAllocatedString(devs[i], &MF_DEVSOURCE_ATTRIBUTE_SOURCE_TYPE_VIDCAP_SYMBOLIC_LINK, &link, &len);
        printf("  [%u] name=%ls link=%ls\n", i, name ? name : L"-", link ? link : L"-");
    }

    CoCreateInstance(&CLSID_SystemDeviceEnum, NULL, CLSCTX_INPROC_SERVER, &IID_ICreateDevEnum, (void **)&de);
    hr = ICreateDevEnum_CreateClassEnumerator(de, &CLSID_VideoInputDeviceCategory, &em, 0);
    printf("DirectShow: hr=%#lx\n", hr);
    while (hr == S_OK && IEnumMoniker_Next(em, 1, &m, NULL) == S_OK)
    {
        IPropertyBag *bag; VARIANT v; WCHAR *display = NULL;
        IMoniker_GetDisplayName(m, NULL, NULL, &display);
        printf("  moniker=%ls\n", display ? display : L"-");
        if (SUCCEEDED(IMoniker_BindToStorage(m, NULL, NULL, &IID_IPropertyBag, (void **)&bag)))
        {
            static const WCHAR *props[] = { L"FriendlyName", L"DevicePath", L"Description", L"CLSID", L"VFWIndex" };
            for (i = 0; i < ARRAYSIZE(props); i++)
            {
                VariantInit(&v);
                if (SUCCEEDED(IPropertyBag_Read(bag, props[i], &v, NULL)))
                {
                    if (v.vt == VT_BSTR) printf("    %ls=%ls\n", props[i], v.bstrVal);
                    else printf("    %ls=(vt %u) %ld\n", props[i], v.vt, v.lVal);
                }
                else printf("    %ls missing\n", props[i]);
                VariantClear(&v);
            }
        }
    }
    return 0;
}
