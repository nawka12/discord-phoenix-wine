# Implement IDWriteFontSet1::GetMatchingFonts(family, weight, stretch, style) in Wine's dlls/dwrite/font.c
import re, sys
import os
srcdir = sys.argv[1]
path = os.path.join(srcdir, 'font.c')
src = open(path).read()
impl = r'''static HRESULT WINAPI dwritefontset_GetMatchingFonts_1(IDWriteFontSet3 *iface, WCHAR const *family, DWRITE_FONT_WEIGHT weight,
        DWRITE_FONT_STRETCH stretch,  DWRITE_FONT_STYLE style, IDWriteFontSet **fontset)
{
    static const DWRITE_FONT_FAMILY_MODEL models[] =
    {
        DWRITE_FONT_FAMILY_MODEL_TYPOGRAPHIC,
        DWRITE_FONT_FAMILY_MODEL_WEIGHT_STRETCH_STYLE,
    };
    struct dwrite_fontset *set = impl_from_IDWriteFontSet3(iface);
    struct dwrite_font_propvec req, vec, *vecs;
    struct dwrite_fontset_entry **entries;
    unsigned int i, j, m, count = 0;
    struct dwrite_fontset *object;

    TRACE("%p, %s, %d, %d, %d, %p.\n", iface, debugstr_w(family), weight, stretch, style, fontset);

    if (!family || !fontset)
        return E_INVALIDARG;

    *fontset = NULL;

    object = calloc(1, sizeof(*object));
    entries = calloc(set->count ? set->count : 1, sizeof(*entries));
    vecs = calloc(set->count ? set->count : 1, sizeof(*vecs));
    if (!object || !entries || !vecs)
    {
        free(object);
        free(entries);
        free(vecs);
        return E_OUTOFMEMORY;
    }

    init_font_prop_vec(weight, stretch, style, &req);

    for (i = 0; i < set->count; ++i)
    {
        struct dwrite_fontset_entry *entry = set->entries[i];
        struct file_stream_desc desc = { 0 };
        IDWriteLocalizedStrings *names;
        struct dwrite_font_props props;
        BOOL found = FALSE;

        if (FAILED(get_filestream_from_file(entry->file, &desc.stream)))
            continue;
        desc.face_type = entry->face_type;
        desc.face_index = entry->face_index;

        for (m = 0; m < ARRAY_SIZE(models) && !found; ++m)
        {
            if (SUCCEEDED(opentype_get_font_familyname(&desc, models[m], &names)) && names)
            {
                found = localizedstrings_contains(names, family);
                IDWriteLocalizedStrings_Release(names);
            }
        }
        if (!found && (names = fontset_entry_get_property(entry, DWRITE_FONT_PROPERTY_ID_WIN32_FAMILY_NAME)))
        {
            found = localizedstrings_contains(names, family);
            IDWriteLocalizedStrings_Release(names);
        }

        if (found)
        {
            memset(&props, 0, sizeof(props));
            opentype_get_font_properties(&desc, &props);
            init_font_prop_vec(props.weight, props.stretch, props.style, &vec);

            /* Keep the closest match first. */
            for (j = count; j > 0 && is_better_font_match(&vec, &vecs[j - 1], &req); --j)
            {
                entries[j] = entries[j - 1];
                vecs[j] = vecs[j - 1];
            }
            entries[j] = addref_fontset_entry(entry);
            vecs[j] = vec;
            ++count;
        }

        IDWriteFontFileStream_Release(desc.stream);
    }

    free(vecs);
    if (!count)
    {
        free(entries);
        entries = NULL;
    }

    init_fontset(object, set->factory, entries, count, FALSE);
    *fontset = (IDWriteFontSet *)&object->IDWriteFontSet3_iface;

    return S_OK;
}'''
pat = re.compile(r"static HRESULT WINAPI dwritefontset_GetMatchingFonts_1\(.*?\n\}", re.S)
m = pat.search(src)
if not m or "return E_NOTIMPL;" not in m.group(0):
    print("GetMatchingFonts_1 already implemented upstream, leaving it")
else:
    src = src[:m.start()] + impl + src[m.end():]
    open(path, "w").write(src)
    print("GetMatchingFonts_1 implemented")


# IDWriteFontFallbackBuilder::AddMappings: copy every mapping of an existing fallback, locale by locale.
path = os.path.join(srcdir, 'analyzer.c')
src = open(path).read()
impl = r"""static HRESULT WINAPI fontfallbackbuilder_AddMappings(IDWriteFontFallbackBuilder *iface, IDWriteFontFallback *fallback)
{
    const struct fallback_locale *locale;
    const struct fallback_data *data;
    size_t i, m;
    HRESULT hr;

    TRACE("%p, %p.\n", iface, fallback);

    if (!fallback)
        return E_INVALIDARG;

    if (fallback->lpVtbl == (const IDWriteFontFallbackVtbl *)&fontfallbackvtbl)
        data = &system_fallback;
    else if (fallback->lpVtbl == (const IDWriteFontFallbackVtbl *)&customfontfallbackvtbl)
        data = &impl_from_IDWriteFontFallback1((IDWriteFontFallback1 *)fallback)->data;
    else
    {
        FIXME("Unsupported fallback object %p.\n", fallback);
        return S_OK;
    }

    LIST_FOR_EACH_ENTRY(locale, &data->locales, struct fallback_locale, entry)
    {
        /* Locale ranges are inclusive [first, last] pairs of mapping indices. */
        for (i = 0; i + 1 < locale->ranges.count; i += 2)
        {
            for (m = locale->ranges.data[i]; m <= locale->ranges.data[i + 1] && m < data->count; ++m)
            {
                const struct fallback_mapping *mapping = &data->mappings[m];

                if (FAILED(hr = fontfallbackbuilder_AddMapping(iface, mapping->ranges, mapping->ranges_count,
                        (const WCHAR **)mapping->families, mapping->families_count, mapping->collection,
                        locale->name, NULL, mapping->scale)))
                    return hr;
            }
        }
    }

    return S_OK;
}"""
m = re.search(r"static HRESULT WINAPI fontfallbackbuilder_AddMappings\(.*?\n\}", src, re.S)
if not m or "return E_NOTIMPL;" not in m.group(0):
    print("AddMappings already implemented upstream, leaving it")
else:
    src = src[:m.start()] + impl + src[m.end():]
    open(path, "w").write(src)
    print("AddMappings implemented")

# find_fallback_mapping: a fallback with no mapping for the locale and no neutral locale has no locale
# node at all (NULL). That means "no mapping", not a NULL dereference.
src = open(path).read()
anchor = "        const struct fallback_locale *locale, UINT32 ch)\n{\n    const struct fallback_mapping *mapping;\n    size_t i, j;\n\n"
if anchor in src and "if (!locale) return NULL;" not in src:
    src = src.replace(anchor, anchor + "    if (!locale) return NULL;\n\n", 1)
    open(path, "w").write(src)
    print("find_fallback_mapping NULL-locale guard added")
else:
    print("find_fallback_mapping guard not needed or anchor moved, leaving it")

# System fallback has no emoji mapping: add one, and try color emoji fonts first for the symbol blocks
# that hold emoji (each mapping tries its families in order, so missing symbols still reach Noto Symbols).
src = open(path).read()
EMOJI = 'L"Segoe UI Emoji, Twemoji Mozilla, Noto Color Emoji" },'
if "Twemoji Mozilla" not in src:
    for old, new in [
        ('{ "2600-26FF",              L"Noto Sans Symbols2, Noto Sans Symbols 2, Noto Sans Symbols" },',
         '{ "2600-26FF",              L"Segoe UI Emoji, Twemoji Mozilla, Noto Sans Symbols2, Noto Sans Symbols" },'),
        ('{ "2700-27BF",              L"Noto Sans Symbols2, Noto Sans Symbols 2" },',
         '{ "2700-27BF",              L"Segoe UI Emoji, Twemoji Mozilla, Noto Sans Symbols2, Noto Sans Symbols 2" },'),
        ('{ "2B00-2BFF, 1F800-1F8FF", L"Noto Sans Symbols2, Noto Sans Symbols 2" },',
         '{ "2B00-2BFF, 1F800-1F8FF", L"Segoe UI Emoji, Twemoji Mozilla, Noto Sans Symbols2, Noto Sans Symbols 2" },'),
    ]:
        if old in src: src = src.replace(old, new, 1)
        else: print("emoji: symbol row not found, skipped:", old[:20])
    m = re.search(r"(system_fallback_config\[\] =\n\{\n.*?)(\n\};)", src, re.S)
    if m:
        row = ('\n\n    /* Emoji: pictographs, emoticons, transport, supplemental, extended-A, plus ZWJ, keycap,\n'
               '       VS16 and tag characters used in emoji sequences */\n'
               '    { "1F000-1F0FF, 1F200-1F7FF, 1F900-1FAFF, 200D, 20E3, FE0F, E0020-E007F", ' + EMOJI)
        src = src[:m.end(1)] + row + src[m.end(1):]
        open(path, "w").write(src)
        print("emoji fallback rows added")
    else:
        print("emoji: fallback table not found, skipped")

# create_colorglyphenum: asking for COLR plus formats Wine can't produce (SVG, PNG, ...) failed with E_NOTIMPL,
# so apps that list every format (as Windows allows) never got COLR layers. Use the COLR part, drop the rest.
path = os.path.join(srcdir, 'font.c')
src = open(path).read()
old = '''    if (formats & ~(DWRITE_GLYPH_IMAGE_FORMATS_TRUETYPE | DWRITE_GLYPH_IMAGE_FORMATS_CFF | DWRITE_GLYPH_IMAGE_FORMATS_COLR))
    {
        FIXME("Unimplemented formats requested %#x.\\n", formats);
        return E_NOTIMPL;
    }'''
new = '''    if (formats & ~(DWRITE_GLYPH_IMAGE_FORMATS_TRUETYPE | DWRITE_GLYPH_IMAGE_FORMATS_CFF | DWRITE_GLYPH_IMAGE_FORMATS_COLR))
    {
        WARN("Ignoring unimplemented formats %#x.\\n", formats);
        formats &= DWRITE_GLYPH_IMAGE_FORMATS_TRUETYPE | DWRITE_GLYPH_IMAGE_FORMATS_CFF | DWRITE_GLYPH_IMAGE_FORMATS_COLR;
        if (!(formats & DWRITE_GLYPH_IMAGE_FORMATS_COLR))
            return DWRITE_E_NOCOLOR;
    }'''
if old in src:
    open(path, "w").write(src.replace(old, new, 1))
    print("color glyph formats: COLR used when mixed with unimplemented formats")
else:
    print("color glyph formats: code moved or already fixed, leaving it")

# layout: a line's trailing whitespace was left out of its glyph runs. Windows keeps it in DrawGlyphRun()
# (it only stays out of the line width), and apps that place glyphs by summing run advances (GPUI) lost
# every space at a line break.
path = os.path.join(srcdir, 'layout.c')
src = open(path).read()
old_trim = '''    /* Ignore trailing whitespaces, up to a newline. */
    while (cluster_count)'''
old_loop = 'for (start = first_cluster, end = first_cluster; end < first_cluster + cluster_count; ++end)'
if "drawn_cluster_count" in src:
    print("layout: trailing whitespace already drawn")
elif src.count(old_trim) == 1 and src.count(old_loop) == 1:
    src = src.replace(old_trim, '''    drawn_cluster_count = cluster_count;

''' + old_trim, 1)
    src = src.replace(old_loop, 'for (start = first_cluster, end = first_cluster;\n'
                      '            end < first_cluster + (append_trimming_run ? cluster_count : drawn_cluster_count); ++end)', 1)
    src = src.replace('    bool append_trimming_run = false;\n    const struct layout_run *run;\n    float width = 0.0f, origin_x;',
                      '    bool append_trimming_run = false;\n    const struct layout_run *run;\n    float width = 0.0f, origin_x;\n'
                      '    UINT32 drawn_cluster_count;', 1)
    open(path, "w").write(src)
    print("layout: trailing whitespace kept in glyph runs")
else:
    print("layout: line-forming code moved, leaving it")

# System fallback skips most of the symbol area (math, technical, enclosed alphanumerics, box drawing, shapes,
# braille, enclosed CJK), so characters like U+24D8 came out as boxes. Map them to what Windows would use, then
# to Noto fonts; color emoji comes first only where emoji presentation is the default (⌚ ⏰ ⏩).
path = os.path.join(srcdir, 'analyzer.c')
src = open(path).read()
SYMS = 'Noto Sans Symbols, Noto Sans Symbols2, Noto Sans Symbols 2'
rows = [
    ('2070-209F, 20A0-20CF, 2100-214F, 2150-218F', f'Segoe UI Symbol, Noto Sans, {SYMS}, Noto Sans Math, Noto Sans CJK JP'),
    ('2200-22FF, 27C0-27EF, 27F0-27FF, 2900-297F, 2980-29FF, 2A00-2AFF',
     f'Segoe UI Symbol, Cambria Math, Noto Sans Math, {SYMS}, Noto Sans CJK JP'),
    ('2300-23FF', f'Segoe UI Emoji, Twemoji Mozilla, Segoe UI Symbol, {SYMS}, Noto Sans Math, Noto Sans CJK JP'),
    ('2400-245F, 2460-24FF', f'Segoe UI Symbol, {SYMS}, Noto Sans CJK JP'),
    ('2500-257F, 2580-259F, 25A0-25FF', f'Segoe UI Symbol, Noto Sans Mono, Noto Sans Math, {SYMS}, Noto Sans CJK JP, Twemoji Mozilla'),
    ('2800-28FF', f'Segoe UI Symbol, Noto Sans Symbols2, Noto Sans Symbols 2'),
    ('3100-312F, 31A0-31EF, 3200-32FF, 3300-33FF', 'Noto Sans CJK JP'),
    # "fancy text": math bold/script/fraktur letters and enclosed letters (🄰 🅐); emoji ones (🅰 flags) stay color
    ('1D400-1D7FF', 'Segoe UI Symbol, Cambria Math, Noto Sans Math, FreeSerif, Adwaita Mono'),
    ('1F100-1F1FF', 'Segoe UI Emoji, Twemoji Mozilla, Segoe UI Symbol, Noto Sans CJK JP, Adwaita Mono'),
    # IPA/modifier letters (taken off the Tahoma-only Latin row below), Latin Extended-C/-D, legacy computing
    ('0250-02AF, 02B0-02FF, 2C60-2C7F, A720-A7FF', 'Segoe UI, Noto Sans, FreeSans, Adwaita Sans'),
    ('1FB00-1FBFF', f'Segoe UI Symbol, {SYMS}, Adwaita Mono'),
    ('2E80-2EFF, 2F00-2FDF, 2FF0-2FFF', 'Noto Sans CJK JP'),   # radicals for locales without their own row
    ('13A0-13FF, AB70-ABBF', 'Noto Sans Cherokee, FreeSans'),
]
LATIN_OLD = '"0250-02AF, 02B0-02FF, 0300-036F", L"Tahoma" },'
if LATIN_OLD in src: src = src.replace(LATIN_OLD, '"0300-036F", L"Tahoma" },', 1)
else: print("symbol rows: Latin row changed, IPA letters stay on it")
if "Enclosed alphanumerics" in src:
    print("symbol fallback rows already added")
else:
    m = re.search(r"(system_fallback_config\[\] =\n\{\n.*?)(\n\};)", src, re.S)
    if m:
        add = '\n\n    /* Enclosed alphanumerics and other symbol blocks */' + ''.join(
            f'\n    {{ "{r}", L"{f}" }},' for r, f in rows)
        src = src[:m.end(1)] + add + src[m.end(1):]
        open(path, "w").write(src)
        print("symbol fallback rows added")
    else:
        print("symbol rows: fallback table not found, skipped")

# The system fallback parser kept only the first 4 families of a row; the rows above list more.
src = open(path).read()
if '    WCHAR *families[4], *str;' in src:
    open(path, "w").write(src.replace('    WCHAR *families[4], *str;', '    WCHAR *families[16], *str;', 1))
    print("system fallback rows may list 16 families")
else:
    print("system fallback family limit: code moved or already raised, leaving it")

# Color glyph runs: glyphImageFormat was always NONE (FIXME upstream). Windows reports COLR for layer runs and
# TRUETYPE/CFF for the run of regular glyphs; GPUI only rasterizes layers marked COLR, so every emoji vanished.
path = os.path.join(srcdir, 'font.c')
src = open(path).read()
old_reg = '''        colorrun->paletteIndex = 0xffff;
        memset(&colorrun->runColor, 0, sizeof(colorrun->runColor));
        glyphenum->has_regular_glyphs = FALSE;'''
old_col = '''                colorrun->paletteIndex = glyphenum->glyphs[g].palette_index;
'''
if "colorrun->glyphImageFormat = DWRITE_GLYPH_IMAGE_FORMATS_COLR;" in src:
    print("color runs: image format already set")
elif src.count(old_reg) == 1 and src.count(old_col) == 1:
    src = src.replace(old_reg, old_reg + '''
        colorrun->glyphImageFormat = impl_from_IDWriteFontFace5(glyphenum->fontface)->glyph_image_formats
                & (DWRITE_GLYPH_IMAGE_FORMATS_TRUETYPE | DWRITE_GLYPH_IMAGE_FORMATS_CFF);''', 1)
    src = src.replace(old_col, old_col + '''                colorrun->glyphImageFormat = DWRITE_GLYPH_IMAGE_FORMATS_COLR;
''', 1)
    open(path, "w").write(src)
    print("color runs: report COLR / outline image formats")
else:
    print("color runs: code moved, leaving it")
