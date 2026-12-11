/* Lay out text like GPUI does (IDWriteTextLayout + custom renderer) and print every glyph run Wine draws. */
#define COBJMACROS
#define INITGUID
#include <windows.h>
#include <stdio.h>
#include <math.h>
#include <dwrite_3.h>

static HRESULT WINAPI r_qi(IDWriteTextRenderer *i, REFIID r, void **o) { *o = i; return S_OK; }
static ULONG WINAPI r_addref(IDWriteTextRenderer *i) { return 2; }
static ULONG WINAPI r_release(IDWriteTextRenderer *i) { return 1; }
static HRESULT WINAPI r_snap(IDWriteTextRenderer *i, void *c, BOOL *d) { *d = TRUE; return S_OK; }
static HRESULT WINAPI r_xform(IDWriteTextRenderer *i, void *c, DWRITE_MATRIX *m) { DWRITE_MATRIX id = {1,0,0,1,0,0}; *m = id; return S_OK; }
static HRESULT WINAPI r_ppd(IDWriteTextRenderer *i, void *c, FLOAT *p) { *p = 1; return S_OK; }
static HRESULT WINAPI r_glyphs(IDWriteTextRenderer *i, void *c, FLOAT x, FLOAT y, DWRITE_MEASURING_MODE m,
        const DWRITE_GLYPH_RUN *run, const DWRITE_GLYPH_RUN_DESCRIPTION *d, IUnknown *e)
{
    IDWriteFontFace2 *f2; float w = 0; UINT32 k;
    IDWriteFontFace3 *f3; IDWriteLocalizedStrings *names; WCHAR fam[64] = L"?";
    IDWriteFontFace_QueryInterface(run->fontFace, &IID_IDWriteFontFace2, (void **)&f2);
    if (SUCCEEDED(IDWriteFontFace_QueryInterface(run->fontFace, &IID_IDWriteFontFace3, (void **)&f3)) &&
        SUCCEEDED(IDWriteFontFace3_GetFamilyNames(f3, &names))) IDWriteLocalizedStrings_GetString(names, 0, fam, 64);
    { UINT16 g0 = run->glyphIndices[0]; if (!g0) wcscpy(fam, L"NOTDEF (box)"); }
    for (k = 0; k < run->glyphCount; k++) w += run->glyphAdvances[k];
    printf("  run x=%.1f glyphs=%u font=%ls color=%d sim=%#x\n", x, run->glyphCount, fam,
           IDWriteFontFace2_IsColorFont(f2), IDWriteFontFace_GetSimulations(run->fontFace));
    (void)w; (void)y;
    return S_OK;
}
static HRESULT WINAPI r_line(IDWriteTextRenderer *i, void *c, FLOAT x, FLOAT y, const void *u, IUnknown *e) { return S_OK; }
static HRESULT WINAPI r_inline(IDWriteTextRenderer *i, void *c, FLOAT x, FLOAT y, IDWriteInlineObject *o, BOOL s, BOOL r, IUnknown *e) { return S_OK; }
static IDWriteTextRendererVtbl vt = { r_qi, r_addref, r_release, r_snap, r_xform, r_ppd, r_glyphs, (void *)r_line, (void *)r_line, r_inline };
static IDWriteTextRenderer renderer = { &vt };

static void test(IDWriteFactory *f, const WCHAR *text, DWRITE_FONT_WEIGHT weight, float maxw)
{
    IDWriteTextFormat *fmt; IDWriteTextLayout *l; DWRITE_TEXT_METRICS tm;
    IDWriteFactory_CreateTextFormat(f, L"Tahoma", NULL, weight, DWRITE_FONT_STYLE_NORMAL, DWRITE_FONT_STRETCH_NORMAL, 16, L"en-us", &fmt);
    IDWriteFactory_CreateTextLayout(f, text, lstrlenW(text), fmt, maxw, maxw, &l);
    IDWriteTextLayout_GetMetrics(l, &tm);
    printf("test weight=%u: lines=%u width=%.1f\n", weight, tm.lineCount, tm.width);
    IDWriteTextLayout_Draw(l, NULL, &renderer, 0, 0);
}

int main(void)
{
    IDWriteFactory *f;
    DWriteCreateFactory(DWRITE_FACTORY_TYPE_SHARED, &IID_IDWriteFactory, (IUnknown **)&f);
    test(f, L"\xd835\xddda\xd835\xddf2 Bank \x0250x", 400, INFINITY);
    test(f, L"\x24d8 This", 400, INFINITY);
    test(f, L"\x2318\x2200\x2460\x2500\x25b6\x28ff\x3297\x231a", 400, INFINITY);
    test(f, L"\x3053\x3093\x306b\x3061\x306f \x4f60\x597d \xc548\xb155", 400, INFINITY);
    test(f, L"\x3053\x3093\x306b\x3061\x306f \x4f60\x597d \xc548\xb155", 700, INFINITY);
    return 0;
}
