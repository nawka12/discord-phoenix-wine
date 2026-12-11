#!/usr/bin/env python3
# Patches DXVK's sources (dir given as argv[1]) for Discord Phoenix.
import os, sys

srcdir = sys.argv[1]
cpp_path = os.path.join(srcdir, 'src', 'd3d11', 'd3d11_video.cpp')
h_path = os.path.join(srcdir, 'src', 'd3d11', 'd3d11_video.h')
cpp = open(cpp_path).read()
h = open(h_path).read()

# VideoProcessorBlt only applied a color matrix for YCbCr -> RGB. RGB -> NV12 (Phoenix's screen-share preview)
# copied R, G, B straight into Cr, Y, Cb, so the picture came out green. The shader's color vector is
# r = Cr, g = Y, b = Cb; the rows follow the output color space (BT.601 or BT.709, limited or full range).
cpp_edits = [
    ('''  void D3D11VideoContext::BindOutputView(''',
     '''  void D3D11VideoContext::ApplyRgbToYCbCrMatrix(float pColorMatrix[3][4], const D3D11_VIDEO_PROCESSOR_COLOR_SPACE& ColorSpace) {
    float kr = ColorSpace.YCbCr_Matrix ? 0.2126f : 0.299f;
    float kb = ColorSpace.YCbCr_Matrix ? 0.0722f : 0.114f;
    float kg = 1.0f - kr - kb;

    bool full = ColorSpace.Nominal_Range == D3D11_VIDEO_PROCESSOR_NOMINAL_RANGE_0_255;
    float ys = full ? 1.0f : 219.0f / 255.0f;
    float yo = full ? 0.0f : 16.0f / 255.0f;
    float cs = full ? 1.0f : 224.0f / 255.0f;
    float co = full ? 0.5f : 128.0f / 255.0f;

    const float rgbToYCbCr[3][4] = {
      { cs * 0.5f, cs * -kg / (2.0f * (1.0f - kr)), cs * -kb / (2.0f * (1.0f - kr)), co },
      { ys * kr, ys * kg, ys * kb, yo },
      { cs * -kr / (2.0f * (1.0f - kb)), cs * -kg / (2.0f * (1.0f - kb)), cs * 0.5f, co },
    };

    ApplyColorMatrix(pColorMatrix, rgbToYCbCr);
  }


  void D3D11VideoContext::BindOutputView('''),
    ('''    m_dstIsYCbCr = outputView.IsYCbCr();
''',
     '''    m_dstIsYCbCr = outputView.IsYCbCr();
    m_dstColorSpace = videoProcessor->GetState()->outputColorSpace;
'''),
    ('''      cDstIsYCbCr   = m_dstIsYCbCr,
''',
     '''      cDstIsYCbCr   = m_dstIsYCbCr,
      cDstColorSpace = m_dstColorSpace,
'''),
    ('''        ApplyYCbCrMatrix(uboData.colorMatrix, cStreamState.colorSpace.YCbCr_Matrix);
''',
     '''        ApplyYCbCrMatrix(uboData.colorMatrix, cStreamState.colorSpace.YCbCr_Matrix);

      if (!cSrcIsYCbCr && cDstIsYCbCr)
        ApplyRgbToYCbCrMatrix(uboData.colorMatrix, cDstColorSpace);
'''),
]
h_edits = [
    ('''    bool       m_dstIsYCbCr     = false;
''',
     '''    bool       m_dstIsYCbCr     = false;
    D3D11_VIDEO_PROCESSOR_COLOR_SPACE m_dstColorSpace = D3D11_VIDEO_PROCESSOR_COLOR_SPACE();
'''),
    ('''    void ApplyYCbCrMatrix(float pColorMatrix[3][4], bool UseBt709);
''',
     '''    void ApplyYCbCrMatrix(float pColorMatrix[3][4], bool UseBt709);

    void ApplyRgbToYCbCrMatrix(float pColorMatrix[3][4], const D3D11_VIDEO_PROCESSOR_COLOR_SPACE& ColorSpace);
'''),
]
if 'ApplyRgbToYCbCrMatrix' in cpp:
    print("dxvk: RGB to YCbCr video blits already convert colors")
elif all(cpp.count(old) == 1 for old, _ in cpp_edits) and all(h.count(old) == 1 for old, _ in h_edits):
    for old, new in cpp_edits:
        cpp = cpp.replace(old, new, 1)
    for old, new in h_edits:
        h = h.replace(old, new, 1)
    open(cpp_path, "w").write(cpp)
    open(h_path, "w").write(h)
    print("dxvk: RGB to YCbCr video blits convert colors")
else:
    print("dxvk: video blit code moved, leaving it (screen-share preview may stay green)")
