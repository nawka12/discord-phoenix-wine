/* propsys VariantTo*: the scalar conversions Phoenix's video-codec-probe.exe calls on encoder settings. */
#include <windows.h>
#include <stdio.h>
#include <propvarutil.h>

/* Looked up at run time: an import library built from a spec where these are stubs doesn't export them. */
static HRESULT (WINAPI *VariantToUInt32)(REFVARIANT var, ULONG *ret);
static HRESULT (WINAPI *VariantToBoolean)(REFVARIANT var, BOOL *ret);
static HRESULT (WINAPI *VariantToInt64)(REFVARIANT var, LONGLONG *ret);

int main(void)
{
    VARIANT v; ULONG u = 0, u2 = 0; BOOL b = FALSE; LONGLONG i = 0; HRESULT h1, h2, h3, h4; int ok;

    HMODULE m = LoadLibraryW(L"propsys.dll");
    VariantToUInt32 = (void *)GetProcAddress(m, "VariantToUInt32");
    VariantToBoolean = (void *)GetProcAddress(m, "VariantToBoolean");
    VariantToInt64 = (void *)GetProcAddress(m, "VariantToInt64");
    if (!VariantToUInt32 || !VariantToBoolean || !VariantToInt64) { printf("FAIL: not exported\n"); return 1; }

    VariantInit(&v); v.vt = VT_UI4; v.ulVal = 600000;
    h1 = VariantToUInt32(&v, &u);
    v.vt = VT_BOOL; v.boolVal = VARIANT_TRUE;
    h2 = VariantToBoolean(&v, &b);
    v.vt = VT_BSTR; v.bstrVal = SysAllocString(L"-42");
    h3 = VariantToInt64(&v, &i);
    h4 = VariantToUInt32(&v, &u2);   /* "-42" doesn't fit a ULONG */
    VariantClear(&v);

    printf("UI4 -> UInt32: hr=%#lx value=%lu; BOOL -> Boolean: hr=%#lx value=%d; BSTR -> Int64: hr=%#lx value=%lld; BSTR -> UInt32: hr=%#lx\n",
           h1, u, h2, b, h3, i, h4);
    ok = h1 == S_OK && u == 600000 && h2 == S_OK && b && h3 == S_OK && i == -42 && FAILED(h4);
    printf(ok ? "PASS\n" : "FAIL\n");
    return !ok;
}
