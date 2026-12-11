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
    printf(" -> %ls color=%d sim=%#x\n", fam,
           IDWriteFontFace2_IsColorFont(f2), IDWriteFontFace_GetSimulations(run->fontFace));
    (void)w; (void)y;
    return S_OK;
}
static HRESULT WINAPI r_line(IDWriteTextRenderer *i, void *c, FLOAT x, FLOAT y, const void *u, IUnknown *e) { return S_OK; }
static HRESULT WINAPI r_inline(IDWriteTextRenderer *i, void *c, FLOAT x, FLOAT y, IDWriteInlineObject *o, BOOL s, BOOL r, IUnknown *e) { return S_OK; }
static IDWriteTextRendererVtbl vt = { r_qi, r_addref, r_release, r_snap, r_xform, r_ppd, r_glyphs, (void *)r_line, (void *)r_line, r_inline };
static IDWriteTextRenderer renderer = { &vt };


/* One code point per layout, so every run line names the font Wine picked for it (NOTDEF = tofu). */
static void probe(IDWriteFactory *f, UINT32 cp, const char *what)
{
    IDWriteTextFormat *fmt; IDWriteTextLayout *l; WCHAR s[3]; UINT32 n = 0;
    if (cp > 0xffff) { cp -= 0x10000; s[n++] = 0xd800 | (cp >> 10); s[n++] = 0xdc00 | (cp & 0x3ff); cp += 0x10000; }
    else s[n++] = cp;
    s[n] = 0;
    IDWriteFactory_CreateTextFormat(f, L"Segoe UI", NULL, 400, DWRITE_FONT_STYLE_NORMAL, DWRITE_FONT_STRETCH_NORMAL, 16, L"en-us", &fmt);
    IDWriteFactory_CreateTextLayout(f, s, n, fmt, INFINITY, INFINITY, &l);
    printf("U+%05X %-28s", cp, what);
    IDWriteTextLayout_Draw(l, NULL, &renderer, 0, 0);
}

int main(void)
{
    static const struct { UINT32 cp; const char *what; } t[] = {
        {0x1D5D4, "math bold sans A"}, {0x1D400, "math bold A"}, {0x1D49C, "math script A"}, {0x1D504, "math fraktur A"},
        {0x1D538, "math double-struck A"}, {0x1D670, "math monospace A"}, {0x1D7CE, "math bold digit 0"}, {0x1D6A8, "math bold Alpha"},
        {0x1F110, "parenthesized A"}, {0x1F130, "squared A"}, {0x1F150, "negative circled A"}, {0x1F170, "negative squared A"},
        {0x1F1E6, "regional indicator A"}, {0x24B6, "circled A"}, {0xFF21, "fullwidth A"}, {0x1D00, "small capital A"},
        {0x0250, "turned a"}, {0x02B0, "modifier h"}, {0x1D2C, "modifier capital A"}, {0x1D43, "modifier a"},
        {0x2090, "subscript a"}, {0x210C, "fraktur H (letterlike)"}, {0x1E9E, "capital sharp s"}, {0xA7FF, "Latin Ext-D"},
        {0x2C6D, "Latin Ext-C"}, {0x1FB00, "legacy computing sextant"}, {0x2B50, "white medium star"}, {0x2E80, "CJK radical"},
        {0x3164, "Hangul filler"}, {0x2800, "braille blank"}, {0x0E01, "Thai ko kai"}, {0x10D0, "Georgian an"},
        {0x0561, "Armenian ayb"}, {0x13A0, "Cherokee a"}, {0x16A0, "runic fehu"}, {0x2D30, "Tifinagh ya"},
    };
    IDWriteFactory *f; UINT32 i;
    DWriteCreateFactory(DWRITE_FACTORY_TYPE_SHARED, &IID_IDWriteFactory, (IUnknown **)&f);
    for (i = 0; i < sizeof(t) / sizeof(t[0]); i++) probe(f, t[i].cp, t[i].what);
    return 0;
}
